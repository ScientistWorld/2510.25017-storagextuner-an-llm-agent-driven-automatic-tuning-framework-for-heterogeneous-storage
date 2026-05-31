"""Scaled StorageXTuner reproduction.

Implements the paper's computational loop: Executor -> Extractor -> Searcher,
with Reflector-managed STM/LTM insights, tree expansion, candidate validation,
and convergence/token/error accounting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.sqlite_benchmark import CONFIG_SPACE, DEFAULT_CONFIG, Resources, WORKLOADS, normalize_config, validate_config


def token_estimate(text: str) -> int:
    return max(1, math.ceil(len(text.split()) * 1.35))


@dataclass
class Insight:
    text: str
    parameter: str
    direction: str
    confidence: float
    source_nodes: list[str] = field(default_factory=list)
    memory: str = "stm"


@dataclass
class Node:
    node_id: str
    parent_id: str | None
    config: dict
    digest: dict | None = None
    depth: int = 0


class Executor:
    def __init__(self, run_dir: Path, workload: str):
        self.run_dir = run_dir
        self.workload = workload

    def run(self, node: Node) -> Path:
        node_dir = self.run_dir / "nodes" / node.node_id
        node_dir.mkdir(parents=True, exist_ok=True)
        config_path = node_dir / "config.json"
        raw_path = node_dir / "raw_output.json"
        config_path.write_text(json.dumps(node.config, indent=2) + "\n")
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "data" / "sqlite_benchmark.py"),
                "--config",
                str(config_path),
                "--workload",
                self.workload,
                "--output",
                str(raw_path),
            ],
            check=True,
        )
        return raw_path


class Extractor:
    def __init__(self):
        self.generated_parser_source = (
            "Read JSON benchmark output, extract throughput, p99 latency, resource "
            "utilization, validity, and a short qualitative summary."
        )

    def parse(self, raw_path: Path) -> dict:
        raw = json.loads(raw_path.read_text())
        metrics = raw["metrics"]
        digest = {
            "throughput_ops_per_s": float(metrics["throughput_ops_per_s"]),
            "p99_latency_us": float(metrics["p99_latency_us"]),
            "cpu_util": float(metrics["cpu_util"]),
            "io_util": float(metrics["io_util"]),
            "memory_used_mb": int(metrics["memory_used_mb"]),
            "valid": bool(metrics["valid"]),
            "errors": list(metrics["errors"]),
            "summary": self._summary(metrics),
        }
        if digest["throughput_ops_per_s"] > 1_000_000 or digest["p99_latency_us"] < 1:
            digest["valid"] = False
            digest["errors"].append("abnormal metric checker rejected output")
        return digest

    @staticmethod
    def _summary(metrics: dict) -> str:
        if not metrics["valid"]:
            return "invalid configuration; do not expand this node"
        bottleneck = "CPU" if metrics["cpu_util"] > metrics["io_util"] else "I/O"
        return f"{bottleneck}-leaning run with p99 {metrics['p99_latency_us']} us"


class Reflector:
    def __init__(self, top_k: int, static: bool = False):
        self.top_k = top_k
        self.stm: list[Insight] = []
        self.ltm: list[Insight] = []
        if static:
            self.ltm.extend(
                [
                    Insight("larger cache sizes often help read-heavy storage workloads", "cache_size_pages", "up", 0.72, memory="ltm"),
                    Insight("WAL journaling can improve mixed read/write throughput", "journal_mode", "up", 0.70, memory="ltm"),
                    Insight("NORMAL synchronous mode often reduces write latency while retaining WAL durability", "synchronous", "up", 0.66, memory="ltm"),
                ]
            )

    def retrieve(self, workload: str) -> list[Insight]:
        words = set(workload.split("_") + [workload])
        scored = []
        for insight in self.ltm + self.stm:
            text_words = set(insight.text.lower().replace("-", " ").split())
            similarity = 0.2 + 0.8 * (len(words & text_words) / max(1, len(words)))
            scored.append((similarity * insight.confidence, insight))
        return [insight for _, insight in sorted(scored, reverse=True, key=lambda x: x[0])[: self.top_k]]

    def update(self, nodes: list[Node]) -> None:
        valid_nodes = [n for n in nodes if n.digest and n.digest["valid"]]
        if len(valid_nodes) < 2:
            return
        parent_by_id = {n.node_id: n for n in valid_nodes}
        for node in valid_nodes:
            if not node.parent_id or node.parent_id not in parent_by_id:
                continue
            parent = parent_by_id[node.parent_id]
            gain = node.digest["throughput_ops_per_s"] - parent.digest["throughput_ops_per_s"]
            if abs(gain) < parent.digest["throughput_ops_per_s"] * 0.01:
                continue
            for param, value in node.config.items():
                old = parent.config.get(param)
                if old == value or param not in {"cache_size_pages", "page_size", "wal_autocheckpoint", "mmap_size_mb"}:
                    continue
                direction = "up" if value > old else "down"
                good = gain > 0
                text = f"{'increasing' if direction == 'up' else 'decreasing'} {param} {'improved' if good else 'hurt'} throughput in this workload"
                self._merge_or_add(Insight(text, param, direction if good else ("down" if direction == "up" else "up"), 0.58, [parent.node_id, node.node_id]))

        for insight in list(self.stm):
            evidence = self._evidence_for(insight, valid_nodes)
            if evidence > 0:
                insight.confidence = min(0.95, insight.confidence + 0.08 * evidence)
            elif evidence < 0:
                insight.confidence = max(0.05, insight.confidence + 0.08 * evidence)
            if insight.confidence >= 0.72:
                insight.memory = "ltm"
                self.ltm.append(insight)
                self.stm.remove(insight)
            elif insight.confidence <= 0.20:
                self.stm.remove(insight)

    def _merge_or_add(self, new: Insight) -> None:
        for insight in self.stm + self.ltm:
            if insight.parameter == new.parameter and insight.direction == new.direction:
                insight.confidence = min(0.95, (insight.confidence + new.confidence) / 2 + 0.05)
                insight.source_nodes.extend(new.source_nodes)
                return
        self.stm.append(new)

    @staticmethod
    def _evidence_for(insight: Insight, nodes: list[Node]) -> int:
        by_parent = {n.node_id: n for n in nodes}
        score = 0
        for node in nodes:
            parent = by_parent.get(node.parent_id or "")
            if not parent:
                continue
            old = parent.config.get(insight.parameter)
            new = node.config.get(insight.parameter)
            if old == new or not isinstance(old, int):
                continue
            followed = (new > old and insight.direction == "up") or (new < old and insight.direction == "down")
            improved = node.digest["throughput_ops_per_s"] > parent.digest["throughput_ops_per_s"]
            if followed == improved:
                score += 1
            else:
                score -= 1
        return score

    def to_json(self) -> dict:
        return {"stm": [i.__dict__ for i in self.stm], "ltm": [i.__dict__ for i in self.ltm]}


class Searcher:
    def __init__(self, branch_factor: int, use_tree: bool, use_dynamic: bool, validation: bool):
        self.branch_factor = branch_factor
        self.use_tree = use_tree
        self.use_dynamic = use_dynamic
        self.validation = validation
        self.resources = Resources()
        self.invalid_proposals = 0
        self.repaired_proposals = 0
        self.tokens = 0

    def propose(self, current: Node, insights: list[Insight], mode: str) -> list[Node]:
        prompt = json.dumps({"node": current.config, "digest": current.digest, "insights": [i.text for i in insights], "mode": mode})
        self.tokens += token_estimate(prompt) + 220
        candidates = []
        preferred = [i.parameter for i in insights if i.confidence > 0.45]
        knobs = preferred + ["cache_size_pages", "journal_mode", "synchronous", "mmap_size_mb", "wal_autocheckpoint", "temp_store", "page_size"]
        for i, knob in enumerate(knobs):
            if len(candidates) >= self.branch_factor:
                break
            cand = self._edit(current.config, knob, insights, i)
            node = Node(self._node_id(cand, current.depth + 1, len(candidates)), current.node_id, cand, depth=current.depth + 1)
            ok, _ = validate_config(cand, self.resources)
            if self.validation and not ok:
                self.invalid_proposals += 1
                self.repaired_proposals += 1
                repaired = self._repair(cand)
                node = Node(self._node_id(repaired, current.depth + 1, len(candidates)), current.node_id, repaired, depth=current.depth + 1)
            elif not ok:
                self.invalid_proposals += 1
            candidates.append(node)
        return candidates

    def select(self, nodes: list[Node]) -> Node:
        self.tokens += token_estimate(json.dumps([{"config": n.config, "digest": n.digest} for n in nodes])) + 140
        valid = [n for n in nodes if n.digest and n.digest["valid"]]
        if not valid:
            return nodes[0]
        if self.use_tree:
            return sorted(valid, key=lambda n: (n.digest["throughput_ops_per_s"], -n.digest["p99_latency_us"]), reverse=True)[0]
        return valid[0]

    def _edit(self, config: dict, knob: str, insights: list[Insight], offset: int) -> dict:
        c = normalize_config(config)
        direction = next((i.direction for i in insights if i.parameter == knob), "up")
        values = CONFIG_SPACE.get(knob)
        if values is None:
            return c
        idx = values.index(c[knob])
        if knob in {"compression", "direct_io"}:
            c[knob] = values[(idx + 1 + offset) % len(values)]
        else:
            step = 1 + (offset % 2)
            new_idx = min(len(values) - 1, idx + step) if direction == "up" else max(0, idx - step)
            c[knob] = values[new_idx]
        return c

    def _repair(self, config: dict) -> dict:
        c = normalize_config(config)
        while c["cache_size_pages"] * c["page_size"] / (1024 * 1024) + c["mmap_size_mb"] + 96 > self.resources.memory_mb:
            if c["mmap_size_mb"] > 0:
                c["mmap_size_mb"] = CONFIG_SPACE["mmap_size_mb"][max(0, CONFIG_SPACE["mmap_size_mb"].index(c["mmap_size_mb"]) - 1)]
            elif c["cache_size_pages"] > 1000:
                c["cache_size_pages"] = CONFIG_SPACE["cache_size_pages"][CONFIG_SPACE["cache_size_pages"].index(c["cache_size_pages"]) - 1]
            else:
                break
        if c["journal_mode"] == "MEMORY" and c["synchronous"] == "OFF":
            c["synchronous"] = "NORMAL"
        if c["page_size"] == 16384 and c["cache_size_pages"] >= 24000:
            c["cache_size_pages"] = 16000
        return c

    @staticmethod
    def _node_id(config: dict, depth: int, idx: int) -> str:
        digest = hashlib.sha1(json.dumps(config, sort_keys=True).encode()).hexdigest()[:8]
        return f"d{depth}_{idx}_{digest}"


def mode_settings(mode: str) -> dict:
    settings = {
        "no_info": dict(branch=1, tree=False, static=False, dynamic=False, validation=False, top_k=0),
        "workload_info": dict(branch=1, tree=False, static=False, dynamic=False, validation=False, top_k=0),
        "hardware_info": dict(branch=1, tree=False, static=False, dynamic=False, validation=True, top_k=0),
        "tree_search": dict(branch=3, tree=True, static=False, dynamic=False, validation=True, top_k=0),
        "static_insights": dict(branch=3, tree=True, static=True, dynamic=False, validation=True, top_k=3),
        "dynamic_insights": dict(branch=3, tree=True, static=True, dynamic=True, validation=False, top_k=8),
        "full": dict(branch=3, tree=True, static=True, dynamic=True, validation=True, top_k=8),
        "llm_default": dict(branch=1, tree=False, static=True, dynamic=False, validation=False, top_k=1),
    }
    return settings[mode]


def run_tuner(mode: str, workload: str, rounds: int, output_dir: Path) -> dict:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    settings = mode_settings(mode)
    executor = Executor(output_dir, workload)
    extractor = Extractor()
    reflector = Reflector(top_k=settings["top_k"], static=settings["static"])
    searcher = Searcher(settings["branch"], settings["tree"], settings["dynamic"], settings["validation"])
    root = Node("root", None, normalize_config(DEFAULT_CONFIG), depth=0)
    raw = executor.run(root)
    root.digest = extractor.parse(raw)
    all_nodes = [root]
    current = root
    best = root
    stale = 0
    for _ in range(rounds):
        insights = reflector.retrieve(workload) if settings["top_k"] else []
        candidates = searcher.propose(current, insights, mode)
        for node in candidates:
            raw = executor.run(node)
            node.digest = extractor.parse(raw)
            all_nodes.append(node)
        chosen = searcher.select(candidates)
        previous_best = best.digest["throughput_ops_per_s"]
        best = max([best] + candidates, key=lambda n: n.digest["throughput_ops_per_s"] if n.digest else 0)
        current = chosen
        if settings["dynamic"]:
            reflector.update(all_nodes)
        stale = stale + 1 if best.digest["throughput_ops_per_s"] < previous_best * 1.01 else 0
        if stale >= 3:
            break
    default_tp = root.digest["throughput_ops_per_s"]
    peak_tp = best.digest["throughput_ops_per_s"]
    executed_invalid = sum(1 for node in all_nodes if node.digest and not node.digest["valid"])
    result = {
        "mode": mode,
        "workload": workload,
        "rounds": rounds,
        "nodes": [node.__dict__ for node in all_nodes],
        "best_node_id": best.node_id,
        "best_config": best.config,
        "best_digest": best.digest,
        "default_digest": root.digest,
        "tokens": searcher.tokens,
        "invalid_attempts": executed_invalid,
        "invalid_proposals": searcher.invalid_proposals,
        "repaired_proposals": searcher.repaired_proposals,
        "max_performance_gain": round(peak_tp / default_tp, 4),
        "token_efficiency": round(((peak_tp / default_tp) - 1.0) / max(1, searcher.tokens / 1000), 6),
        "token_weighted_error_rate": round(executed_invalid / max(1, searcher.tokens / 1000), 6),
        "insights": reflector.to_json(),
    }
    (output_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=list(mode_settings("__dummy__").keys()) if False else [
        "no_info", "workload_info", "hardware_info", "tree_search", "static_insights", "dynamic_insights", "full", "llm_default"
    ], default="full")
    parser.add_argument("--workload", choices=sorted(WORKLOADS), default="mixgraph")
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run_tuner(args.mode, args.workload, args.rounds, args.output_dir)


if __name__ == "__main__":
    main()

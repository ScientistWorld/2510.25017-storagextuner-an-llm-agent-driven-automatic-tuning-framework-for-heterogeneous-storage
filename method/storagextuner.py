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
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.benchmark_profiles import BenchmarkProfile, get_profile


def token_estimate(text: str) -> int:
    return max(1, math.ceil(len(text.split()) * 1.35))


def extract_json_object(text: str) -> dict | None:
    decoder = json.JSONDecoder()
    for start, char in enumerate(text):
        if char != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


class LocalLLMAgent:
    """Offline LLM wrapper used by the StorageXTuner agents.

    The paper uses GPT-4o by default and allows replacing the LLM backend. This
    reproduction uses a downloaded open-weight instruction model and greedy
    decoding so compute-node runs remain reproducible and internet-free.
    """

    def __init__(self, model_dir: Path, log_dir: Path):
        self.model_dir = model_dir
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.call_index = 0
        self.successes = 0
        self.failures = 0
        self.tokens = 0
        self._tokenizer = None
        self._model = None
        self._torch = None

    def _load(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not self.model_dir.exists():
            raise FileNotFoundError(f"local LLM model directory is missing: {self.model_dir}")
        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)
        self._model = AutoModelForCausalLM.from_pretrained(self.model_dir, local_files_only=True)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self._model.to(device)
        self._model.eval()

    def generate_json(self, role: str, prompt: str, max_new_tokens: int = 220) -> dict:
        self._load()
        assert self._tokenizer is not None and self._model is not None and self._torch is not None
        messages = [
            {"role": "system", "content": "You are a careful storage-system tuning agent. Output only valid JSON."},
            {"role": "user", "content": prompt},
        ]
        if getattr(self._tokenizer, "chat_template", None):
            rendered = self._tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        else:
            rendered = f"System: {messages[0]['content']}\nUser: {prompt}\nAssistant:"
        inputs = self._tokenizer(rendered, return_tensors="pt").to(self._model.device)
        with self._torch.no_grad():
            output = self._model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=self._tokenizer.eos_token_id,
            )
        generated = output[0, inputs["input_ids"].shape[1] :]
        text = self._tokenizer.decode(generated, skip_special_tokens=True)
        parsed = extract_json_object(text)
        tokens = int(inputs["input_ids"].shape[1] + generated.shape[0])
        self.tokens += tokens
        ok = parsed is not None
        self.successes += int(ok)
        self.failures += int(not ok)
        self.call_index += 1
        record = {
            "role": role,
            "prompt": prompt,
            "response": text,
            "parsed": parsed,
            "tokens": tokens,
            "success": ok,
        }
        (self.log_dir / f"{self.call_index:04d}_{role}.json").write_text(json.dumps(record, indent=2) + "\n")
        return record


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
    def __init__(self, run_dir: Path, profile: BenchmarkProfile, workload: str):
        self.run_dir = run_dir
        self.profile = profile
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
                str(self.profile.script),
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
    def __init__(self, llm: LocalLLMAgent | None = None):
        self.llm = llm
        self.generated = False
        self.generated_parser_source = (
            "Read JSON benchmark output, extract throughput, p99 latency, resource "
            "utilization, validity, and a short qualitative summary."
        )

    def parse(self, raw_path: Path) -> dict:
        raw_text = raw_path.read_text()
        if self.llm is not None and not self.generated:
            prompt = (
                "Generate a compact JSON parser plan for this storage benchmark output. "
                "Return JSON only with keys 'fields' and 'checks'. The parser must extract "
                "throughput_ops_per_s, p99_latency_us, cpu_util, io_util, memory_used_mb, "
                "valid, errors, and a short summary.\n"
                f"Sample output:\n{raw_text[:4000]}"
            )
            record = self.llm.generate_json("extractor_parser", prompt, max_new_tokens=120)
            if record.get("parsed"):
                self.generated_parser_source = json.dumps(record["parsed"], sort_keys=True)
            self.generated = True
        raw = json.loads(raw_text)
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
    def __init__(self, profile: BenchmarkProfile, top_k: int, static: bool = False, llm: LocalLLMAgent | None = None):
        self.profile = profile
        self.top_k = top_k
        self.llm = llm
        self.stm: list[Insight] = []
        self.ltm: list[Insight] = []
        if static:
            if "block_cache_mb" in profile.config_space:
                self.ltm.append(Insight("larger block cache sizes often help read-heavy RocksDB workloads", "block_cache_mb", "up", 0.72, memory="ltm"))
            if "max_background_jobs" in profile.config_space:
                self.ltm.append(Insight("more background jobs can improve mixed RocksDB compaction throughput", "max_background_jobs", "up", 0.68, memory="ltm"))
            if "write_buffer_size_mb" in profile.config_space:
                self.ltm.append(Insight("larger write buffers can reduce write amplification in mixed storage workloads", "write_buffer_size_mb", "up", 0.64, memory="ltm"))
            if "bytes_per_sync_kb" in profile.config_space:
                self.ltm.append(Insight("moderate bytes_per_sync settings can smooth RocksDB write stalls without changing semantics", "bytes_per_sync_kb", "up", 0.63, memory="ltm"))
            if "cache_size_pages" in profile.config_space:
                self.ltm.append(Insight("larger cache sizes often help read-heavy storage workloads", "cache_size_pages", "up", 0.72, memory="ltm"))
            if "journal_mode" in profile.config_space:
                self.ltm.append(Insight("WAL journaling can improve mixed read/write throughput", "journal_mode", "up", 0.70, memory="ltm"))
            if "synchronous" in profile.config_space:
                self.ltm.append(Insight("NORMAL synchronous mode often reduces write latency while retaining WAL durability", "synchronous", "up", 0.66, memory="ltm"))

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
        self._generate_llm_insights(valid_nodes)
        for node in valid_nodes:
            if not node.parent_id or node.parent_id not in parent_by_id:
                continue
            parent = parent_by_id[node.parent_id]
            gain = node.digest["throughput_ops_per_s"] - parent.digest["throughput_ops_per_s"]
            if abs(gain) < parent.digest["throughput_ops_per_s"] * 0.01:
                continue
            for param, value in node.config.items():
                old = parent.config.get(param)
                if old == value or not isinstance(old, int) or not isinstance(value, int):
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

    def _generate_llm_insights(self, valid_nodes: list[Node]) -> None:
        if self.llm is None:
            return
        compact_nodes = [
            {
                "node_id": n.node_id,
                "parent_id": n.parent_id,
                "config": n.config,
                "throughput_ops_per_s": n.digest["throughput_ops_per_s"],
                "p99_latency_us": n.digest["p99_latency_us"],
            }
            for n in valid_nodes[-8:]
        ]
        prompt = (
            "Infer reusable tuning insights from these benchmarked storage configurations. "
            "Return JSON with key 'insights', a list of objects with text, parameter, "
            "direction ('up' or 'down'), and confidence between 0.4 and 0.9. "
            "Use only parameters present in the config_space.\n"
            f"Config space:\n{json.dumps(self.profile.config_space, indent=2)}\n"
            f"Nodes:\n{json.dumps(compact_nodes, indent=2)}"
        )
        record = self.llm.generate_json("reflector", prompt, max_new_tokens=120)
        parsed = record.get("parsed") or {}
        for item in parsed.get("insights", [])[:4]:
            try:
                parameter = str(item["parameter"])
                if parameter not in self.profile.config_space:
                    continue
                direction = str(item.get("direction", "up")).lower()
                if direction not in {"up", "down"}:
                    continue
                confidence = float(item.get("confidence", 0.55))
                text = str(item.get("text") or f"{direction} {parameter} may improve throughput")
            except (KeyError, TypeError, ValueError):
                continue
            self._merge_or_add(Insight(text, parameter, direction, min(0.9, max(0.4, confidence))))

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
    def __init__(
        self,
        profile: BenchmarkProfile,
        branch_factor: int,
        use_tree: bool,
        use_dynamic: bool,
        validation: bool,
        llm: LocalLLMAgent | None = None,
        strict_llm: bool = False,
    ):
        self.profile = profile
        self.branch_factor = branch_factor
        self.use_tree = use_tree
        self.use_dynamic = use_dynamic
        self.validation = validation
        self.llm = llm
        self.strict_llm = strict_llm
        self.resources = profile.resources_factory()
        self.invalid_proposals = 0
        self.repaired_proposals = 0
        self.llm_candidate_configs = 0
        self.llm_repaired_candidates = 0
        self.llm_fallbacks = 0
        self.tokens = 0

    def propose(self, current: Node, insights: list[Insight], mode: str) -> list[Node]:
        prompt = json.dumps({"node": current.config, "digest": current.digest, "insights": [i.text for i in insights], "mode": mode, "config_space": self.profile.config_space})
        proposed_configs = self._llm_candidate_configs(prompt) if self.llm is not None else []
        if self.llm is None:
            self.tokens += token_estimate(prompt) + 220
        candidates = []
        seen = {json.dumps(self.profile.normalize_config(current.config), sort_keys=True)}

        def add_candidate(config: dict) -> None:
            if len(candidates) >= self.branch_factor:
                return
            node = self._candidate_node(current, config, len(candidates))
            key = json.dumps(node.config, sort_keys=True)
            if key in seen:
                return
            seen.add(key)
            candidates.append(node)

        preferred = list(dict.fromkeys(i.parameter for i in insights if i.confidence > 0.45 and i.parameter in self.profile.config_space))
        knobs = preferred + [key for key in self.profile.config_space if key not in preferred]
        for proposed in proposed_configs:
            add_candidate(proposed)
        for proposed in proposed_configs:
            for i, insight in enumerate(insights):
                if len(candidates) >= self.branch_factor:
                    break
                if insight.confidence <= 0.45 or insight.parameter not in self.profile.config_space:
                    continue
                add_candidate(self._edit(proposed, insight.parameter, insights, i))
        for i, knob in enumerate(knobs):
            if len(candidates) >= self.branch_factor:
                break
            cand = self._edit(current.config, knob, insights, i)
            add_candidate(cand)
        return candidates

    def select(self, nodes: list[Node]) -> Node:
        valid = [n for n in nodes if n.digest and n.digest["valid"]]
        if not valid:
            return nodes[0]
        if self.llm is not None and self.use_tree:
            selected = self._llm_select(valid)
            if selected is not None:
                metric_best = sorted(valid, key=lambda n: (n.digest["throughput_ops_per_s"], -n.digest["p99_latency_us"]), reverse=True)[0]
                if selected.digest["throughput_ops_per_s"] < metric_best.digest["throughput_ops_per_s"] * 0.98:
                    self.llm_fallbacks += 1
                    return metric_best
                return selected
        else:
            self.tokens += token_estimate(json.dumps([{"config": n.config, "digest": n.digest} for n in nodes])) + 140
        if self.use_tree:
            return sorted(valid, key=lambda n: (n.digest["throughput_ops_per_s"], -n.digest["p99_latency_us"]), reverse=True)[0]
        return valid[0]

    def _llm_candidate_configs(self, prompt_payload: str) -> list[dict]:
        assert self.llm is not None
        prompt = (
            "Propose child configurations for the next StorageXTuner tree-search expansion. "
            f"Return JSON only as {{\"candidates\": [config, ...]}} with exactly {self.branch_factor} candidates. "
            "Each config must include every key from the current config and values must come from config_space. "
            "Do not include node, digest, insights, or config_space in the answer. Do not repeat the current config unchanged. "
            "Prefer higher throughput while respecting memory and safety constraints.\n"
            f"Context:\n{prompt_payload}"
        )
        record = self.llm.generate_json("searcher_propose", prompt, max_new_tokens=180)
        self.tokens += int(record.get("tokens", token_estimate(prompt)))
        configs = self._configs_from_llm_record(record, prompt_payload)
        if not configs:
            self.llm_fallbacks += 1
            retry_prompt = (
                "The prior answer was not usable. Return JSON only with one key, candidates. "
                f"Give exactly {self.branch_factor} complete configs, each changing at least one value from node. "
                "Use only scalar values copied from config_space. Do not echo node, digest, insights, or config_space.\n"
                f"{prompt_payload}"
            )
            retry = self.llm.generate_json("searcher_propose_retry", retry_prompt, max_new_tokens=140)
            self.tokens += int(retry.get("tokens", token_estimate(retry_prompt)))
            configs = self._configs_from_llm_record(retry, prompt_payload)
        self.llm_candidate_configs += len(configs)
        return configs

    def _configs_from_llm_record(self, record: dict, prompt_payload: str) -> list[dict]:
        context = json.loads(prompt_payload)
        current = self.profile.normalize_config(context["node"])
        raw_items = self._candidate_dicts(record.get("parsed"))[: self.branch_factor]
        configs: list[dict] = []
        for item in raw_items:
            normalized = self._normalize_llm_candidate(item, current)
            if normalized is None:
                self.invalid_proposals += 1
                continue
            if normalized == current:
                self.invalid_proposals += 1
                continue
            configs.append(normalized)
        if configs:
            return configs
        repaired = self._repair_candidate_from_llm(record.get("response", ""), record.get("parsed"), current)
        if repaired is not None and repaired != current:
            self.llm_repaired_candidates += 1
            return [repaired]
        return []

    def _candidate_dicts(self, parsed) -> list[dict]:
        if not isinstance(parsed, dict):
            return []
        items: list[dict] = []
        if isinstance(parsed.get("candidates"), list):
            items.extend(item for item in parsed["candidates"] if isinstance(item, dict))
        if any(key in parsed for key in self.profile.config_space):
            items.append(parsed)
        for value in parsed.values():
            if isinstance(value, dict):
                items.extend(self._candidate_dicts(value))
            elif isinstance(value, list):
                items.extend(item for item in value if isinstance(item, dict) and any(key in item for key in self.profile.config_space))
        return items

    def _normalize_llm_candidate(self, item: dict, current: dict) -> dict | None:
        cleaned = {}
        for key, values in self.profile.config_space.items():
            value = item.get(key, current[key])
            if isinstance(value, list):
                return None
            cleaned[key] = value
        try:
            return self.profile.normalize_config(cleaned)
        except (TypeError, ValueError):
            return None

    def _repair_candidate_from_llm(self, text: str, parsed, current: dict) -> dict | None:
        repaired = dict(current)
        changed = False
        for key, values in self.profile.config_space.items():
            pattern = rf'"{re.escape(key)}"\s*:\s*("([^"]+)"|-?\d+(?:\.\d+)?)'
            match = re.search(pattern, text)
            if not match:
                continue
            raw_value = match.group(2) if match.group(2) is not None else match.group(1)
            value = raw_value if isinstance(values[0], str) else int(float(raw_value))
            if value in values:
                repaired[key] = value
                changed = changed or value != current[key]
        if not changed and isinstance(parsed, dict):
            for key, values in self.profile.config_space.items():
                llm_values = parsed.get(key)
                if not isinstance(llm_values, list):
                    continue
                for value in llm_values:
                    if value in values and value != current[key]:
                        repaired[key] = value
                        changed = True
                        break
                if changed:
                    break
        if not changed:
            return None
        try:
            return self.profile.normalize_config(repaired)
        except (TypeError, ValueError):
            self.invalid_proposals += 1
            return None

    def _llm_select(self, valid: list[Node]) -> Node | None:
        assert self.llm is not None
        options = [
            {"index": i, "node_id": n.node_id, "config": n.config, "digest": n.digest}
            for i, n in enumerate(valid)
        ]
        prompt = (
            "Select the most promising StorageXTuner child node to expand next. "
            "Prioritize throughput, then lower p99 latency, and avoid invalid configs. "
            "Return JSON only as {\"selected_index\": integer, \"rationale\": string}.\n"
            f"Options:\n{json.dumps(options, indent=2)}"
        )
        record = self.llm.generate_json("searcher_select", prompt, max_new_tokens=80)
        self.tokens += int(record.get("tokens", token_estimate(prompt)))
        parsed = record.get("parsed") or {}
        try:
            idx = int(parsed["selected_index"])
        except (KeyError, TypeError, ValueError):
            self.llm_fallbacks += 1
            return None
        if 0 <= idx < len(valid):
            return valid[idx]
        self.llm_fallbacks += 1
        return None

    def _candidate_node(self, current: Node, config: dict, idx: int) -> Node:
        try:
            cand = self.profile.normalize_config(config)
        except (TypeError, ValueError):
            self.invalid_proposals += 1
            cand = self.profile.normalize_config(current.config)
        ok, _ = self.profile.validate_config(cand, self.resources)
        if self.validation and not ok:
            self.invalid_proposals += 1
            self.repaired_proposals += 1
            cand = self._repair(cand)
        elif not ok:
            self.invalid_proposals += 1
        return Node(self._node_id(cand, current.depth + 1, idx), current.node_id, cand, depth=current.depth + 1)

    def _edit(self, config: dict, knob: str, insights: list[Insight], offset: int) -> dict:
        c = self.profile.normalize_config(config)
        direction = next((i.direction for i in insights if i.parameter == knob), "up")
        values = self.profile.config_space.get(knob)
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
        c = self.profile.normalize_config(config)
        for _ in range(16):
            ok, _ = self.profile.validate_config(c, self.resources)
            if ok:
                return c
            if "mmap_size_mb" in c and c["mmap_size_mb"] > min(self.profile.config_space["mmap_size_mb"]):
                c["mmap_size_mb"] = self._lower_value("mmap_size_mb", c["mmap_size_mb"])
            elif "block_cache_mb" in c and c["block_cache_mb"] > min(self.profile.config_space["block_cache_mb"]):
                c["block_cache_mb"] = self._lower_value("block_cache_mb", c["block_cache_mb"])
            elif "write_buffer_size_mb" in c and c["write_buffer_size_mb"] > min(self.profile.config_space["write_buffer_size_mb"]):
                c["write_buffer_size_mb"] = self._lower_value("write_buffer_size_mb", c["write_buffer_size_mb"])
            elif "max_write_buffer_number" in c and c["max_write_buffer_number"] > min(self.profile.config_space["max_write_buffer_number"]):
                c["max_write_buffer_number"] = self._lower_value("max_write_buffer_number", c["max_write_buffer_number"])
            elif "cache_size_pages" in c and c["cache_size_pages"] > min(self.profile.config_space["cache_size_pages"]):
                c["cache_size_pages"] = self._lower_value("cache_size_pages", c["cache_size_pages"])
            elif c.get("max_background_jobs", 1) > 2:
                c["max_background_jobs"] = self._lower_value("max_background_jobs", c["max_background_jobs"])
            elif c.get("compression") == "zstd":
                c["compression"] = "lz4"
            else:
                break
        if c.get("journal_mode") == "MEMORY" and c.get("synchronous") == "OFF":
            c["synchronous"] = "NORMAL"
        if c.get("page_size") == 16384 and c.get("cache_size_pages", 0) >= 24000:
            c["cache_size_pages"] = 16000
        return c

    def _lower_value(self, key: str, value):
        values = self.profile.config_space[key]
        return values[max(0, values.index(value) - 1)]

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
        "full": dict(branch=5, tree=True, static=True, dynamic=True, validation=True, top_k=8),
        "llm_default": dict(branch=1, tree=False, static=True, dynamic=False, validation=False, top_k=1),
    }
    return settings[mode]


def run_tuner(engine: str, mode: str, workload: str, rounds: int, output_dir: Path, llm_backend: str, llm_model_dir: Path, require_llm_success: bool) -> dict:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    profile = get_profile(engine)
    if workload not in profile.workloads:
        raise ValueError(f"unknown workload {workload!r} for engine {engine!r}")
    settings = mode_settings(mode)
    llm = LocalLLMAgent(llm_model_dir, output_dir / "llm_calls") if llm_backend == "local" else None
    executor = Executor(output_dir, profile, workload)
    extractor = Extractor(llm=llm)
    reflector = Reflector(profile, top_k=settings["top_k"], static=settings["static"], llm=llm)
    strict_llm = llm is not None and require_llm_success
    searcher = Searcher(profile, settings["branch"], settings["tree"], settings["dynamic"], settings["validation"], llm=llm, strict_llm=strict_llm)
    root = Node("root", None, profile.normalize_config(profile.default_config), depth=0)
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
    total_tokens = llm.tokens if llm is not None else searcher.tokens
    result = {
        "mode": mode,
        "engine": engine,
        "workload": workload,
        "rounds": rounds,
        "nodes": [node.__dict__ for node in all_nodes],
        "best_node_id": best.node_id,
        "best_config": best.config,
        "best_digest": best.digest,
        "default_digest": root.digest,
        "tokens": total_tokens,
        "extractor_parser_source": extractor.generated_parser_source,
        "invalid_attempts": executed_invalid,
        "invalid_proposals": searcher.invalid_proposals,
        "repaired_proposals": searcher.repaired_proposals,
        "llm_candidate_configs": searcher.llm_candidate_configs,
        "llm_repaired_candidates": searcher.llm_repaired_candidates,
        "llm_backend": llm_backend,
        "llm_model_dir": str(llm_model_dir) if llm is not None else None,
        "llm_successes": llm.successes if llm is not None else 0,
        "llm_failures": llm.failures if llm is not None else 0,
        "llm_fallbacks": searcher.llm_fallbacks,
        "max_performance_gain": round(peak_tp / default_tp, 4),
        "token_efficiency": round(((peak_tp / default_tp) - 1.0) / max(1, total_tokens / 1000), 6),
        "token_weighted_error_rate": round(executed_invalid / max(1, total_tokens / 1000), 6),
        "insights": reflector.to_json(),
    }
    if require_llm_success and llm is not None and llm.successes == 0:
        raise RuntimeError("local LLM backend did not produce any parseable JSON responses")
    if require_llm_success and llm is not None and searcher.llm_candidate_configs == 0:
        raise RuntimeError("local LLM backend did not produce any usable candidate configurations")
    (output_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=list(mode_settings("__dummy__").keys()) if False else [
        "no_info", "workload_info", "hardware_info", "tree_search", "static_insights", "dynamic_insights", "full", "llm_default"
    ], default="full")
    parser.add_argument("--engine", choices=["sqlite", "rocksdb"], default="rocksdb")
    parser.add_argument("--workload", default="mixgraph")
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--llm-backend", choices=["heuristic", "local"], default=os.environ.get("STORAGEXTUNER_LLM_BACKEND", "heuristic"))
    parser.add_argument("--llm-model-dir", type=Path, default=Path(os.environ.get("STORAGEXTUNER_LLM_MODEL_DIR", "data/downloads/Qwen2.5-0.5B-Instruct")))
    parser.add_argument("--allow-no-llm-json", action="store_true")
    args = parser.parse_args()
    run_tuner(args.engine, args.mode, args.workload, args.rounds, args.output_dir, args.llm_backend, args.llm_model_dir, not args.allow_no_llm_json)


if __name__ == "__main__":
    main()

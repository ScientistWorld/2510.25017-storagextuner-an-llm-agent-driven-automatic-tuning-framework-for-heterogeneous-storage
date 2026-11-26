"""StorageXTuner (scaled reproduction).

The paper's tuning loop with its four agents:

  Executor  - runs a candidate configuration on the sandboxed benchmark
              (here: the evaluator's benchmark oracle, one trial per run);
  Extractor - turns the raw benchmark result into a performance digest
              (metrics + a qualitative bottleneck summary) and rejects
              abnormal outputs;
  Searcher  - insight-driven tree search: an LLM proposes child
              configurations of the current node as edits, a checker
              validates them (schema, domain constraints, memory budget), the
              children are benchmarked and the LLM picks the node to expand;
  Reflector - generates tuning insights from the search records, keeps them
              in short-term memory (STM) with a confidence score, up/down-votes
              them against benchmark evidence, promotes validated ones to
              long-term memory (LTM) and retrieves the top-k by context
              similarity x confidence for the next proposal.

Ablation modes reproduce the paper's Figure 10 ladder (no info -> workload
info -> hardware info -> tree search -> static insights -> dynamic insights ->
validation = full) plus the one-shot LLM-Default baseline.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.tuning_oracle import BudgetExhausted, OracleClient  # noqa: E402

DEFAULT_MODEL = ROOT / "data" / "downloads" / "Qwen2.5-0.5B-Instruct"
MEMORY_KNOBS = ("block_cache_mb", "write_buffer_size_mb", "max_write_buffer_number")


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


# ----------------------------------------------------------------------------
# LLM backend
# ----------------------------------------------------------------------------


class LocalLLM:
    """Local open-weight instruction model, greedy decoding (reproducible, offline)."""

    def __init__(self, model_dir: Path, log_path: Path | None = None):
        self.model_dir = model_dir
        self.log_path = log_path
        self.calls = 0
        self.tokens = 0
        self.parsed = 0
        self._model = None
        self._tok = None
        self._torch = None

    def _load(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        # fixed thread count: greedy decoding then gives the same tokens run to run
        torch.set_num_threads(int(os.environ.get("STX_TORCH_THREADS", "2")))
        self._torch = torch
        self._tok = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True)
        self._model = AutoModelForCausalLM.from_pretrained(self.model_dir, local_files_only=True,
                                                           torch_dtype=torch.float32)
        self._model.eval()

    def ask(self, role: str, prompt: str, max_new_tokens: int) -> tuple[dict | None, str]:
        self._load()
        msgs = [
            {"role": "system", "content": "You are a careful storage-system tuning agent. Answer with JSON only."},
            {"role": "user", "content": prompt},
        ]
        text = self._tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = self._tok(text, return_tensors="pt")
        with self._torch.no_grad():
            out = self._model.generate(**inputs, do_sample=False, max_new_tokens=max_new_tokens,
                                       temperature=None, top_p=None, top_k=None,
                                       pad_token_id=self._tok.eos_token_id)
        gen = out[0, inputs["input_ids"].shape[1]:]
        response = self._tok.decode(gen, skip_special_tokens=True)
        parsed = extract_json_object(response)
        self.calls += 1
        self.tokens += int(inputs["input_ids"].shape[1] + gen.shape[0])
        self.parsed += int(parsed is not None)
        if self.log_path is not None:
            with open(self.log_path, "a") as f:
                f.write(json.dumps({"call": self.calls, "role": role, "prompt": prompt,
                                    "response": response, "parsed": parsed}) + "\n")
        return parsed, response


class NoLLM:
    """Heuristic backend for quick local checks: every LLM call returns nothing."""

    calls = tokens = parsed = 0

    def ask(self, role: str, prompt: str, max_new_tokens: int) -> tuple[dict | None, str]:
        return None, ""


# ----------------------------------------------------------------------------
# data structures
# ----------------------------------------------------------------------------


@dataclass
class Insight:
    text: str
    parameter: str
    direction: str  # "up", "down" or "set"
    value: object = None
    confidence: float = 0.5
    tags: tuple = ()
    source_nodes: list = field(default_factory=list)
    memory: str = "stm"


@dataclass
class Node:
    node_id: str
    parent_id: str | None
    config: dict
    digest: dict | None = None
    depth: int = 0


# Static long-term insights: generic RocksDB tuning knowledge of the kind the
# paper seeds from historical tuning records ("+Static Insights").
STATIC_INSIGHTS = [
    Insight("For read-heavy or skewed workloads, give most of the memory budget to the block cache.",
            "block_cache_mb", "up", confidence=0.75, tags=("read", "skew", "io")),
    Insight("Bloom filters (about 10 bits per key) avoid most disk reads for lookups of keys absent from an SST file.",
            "bloom_bits_per_key", "set", 10, confidence=0.72, tags=("point", "io")),
    Insight("When point lookups are still I/O-bound, more bloom bits per key (16+) cut the remaining false positives.",
            "bloom_bits_per_key", "up", confidence=0.5, tags=("point", "io")),
    Insight("When reads are I/O-bound, stronger compression (zstd) shrinks the data so more of it stays in memory.",
            "compression", "set", "zstd", confidence=0.5, tags=("io",)),
    Insight("With a large block cache, direct reads avoid double caching in the OS page cache.",
            "use_direct_reads", "set", True, confidence=0.5, tags=("read", "skew")),
    Insight("Larger write buffers reduce flush frequency and write amplification for write-heavy workloads.",
            "write_buffer_size_mb", "up", confidence=0.66, tags=("write", "stall")),
    Insight("A higher level0_file_num_compaction_trigger cuts L0->L1 compaction amplification for writes.",
            "level0_file_num_compaction_trigger", "up", confidence=0.55, tags=("write", "compaction")),
    Insight("More background jobs keep compaction ahead of ingest when write stalls or compaction backlog appear.",
            "max_background_jobs", "up", confidence=0.62, tags=("write", "compaction", "stall")),
    Insight("When CPU-bound, LZ4 compression costs less CPU than snappy or zstd at a similar ratio.",
            "compression", "set", "lz4", confidence=0.55, tags=("cpu",)),
    Insight("When CPU-bound and most reads hit the block cache, disabling compression removes decompression cost.",
            "compression", "set", "none", confidence=0.45, tags=("cpu", "read")),
    Insight("About two background jobs per CPU core keep flushes and compactions running in parallel.",
            "max_background_jobs", "up", confidence=0.55, tags=("compaction", "cpu", "write")),
    Insight("bytes_per_sync of about 1 MB smooths write-back bursts and tail latency.",
            "bytes_per_sync_kb", "set", 1024, confidence=0.5, tags=("latency", "write")),
    Insight("Larger data blocks (16 KB) speed up range scans and shrink index memory.",
            "block_size_kb", "set", 16, confidence=0.5, tags=("scan",)),
    Insight("Pipelined writes raise write throughput with many concurrent writers.",
            "enable_pipelined_write", "set", True, confidence=0.45, tags=("write", "cpu")),
    Insight("A larger max_bytes_for_level_base reduces L0->L1 rewrite cost when write buffers are large.",
            "max_bytes_for_level_base_mb", "up", confidence=0.45, tags=("write", "compaction")),
]


MODES = {
    # info: what the prompts contain; tree: tree search with LLM node selection;
    # static/dynamic: LTM seed insights / Reflector-managed insights; validation: checker.
    "no_info": dict(branch=1, tree=False, info=(), static=False, dynamic=False, validation=False, top_k=0),
    "workload_info": dict(branch=1, tree=False, info=("workload", "digest"), static=False, dynamic=False, validation=False, top_k=0),
    "hardware_info": dict(branch=1, tree=False, info=("workload", "digest", "hardware"), static=False, dynamic=False, validation=False, top_k=0),
    "tree_search": dict(branch=3, tree=True, info=("workload", "digest", "hardware"), static=False, dynamic=False, validation=False, top_k=0),
    "static_insights": dict(branch=3, tree=True, info=("workload", "digest", "hardware"), static=True, dynamic=False, validation=False, top_k=8),
    "dynamic_insights": dict(branch=3, tree=True, info=("workload", "digest", "hardware"), static=True, dynamic=True, validation=False, top_k=8),
    "full": dict(branch=3, tree=True, info=("workload", "digest", "hardware"), static=True, dynamic=True, validation=True, top_k=8),
    "llm_default": dict(branch=3, tree=False, info=("workload", "digest", "hardware"), static=False, dynamic=False, validation=False, top_k=0, one_shot=True),
}


# ----------------------------------------------------------------------------
# agents
# ----------------------------------------------------------------------------


class Executor:
    """Runs a configuration on the sandboxed benchmark; one oracle trial per run."""

    def __init__(self, oracle: OracleClient):
        self.oracle = oracle

    def run(self, config: dict) -> dict:
        return self.oracle.benchmark(config)


class Extractor:
    """Builds the performance digest and applies abnormal-value checks."""

    def digest(self, raw: dict) -> dict:
        m = raw.get("metrics") or {}
        valid = bool(raw.get("valid")) and "throughput_ops_per_s" in m
        errors = list(raw.get("errors") or [])
        if valid and (m["throughput_ops_per_s"] <= 0 or m["throughput_ops_per_s"] > 1e8 or m.get("p99_latency_us", 1) <= 0):
            valid = False
            errors.append("abnormal metric checker rejected the output")
        d = {"valid": valid, "errors": errors}
        if valid:
            d.update({k: m[k] for k in ("throughput_ops_per_s", "p99_latency_us", "block_cache_hit_ratio",
                                         "page_cache_hit_ratio", "device_reads_per_op", "write_amplification",
                                         "write_stall_fraction", "cpu_util", "io_util", "compaction_util",
                                         "memory_used_mb", "swap_used_mb") if k in m})
            d["summary"] = self.summary(d)
        else:
            d["throughput_ops_per_s"] = 0.0
            d["summary"] = "invalid configuration: " + "; ".join(errors)[:300]
            if "memory_used_mb" in m:
                d["memory_used_mb"] = m["memory_used_mb"]
        return d

    @staticmethod
    def summary(d: dict) -> str:
        notes = []
        if d.get("swap_used_mb", 0) > 0:
            notes.append("swapping: memory over the RAM limit")
        if d.get("write_stall_fraction", 0) > 0.01:
            notes.append("write stalls: compaction or flush falls behind")
        if d.get("io_util", 0) > 0.8:
            notes.append(f"I/O-bound ({d.get('device_reads_per_op', 0):.2f} device reads/op)")
        if d.get("cpu_util", 0) > 0.85:
            notes.append("CPU-bound")
        if d.get("block_cache_hit_ratio", 1) < 0.5:
            notes.append(f"low block cache hit ratio {d.get('block_cache_hit_ratio', 0):.2f}")
        if d.get("write_amplification", 0) > 15:
            notes.append(f"high write amplification {d['write_amplification']:.1f}")
        return "; ".join(notes) or "balanced run"


class Checker:
    """Pre-execution validation: schema, domain constraints and a memory budget
    check calibrated by the memory the benchmark actually reported."""

    def __init__(self, task: dict):
        self.space = task["config_space"]
        self.default = task["default_config"]
        self.hw = task["hardware"]
        self.wl = task["workload"]
        self.calibration = 1.0
        self.cap_mb = float("inf")  # learned from out-of-memory failures
        self.blacklist: set = set()  # (option, value) pairs this deployment rejected
        self.observe(self.default, task.get("default_result") or {})

    def estimate_mb(self, c: dict) -> float:
        n = float(self.wl["num_keys"])
        entry = self.wl["key_bytes"] + self.wl["value_bytes"] + 12
        est = c["block_cache_mb"] * 1.05 + c["write_buffer_size_mb"] * c["max_write_buffer_number"]
        if not c["cache_index_and_filter_blocks"]:
            est += n * c["bloom_bits_per_key"] / 8 / 2**20
            est += n * entry / (c["block_size_kb"] * 1024) * 30 / 2**20
        est += 150 + 2 * self.wl["client_threads"]
        return est * self.calibration

    def observe(self, config: dict, raw: dict) -> None:
        errors = " ".join(str(e) for e in raw.get("errors") or []).lower()
        if not raw.get("valid") and ("not linked" in errors or "not supported" in errors):
            c = dict(self.default)
            c.update(config)
            if "zstd" in errors:
                self.blacklist.add(("compression", "zstd"))
            if "lz4" in errors:
                self.blacklist.add(("compression", "lz4"))
            if "direct i/o" in errors:
                self.blacklist.add(("use_direct_reads", True))
            return
        mem = (raw.get("metrics") or {}).get("memory_used_mb")
        if not raw.get("valid") and mem and any("memory" in str(e).lower() for e in raw.get("errors") or []):
            # the run was killed for memory: the usable budget is below what this config needed
            self.cap_mb = min(self.cap_mb, 0.9 * self.estimate_mb(dict(self.default, **config)))
            return
        if mem and raw.get("valid") and config:
            c = dict(self.default)
            c.update(config)
            raw_est = self.estimate_mb(c) / self.calibration
            ratio = mem / max(1.0, raw_est)
            self.calibration = max(0.5, min(1.5, 0.5 * self.calibration + 0.5 * ratio))

    def budget_mb(self) -> float:
        return min(self.hw["memory_mb"] * 0.88 - 200, self.cap_mb)

    def normalize(self, edit: dict, base: dict) -> dict | None:
        c = dict(base)
        for k, v in edit.items():
            if k not in self.space:
                return None
            allowed = self.space[k]
            if isinstance(allowed[0], bool):
                if isinstance(v, str):
                    v = v.strip().lower() in ("true", "1", "yes", "on")
                v = bool(v)
            elif isinstance(allowed[0], str):
                v = str(v).lower()
            else:
                try:
                    v = int(float(v))
                except (TypeError, ValueError):
                    return None
            if v not in allowed:
                return None
            c[k] = v
        return c

    def violations(self, c: dict) -> list[str]:
        errs = [f"{k}={v} rejected by this deployment" for k, v in self.blacklist if c.get(k) == v]
        if c["level0_slowdown_writes_trigger"] < c["level0_file_num_compaction_trigger"]:
            errs.append("slowdown trigger below compaction trigger")
        if c["min_write_buffer_number_to_merge"] >= c["max_write_buffer_number"]:
            errs.append("min_write_buffer_number_to_merge >= max_write_buffer_number")
        if self.estimate_mb(c) > self.budget_mb():
            errs.append("memory budget")
        return errs

    def repair(self, c: dict) -> dict:
        c = dict(c)
        for k, v in self.blacklist:
            if c.get(k) == v:
                c[k] = self.default[k] if (k, self.default[k]) not in self.blacklist else \
                    next(x for x in self.space[k] if (k, x) not in self.blacklist)
        sl = self.space["level0_slowdown_writes_trigger"]
        while c["level0_slowdown_writes_trigger"] < c["level0_file_num_compaction_trigger"] and c["level0_slowdown_writes_trigger"] != sl[-1]:
            c["level0_slowdown_writes_trigger"] = sl[sl.index(c["level0_slowdown_writes_trigger"]) + 1]
        if c["level0_slowdown_writes_trigger"] < c["level0_file_num_compaction_trigger"]:
            c["level0_file_num_compaction_trigger"] = self.default["level0_file_num_compaction_trigger"]
        while c["min_write_buffer_number_to_merge"] >= c["max_write_buffer_number"]:
            vals = self.space["min_write_buffer_number_to_merge"]
            i = vals.index(c["min_write_buffer_number_to_merge"])
            if i == 0:
                c["max_write_buffer_number"] = self.space["max_write_buffer_number"][1]
                break
            c["min_write_buffer_number_to_merge"] = vals[i - 1]
        for _ in range(30):
            if self.estimate_mb(c) <= self.budget_mb():
                break
            mem = {"block_cache_mb": c["block_cache_mb"] * 1.05,
                   "write_buffer_size_mb": c["write_buffer_size_mb"] * c["max_write_buffer_number"]}
            knob = max(mem, key=mem.get)
            vals = self.space[knob]
            i = vals.index(c[knob])
            if i == 0:
                if c["max_write_buffer_number"] > self.space["max_write_buffer_number"][0]:
                    vals = self.space["max_write_buffer_number"]
                    c["max_write_buffer_number"] = vals[vals.index(c["max_write_buffer_number"]) - 1]
                    if c["min_write_buffer_number_to_merge"] >= c["max_write_buffer_number"]:
                        c["min_write_buffer_number_to_merge"] = 1
                    continue
                if not c["cache_index_and_filter_blocks"]:
                    c["cache_index_and_filter_blocks"] = True
                    continue
                break
            c[knob] = vals[i - 1]
        return c

    def largest_fitting(self, c: dict, knob: str, frac: float = 0.75) -> object:
        vals = self.space[knob]
        best = c[knob]
        for v in vals:
            trial = dict(c)
            trial[knob] = v
            if self.estimate_mb(trial) <= self.budget_mb() * frac:
                best = v
        return best


class Reflector:
    """Insight generation and STM/LTM management with confidence scores."""

    def __init__(self, llm, static: bool, top_k: int, context_tags: set):
        self.llm = llm
        self.top_k = top_k
        self.context = context_tags
        self.stm: list[Insight] = []
        self.ltm: list[Insight] = [Insight(**{**i.__dict__, "memory": "ltm", "source_nodes": []}) for i in STATIC_INSIGHTS] if static else []

    def retrieve(self, digest: dict | None = None) -> list[Insight]:
        context = self.context | bottleneck_tags(digest)
        scored = []
        for ins in self.ltm + self.stm:
            sim = 0.35 + 0.65 * (len(context & set(ins.tags)) / max(1, len(ins.tags))) if ins.tags else 0.6
            scored.append((sim * ins.confidence, ins))
        scored.sort(key=lambda x: -x[0])
        return [i for _, i in scored[: self.top_k]]

    def _merge(self, new: Insight) -> None:
        for ins in self.stm + self.ltm:
            if ins.parameter == new.parameter and ins.direction == new.direction and ins.value == new.value:
                ins.confidence = min(0.95, (ins.confidence + new.confidence) / 2 + 0.05)
                ins.source_nodes.extend(new.source_nodes)
                return
        self.stm.append(new)

    def generate(self, nodes: list[Node], space: dict) -> None:
        records = []
        by_id = {n.node_id: n for n in nodes}
        for n in nodes[-9:]:
            p = by_id.get(n.parent_id or "")
            if not p or not n.digest or not p.digest or not n.digest["valid"] or not p.digest["valid"]:
                continue
            changes = {k: v for k, v in n.config.items() if p.config.get(k) != v}
            records.append(f"{changes}: throughput {p.digest['throughput_ops_per_s']:.0f} -> {n.digest['throughput_ops_per_s']:.0f}, "
                           f"p99 {p.digest['p99_latency_us']:.0f} -> {n.digest['p99_latency_us']:.0f} us")
        if records:
            prompt = ("Infer up to 3 reusable RocksDB tuning insights from these benchmarked edits (parent -> child).\n"
                      + "\n".join(records)
                      + '\nAnswer JSON only: {"insights": [{"parameter": "<option>", "direction": "up" or "down", '
                        '"confidence": 0.4-0.9, "text": "<short reason>"}]}')
            parsed, _ = self.llm.ask("reflector", prompt, 110)
            for item in (parsed or {}).get("insights", [])[:3] if isinstance((parsed or {}).get("insights"), list) else []:
                if not isinstance(item, dict):
                    continue
                param = str(item.get("parameter", ""))
                direction = str(item.get("direction", "")).lower()
                if param not in space or direction not in ("up", "down"):
                    continue
                try:
                    conf = min(0.9, max(0.4, float(item.get("confidence", 0.55))))
                except (TypeError, ValueError):
                    conf = 0.55
                self._merge(Insight(str(item.get("text") or f"{direction} {param}")[:160], param, direction,
                                    confidence=conf, tags=tuple(self.context)))
        # evidence-derived insights from parent -> child deltas
        for n in nodes:
            p = by_id.get(n.parent_id or "")
            if not p or not n.digest or not p.digest or not n.digest["valid"] or not p.digest["valid"]:
                continue
            gain = n.digest["throughput_ops_per_s"] / max(1.0, p.digest["throughput_ops_per_s"]) - 1.0
            if abs(gain) < 0.03:
                continue
            for k, v in n.config.items():
                old = p.config.get(k)
                if old == v:
                    continue
                if isinstance(v, bool) or isinstance(v, str):
                    if gain > 0:
                        self._merge(Insight(f"setting {k}={v} improved throughput here", k, "set", v, 0.58,
                                            tuple(self.context), [p.node_id, n.node_id]))
                    continue
                up = v > old
                good_dir = "up" if (up == (gain > 0)) else "down"
                self._merge(Insight(f"{'raising' if good_dir == 'up' else 'lowering'} {k} helped throughput here",
                                    k, good_dir, None, 0.58, tuple(self.context), [p.node_id, n.node_id]))

    def update(self, nodes: list[Node]) -> None:
        """Validator: up/down-vote every insight against observed parent->child outcomes."""
        by_id = {n.node_id: n for n in nodes}
        for ins in list(self.stm) + list(self.ltm):
            score = 0
            for n in nodes:
                p = by_id.get(n.parent_id or "")
                if not p or not n.digest or not p.digest or not n.digest["valid"] or not p.digest["valid"]:
                    continue
                old, new = p.config.get(ins.parameter), n.config.get(ins.parameter)
                if old == new:
                    continue
                if ins.direction == "set":
                    followed = new == ins.value
                elif isinstance(new, (int, float)) and not isinstance(new, bool):
                    followed = (new > old) == (ins.direction == "up")
                else:
                    continue
                improved = n.digest["throughput_ops_per_s"] > p.digest["throughput_ops_per_s"] * 1.02
                hurt = n.digest["throughput_ops_per_s"] < p.digest["throughput_ops_per_s"] * 0.98
                if followed and improved or (not followed and hurt):
                    score += 1
                elif followed and hurt or (not followed and improved):
                    score -= 1
            ins.confidence = max(0.05, min(0.95, ins.confidence + 0.08 * score))
            if ins in self.stm:
                if ins.confidence >= 0.72:
                    ins.memory = "ltm"
                    self.stm.remove(ins)
                    self.ltm.append(ins)
                elif ins.confidence <= 0.2:
                    self.stm.remove(ins)
            elif ins.confidence < 0.3:
                ins.memory = "stm"
                self.ltm.remove(ins)
                self.stm.append(ins)

    def to_json(self) -> dict:
        return {"stm": [i.__dict__ for i in self.stm], "ltm": [i.__dict__ for i in self.ltm]}


class Searcher:
    def __init__(self, task: dict, settings: dict, llm, checker: Checker):
        self.task = task
        self.space = task["config_space"]
        self.s = settings
        self.llm = llm
        self.checker = checker
        self.invalid_proposals = 0
        self.llm_candidates = 0
        self.mem_frac = 0.75

    # ---- prompt context --------------------------------------------------
    def context(self, node: Node) -> str:
        parts = ["Tune RocksDB " + str(self.task.get("engine_version", "")) + " for maximum throughput."]
        info = self.s["info"]
        if "workload" in info:
            w = self.task["workload"]
            parts.append(f"Workload: {w['description']}; {w['num_keys']:,} keys of {w['key_bytes']}+{w['value_bytes']} bytes, "
                         f"{w['client_threads']} client threads.")
        if "hardware" in info:
            h = self.task["hardware"]
            parts.append(f"Hardware: {h['cpu_cores']} CPU cores, {h['memory_mb']} MB RAM (+{h.get('swap_mb', 0)} MB swap), "
                         f"{h['storage'].replace('_', ' ')}. Memory use above RAM swaps; above RAM+swap the run is killed.")
        changed = {k: v for k, v in node.config.items() if self.task["default_config"].get(k) != v}
        parts.append(f"Current configuration (options changed from default): {json.dumps(changed)}")
        if "digest" in info and node.digest and node.digest.get("valid"):
            d = node.digest
            parts.append(f"Current result: {d['throughput_ops_per_s']:.0f} ops/s, p99 {d['p99_latency_us']:.0f} us, "
                         f"block cache hit {d.get('block_cache_hit_ratio', 0):.2f}, device reads/op {d.get('device_reads_per_op', 0):.2f}, "
                         f"write stall {d.get('write_stall_fraction', 0):.3f}, cpu {d.get('cpu_util', 0):.2f}, io {d.get('io_util', 0):.2f}, "
                         f"memory {d.get('memory_used_mb', 0):.0f} MB. {d.get('summary', '')}")
        return "\n".join(parts)

    def space_text(self) -> str:
        return "Options and allowed values: " + "; ".join(f"{k}={v}" for k, v in self.space.items())

    # ---- proposals -------------------------------------------------------
    def propose(self, node: Node, insights: list[Insight], seen: set, want: int) -> list[dict]:
        prompt = (self.context(node) + "\n"
                  + ("Tuning insights:\n" + "\n".join(f"- {i.text} (confidence {i.confidence:.2f})" for i in insights) + "\n" if insights else "")
                  + self.space_text() + "\n"
                  + f"Propose {want} different edits of the current configuration, each changing 1-3 options. "
                  + 'Answer JSON only: {"candidates": [{"<option>": <value>, ...}, ...]}')
        parsed, response = self.llm.ask("searcher_propose", prompt, 30 + 28 * want)
        edits = self._edits(parsed, response)
        out: list[dict] = []
        for edit in edits:
            cfg = self.checker.normalize(edit, node.config)
            if cfg is None:
                self.invalid_proposals += 1
                if not self.s["validation"] and isinstance(edit, dict) and edit:
                    raw = dict(node.config)
                    raw.update(edit)
                    out.append(raw)  # unchecked: goes to the benchmark as proposed
                continue
            if self.s["validation"]:
                if self.checker.violations(cfg):
                    self.invalid_proposals += 1
                    cfg = self.checker.repair(cfg)
            key = json.dumps(cfg, sort_keys=True)
            if key in seen or cfg == node.config:
                continue
            seen.add(key)
            out.append(cfg)
            self.llm_candidates += 1
            if len(out) >= want:
                break
        return out

    def _edits(self, parsed, response: str) -> list[dict]:
        edits: list[dict] = []
        if isinstance(parsed, dict):
            cands = parsed.get("candidates")
            if isinstance(cands, list):
                edits.extend(c for c in cands if isinstance(c, dict))
            elif any(k in self.space for k in parsed):
                edits.append({k: v for k, v in parsed.items() if k in self.space})
        if not edits and response:
            # salvage "option": value pairs from a malformed answer
            found = {}
            for k in self.space:
                m = re.search(rf'"{re.escape(k)}"\s*:\s*("?)([A-Za-z0-9_.]+)\1', response)
                if m:
                    found[k] = m.group(2)
            if found:
                edits.append(found)
        return edits

    def insight_edits(self, node: Node, insights: list[Insight], seen: set, want: int,
                      touched: dict | None = None) -> list[dict]:
        """Insight-guided candidates (budget-aware jumps for memory knobs).

        Insights whose option was already edited on the path to this node are
        tried last, so the search does not keep walking down one knob.
        """
        out = []
        touched = touched or {}
        ordered = sorted(insights, key=lambda i: touched.get(i.parameter, 0))
        if want >= 1 and (node.parent_id is None or want >= 2):
            # one candidate applies the top insights together (a multi-option edit,
            # as in the paper's example of resizing two memory knobs at once)
            combo = dict(node.config)
            used = set()
            for ins in ordered:
                if len(used) >= 6 or ins.confidence <= 0.45 or ins.parameter in used or ins.parameter not in self.space:
                    continue
                nxt = self.apply(combo, ins, 0)
                if nxt is not None:
                    combo = nxt
                    used.add(ins.parameter)
            if len(used) >= 2:
                if self.s["validation"] and self.checker.violations(combo):
                    combo = self.checker.repair(combo)
                key = json.dumps(combo, sort_keys=True)
                if key not in seen and combo != node.config:
                    seen.add(key)
                    out.append(combo)
        for step in (0, 1, 2):
            for ins in ordered:
                if len(out) >= want:
                    return out
                if ins.confidence <= 0.4 or ins.parameter not in self.space:
                    continue
                cfg = self.apply(node.config, ins, step)
                if cfg is None:
                    continue
                if self.s["validation"] and self.checker.violations(cfg):
                    cfg = self.checker.repair(cfg)
                key = json.dumps(cfg, sort_keys=True)
                if key in seen or cfg == node.config:
                    continue
                seen.add(key)
                out.append(cfg)
        return out

    def apply(self, config: dict, ins: Insight, step: int) -> dict | None:
        c = dict(config)
        vals = self.space[ins.parameter]
        cur = c[ins.parameter]
        if ins.direction == "set":
            if ins.value not in vals or cur == ins.value:
                return None
            if self.s["validation"] and (ins.parameter, ins.value) in self.checker.blacklist:
                return None
            c[ins.parameter] = ins.value
            return c
        i = vals.index(cur)
        if ins.direction == "up":
            if i == len(vals) - 1:
                return None
            if ins.parameter in MEMORY_KNOBS and step == 0 and self.s["validation"]:
                target = self.checker.largest_fitting(c, ins.parameter, self.mem_frac)
                if vals.index(target) > i:
                    c[ins.parameter] = target
                    return c
            c[ins.parameter] = vals[min(len(vals) - 1, i + (2 if step == 0 else 1 if step == 1 else 3))]
        else:
            if i == 0:
                return None
            c[ins.parameter] = vals[max(0, i - (1 if step != 2 else 2))]
        return c

    # ---- selection -------------------------------------------------------
    def select(self, children: list[Node], frontier: list[Node]) -> Node | None:
        valid = [n for n in children if n.digest and n.digest["valid"]]
        if not self.s["tree"]:
            return valid[-1] if valid else None
        pool = valid + [n for n in frontier if n not in valid and n.digest and n.digest["valid"]][:3]
        if not pool:
            return None
        best = max(pool, key=lambda n: (n.digest["throughput_ops_per_s"], -n.digest["p99_latency_us"]))
        if len(pool) == 1:
            return pool[0]
        lines = [f"{i}: {n.digest['throughput_ops_per_s']:.0f} ops/s, p99 {n.digest['p99_latency_us']:.0f} us, "
                 f"{n.digest.get('summary', '')}" for i, n in enumerate(pool)]
        prompt = ("Select the most promising configuration node to expand next in the tuning tree. "
                  "Prioritize throughput, then lower p99 latency.\n" + "\n".join(lines)
                  + '\nAnswer JSON only: {"selected_index": <int>}')
        parsed, _ = self.llm.ask("searcher_select", prompt, 16)
        try:
            idx = int((parsed or {}).get("selected_index"))
            chosen = pool[idx]
        except (TypeError, ValueError, IndexError):
            return best
        # soft comparison guard: an LLM pick far below the best measured node is overridden
        if chosen.digest["throughput_ops_per_s"] < 0.95 * best.digest["throughput_ops_per_s"]:
            return best
        return chosen


# ----------------------------------------------------------------------------
# tuning loop
# ----------------------------------------------------------------------------


def bottleneck_tags(digest: dict | None) -> set:
    """Context derived from the performance digest of the node being expanded."""
    tags = set()
    if not digest or not digest.get("valid"):
        return tags
    if digest.get("io_util", 0) > 0.6 or digest.get("device_reads_per_op", 0) > 0.3:
        tags.add("io")
    if digest.get("cpu_util", 0) > 0.8:
        tags.add("cpu")
    if digest.get("write_stall_fraction", 0) > 0.005:
        tags.add("stall")
    if digest.get("compaction_util", 0) > 0.6:
        tags.add("compaction")
    if digest.get("block_cache_hit_ratio", 1) < 0.5:
        tags.add("read")
    return tags


def context_tags(task: dict) -> set:
    w = task["workload"]
    tags = set()
    if w.get("get", 0) + w.get("scan", 0) >= 0.6:
        tags.add("read")
    if w.get("put", 0) >= 0.3:
        tags.add("write")
    if w.get("scan", 0) >= 0.3:
        tags.add("scan")
    if w.get("get", 0) >= 0.3:
        tags.add("point")
    if w.get("key_distribution") == "zipfian":
        tags.add("skew")
    tags.add("latency")
    return tags


def path_edits(node: Node, by_id: dict) -> dict:
    """How often each option was changed along the path root -> node."""
    counts: dict = {}
    while node.parent_id and node.parent_id in by_id:
        parent = by_id[node.parent_id]
        for k, v in node.config.items():
            if parent.config.get(k) != v:
                counts[k] = counts.get(k, 0) + 1
        node = parent
    return counts


def tune(oracle: OracleClient, mode: str, llm, log_dir: Path | None) -> dict:
    task = oracle.task
    s = MODES[mode]
    checker = Checker(task)
    extractor = Extractor()
    executor = Executor(oracle)
    reflector = Reflector(llm, static=s["static"], top_k=s["top_k"], context_tags=context_tags(task))
    searcher = Searcher(task, s, llm, checker)
    root = Node("root", None, dict(task["default_config"]), extractor.digest(task["default_result"]), 0)
    nodes = [root]
    seen = {json.dumps(root.config, sort_keys=True)}
    current, best = root, root
    stale = 0
    counter = 0
    rounds = 0
    empty_rounds = 0
    try:
        while oracle.trials_left > 0 and rounds < 3 * task["budget"]["trials"] and empty_rounds < 4:
            rounds += 1
            want = min(s["branch"], oracle.trials_left)
            insights = reflector.retrieve(current.digest) if s["top_k"] else []
            configs = []
            touched = path_edits(current, {n.node_id: n for n in nodes})
            if s["static"] or s["dynamic"]:
                # the most relevant insight always gets one child; the LLM proposes the rest
                configs += searcher.insight_edits(current, insights, seen, 1 if want > 1 else want, touched)
            if len(configs) < want:
                configs += searcher.propose(current, insights, seen, want - len(configs))
            if (s["static"] or s["dynamic"]) and len(configs) < want:
                configs += searcher.insight_edits(current, insights, seen, want - len(configs), touched)
            if not configs:
                if s.get("one_shot"):
                    break
                empty_rounds += 1
                continue
            empty_rounds = 0
            children = []
            for cfg in configs[:want]:
                raw = executor.run(cfg)
                checker.observe(cfg, raw)
                counter += 1
                node = Node(f"n{counter}", current.node_id, raw.get("config") or cfg, extractor.digest(raw), current.depth + 1)
                children.append(node)
                nodes.append(node)
            prev_best = best.digest["throughput_ops_per_s"]
            for n in children:
                if n.digest["valid"] and n.digest["throughput_ops_per_s"] > best.digest["throughput_ops_per_s"]:
                    best = n
            if s.get("one_shot"):
                break
            frontier = sorted((n for n in nodes if n.digest and n.digest["valid"]),
                              key=lambda n: -n.digest["throughput_ops_per_s"])
            chosen = searcher.select(children, frontier)
            if chosen is not None:
                current = chosen
            if s["dynamic"]:
                reflector.generate(nodes, searcher.space)
                reflector.update(nodes)
            stale = stale + 1 if best.digest["throughput_ops_per_s"] < prev_best * 1.01 else 0
            if s["tree"] and stale >= 3 and current is not best:
                current = best  # backtrack to the best node after three flat rounds
                stale = 0
    except BudgetExhausted:
        pass
    summary = {
        "mode": mode,
        "instance": task["instance_id"],
        "trials_used": oracle.trials_used,
        "best_node": best.node_id,
        "best_config": best.config,
        "best_digest": best.digest,
        "llm_calls": llm.calls,
        "llm_tokens": llm.tokens,
        "llm_parsed": llm.parsed,
        "llm_candidates": searcher.llm_candidates,
        "invalid_proposals": searcher.invalid_proposals,
        "insights": reflector.to_json(),
        "nodes": [n.__dict__ for n in nodes],
    }
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / f"{task['instance_id']}_{mode}.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True)
    parser.add_argument("--mode", choices=sorted(MODES), default="full")
    parser.add_argument("--llm-backend", choices=["local", "none"], default="local")
    parser.add_argument("--llm-model-dir", type=Path, default=Path(os.environ.get("STX_LLM_MODEL_DIR", DEFAULT_MODEL)))
    parser.add_argument("--log-dir", type=Path, default=None, help="optional directory for the tuning trace")
    parser.add_argument("--branch", type=int, default=None, help="override child nodes per expansion (paper Table 5)")
    parser.add_argument("--top-k", type=int, default=None, help="override retrieved insights per expansion (paper Table 6)")
    args = parser.parse_args()
    oracle = OracleClient(args.task)
    if args.branch is not None:
        MODES[args.mode]["branch"] = max(1, args.branch)
    if args.top_k is not None:
        MODES[args.mode]["top_k"] = max(0, args.top_k)
    if args.llm_backend == "local":
        if not (args.llm_model_dir / "config.json").exists():
            raise SystemExit(f"missing LLM weights under {args.llm_model_dir}; run scripts/download.sh")
        log_path = None
        if args.log_dir is not None:
            args.log_dir.mkdir(parents=True, exist_ok=True)
            log_path = args.log_dir / f"{oracle.task['instance_id']}_{args.mode}_llm.jsonl"
        llm = LocalLLM(args.llm_model_dir, log_path)
    else:
        llm = NoLLM()
    summary = tune(oracle, args.mode, llm, args.log_dir)
    print(json.dumps({k: summary[k] for k in ("mode", "instance", "trials_used", "best_node", "llm_calls",
                                              "llm_tokens", "llm_parsed", "llm_candidates", "invalid_proposals")}))
    oracle.close()


if __name__ == "__main__":
    main()

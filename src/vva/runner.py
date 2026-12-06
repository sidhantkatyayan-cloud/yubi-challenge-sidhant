"""Sharded, deterministic benchmark/evaluation harness."""
from __future__ import annotations

import json
import time
from collections import Counter
from multiprocessing import Pool
from typing import Dict, List

from .engine import audit_call
from .generator import generate_call
from .rules import RULE_IDS
from .stats import percentile, wilson


def _shard(args):
    seed, lo, hi, p_violation, sample_cap = args
    tp, fp, fn = Counter(), Counter(), Counter()
    lat: List[int] = []
    crit = 0
    sample = []
    for i in range(lo, hi):
        call, truth = generate_call(seed, i, p_violation)
        t0 = time.perf_counter_ns()
        vs = audit_call(call)
        lat.append(time.perf_counter_ns() - t0)
        pred = {v.rule_id for v in vs}
        for r in RULE_IDS:
            if r in pred and r in truth:
                tp[r] += 1
            elif r in pred:
                fp[r] += 1
            elif r in truth:
                fn[r] += 1
        if any(v.severity == "CRITICAL" for v in vs):
            crit += 1
        if vs and len(sample) < sample_cap:
            sample.extend(
                {"call_id": v.call_id, "rule": v.rule_id, "sev": v.severity, "turn": v.turn_idx, "evidence": v.evidence}
                for v in vs[:2])
    return dict(tp=tp, fp=fp, fn=fn, lat=lat, crit=crit, sample=sample)


def run_eval(n_calls: int, seed: int = 7, workers: int = 1, p_violation: float = 0.15, sample_cap: int = 20) -> Dict:
    step = -(-n_calls // max(1, workers * 4))
    jobs = [(seed, lo, min(n_calls, lo + step), p_violation, sample_cap) for lo in range(0, n_calls, step)]
    t0 = time.perf_counter()
    if workers > 1:
        with Pool(workers) as p:
            parts = p.map(_shard, jobs)
    else:
        parts = [_shard(j) for j in jobs]
    wall = time.perf_counter() - t0

    tp, fp, fn = Counter(), Counter(), Counter()
    lat: List[int] = []
    crit, sample = 0, []
    for p in parts:
        tp.update(p["tp"]); fp.update(p["fp"]); fn.update(p["fn"])
        lat.extend(p["lat"]); crit += p["crit"]; sample.extend(p["sample"])
    lat.sort()
    rules = {}
    for r in RULE_IDS:
        P, N = tp[r] + fp[r], tp[r] + fn[r]
        rules[r] = dict(tp=tp[r], fp=fp[r], fn=fn[r],
                        precision=tp[r] / P if P else 1.0, recall=tp[r] / N if N else 1.0,
                        recall_ci95=wilson(tp[r], N), precision_ci95=wilson(tp[r], P))
    return dict(
        n_calls=n_calls, seed=seed, workers=workers, p_violation=p_violation,
        wall_s=wall, calls_per_s=n_calls / wall,
        latency_us=dict(p50=percentile(lat, .50) / 1e3, p95=percentile(lat, .95) / 1e3,
                        p99=percentile(lat, .99) / 1e3, max=lat[-1] / 1e3),
        critical_calls=crit, rules=rules, sample=sample[:40],
    )


def render(rep: Dict) -> str:
    L = rep["latency_us"]
    out = [f"calls={rep['n_calls']:,} workers={rep['workers']} wall={rep['wall_s']:.2f}s "
           f"throughput={rep['calls_per_s']:,.0f} calls/s",
           f"per-call audit latency (µs): p50={L['p50']:.1f} p95={L['p95']:.1f} p99={L['p99']:.1f} max={L['max']:.1f}",
           f"calls with CRITICAL findings: {rep['critical_calls']:,}", "",
           f"{'rule':<26}{'TP':>7}{'FP':>6}{'FN':>6}{'prec':>8}{'recall':>8}  recall 95% CI"]
    for r, d in rep["rules"].items():
        lo, hi = d["recall_ci95"]
        out.append(f"{r:<26}{d['tp']:>7}{d['fp']:>6}{d['fn']:>6}{d['precision']:>8.4f}{d['recall']:>8.4f}  [{lo:.4f}, {hi:.4f}]")
    return "\n".join(out)


def audit_file(path: str) -> List[dict]:
    from .models import Call, Turn
    res = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            o = json.loads(line)
            call = Call(o["call_id"], int(o["start_minute"]), tuple(Turn(t["speaker"], t["text"]) for t in o["turns"]))
            res.extend(vars(v) if hasattr(v, "__dict__") else {s: getattr(v, s) for s in v.__slots__}
                       for v in audit_call(call))
    return res

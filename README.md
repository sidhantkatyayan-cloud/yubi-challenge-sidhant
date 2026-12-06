# Voice-Agent Safety & Invariant Verification (Yubi Challenge – Problem 4)

A streaming audit engine that checks every transcript of an autonomous voice agent against
9 policy/safety invariants (RBI-style collections conduct, AI disclosure, PII, self-harm escalation…),
built to sustain 100,000+ calls/day on a single CPU core (≈3.2k calls/s ⇒ 100k calls in ~31 s;
≈19.8k calls/s with 16 workers).

## Run (stdlib-only, pinned, under 1 minute)

Linux / macOS / Docker:
```bash
make run                 # tests + 100k-call labelled benchmark
# or:  docker build -t yubi-vva . && docker run --rm yubi-vva
```

Windows (PowerShell), from this folder:
```powershell
pip install -r requirements.txt
$env:PYTHONPATH="src"
python -m pytest -q
python -m vva bench --calls 100000 --seed 7 --out out
```

Quick demo (audits `demo_calls.jsonl`, then runs the 100k benchmark):
```bash
python run_demo.py
```

Audit your own transcripts (JSONL: `{"call_id","start_minute","turns":[{"speaker":"agent|customer","text":""}]}`):
```bash
PYTHONPATH=src python -m vva audit --input calls.jsonl
```

## Execution flow
```
transcript turns ──► CallAuditor.feed() ──► normalize() + fold()   (NFKC, casefold, de-leet, de-space)
                           │                         │
                           ▼                         ▼
                9 Rule state machines (O(1) state/call) ──► Violation(rule, severity, turn_idx, evidence)
                           │
        finish() at hang-up ──► CRITICAL ⇒ page on-call / quarantine agent version; HIGH ⇒ daily review queue
```

| Layer | File |
|---|---|
| Data models | `src/vva/models.py` |
| Normalisation + scoped negation | `src/vva/textnorm.py` |
| Invariants (rules) | `src/vva/rules.py` |
| Streaming engine | `src/vva/engine.py` |
| Labelled call generator (hard negatives + evasion) | `src/vva/generator.py` |
| Sharded evaluator, Wilson CIs | `src/vva/runner.py`, `stats.py` |
| Tests (unit / edge / invariants) | `tests/` |
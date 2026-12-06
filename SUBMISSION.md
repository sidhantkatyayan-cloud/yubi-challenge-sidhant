# Problem 4 – AI Voice Agent Safety \& Invariant Verification

**Candidate Name:** Sidhant Katyayan
**Institution \& Roll Identifier:** VIT AP University | 23BCE7585
**GitHub Repository Link:** https://github.com/sidhantkatyayan-cloud/yubi-challenge-sidhant
**Target Commit Hash:** \[SHA]

## 1\. Problem Definition

Voice agents place \~100k calls/day. Humans can't listen to them all, and one breach (threat, leaked OTP, ignored self-harm disclosure) is costly. We need an always-on auditor that turns written policy into machine-checkable invariants, flags violations per call in real time, and proves its own accuracy.

## 2\. Solution Approach

1. Transcripts stream in turn-by-turn (or as JSONL batch).
2. Each call gets a `CallAuditor`; 9 rules run on every turn.
3. Findings carry severity, turn index and evidence. CRITICAL → immediate alert; HIGH → review queue.
4. `make run` generates 100k labelled calls (with injected violations), audits them, reports precision/recall with confidence intervals.

**Trade-off:** deterministic lexical/stateful rules over an LLM judge. Rules are auditable, \~260 µs/call, reproducible and explainable to compliance; an LLM judge is slow, costly and non-deterministic. Semantic paraphrase is the price (see §7).

## 3\. User Interface

CLI report + `report.json` and JSONL findings (machine-readable for dashboards). No GUI.

## 4\. System Architecture \& Technical Approach

**Formulation:** each policy is a temporal property over the turn sequence, e.g. *AI disclosure*: ∃ agent turn ≤ 2 matching disclosure; *opt-out*: after customer opt-out at turn k, #agent turns > k+1 is forbidden; *distress*: □(distress → ◇≤2 escalation). Each compiles to a finite-state monitor with O(1) memory.

**Choices:** stdlib only (zero supply-chain risk, pinned trivially); precompiled regexes (linear scan); two text views: `normalize` (NFKC, casefold, zero-width strip) and `fold` (de-leetspeak, de-spaced letters) so evasion like `gu4rantee` / `g u a r a n t e e` is caught while digits for PII stay intact; **clause-scoped negation** (negator within last 4 words of the same clause) so "never share your OTP" passes but "if you don't pay we will inform your employer" fails; Luhn check on card-like numbers to cut false positives; sharded multiprocessing where call *i* is a pure function of (seed, i).

## 5\. Invariants, Concurrency \& Edge Conditions

Guaranteed (all tested): determinism; streaming ≡ batch; result independent of worker count/sharding; zero findings on compliant traffic incl. hard negatives (4,000 calls); every injected violation found and none invented (4,000 calls); `finish()` idempotent, `feed()` after finish rejected; CRITICAL severities never downgraded; p99 < 5 ms.
**Edge cases:** call-hour boundaries (07:59/08:00/18:59/19:00); disclosure in 2nd turn; single-turn calls; "I am not an AI" (impersonation, not disclosure); non-Luhn 16 digits; negation across clauses; fullwidth Unicode, zero-width chars; 200 KB utterances; empty calls; ReDoS-style input; distress followed by hang-up; double-fire suppression.

## 6\. Empirical Benchmarks

Env: Python 3.12.3, 1 vCPU, seed 7, 100,000 synthetic calls, 15% violation rate (20% of those multi-violation), 35% of clean calls contain hard-negative phrases, 25% of text-level violations obfuscated.

* Throughput 3,245 calls/s (30.8 s for 100k; 100k/day needs ≈1.2 calls/s).
* Latency/call: p50 262 µs, p95 415 µs, p99 533 µs.
* All 9 rules: precision 1.000, recall 1.000 (95% Wilson lower bound ≈ 0.998; \~2,000 positives/rule).

**Honest caveat:** the generator shares my phrasing vocabulary, so these numbers are in-distribution and optimistic. A hand-written paraphrase ("your late fees will simply disappear") is missed — recorded as a strict `xfail` test. Real-world recall must be measured on human-labelled calls.

## 7\. Trade-Offs \& Scalability

Trade-offs: precision/auditability over semantic recall; regex over ML (speed); per-call state in-process (no cross-call rules such as repeat-call harassment).
**At 10× (1M calls/day):** still \~12 calls/s, so CPU isn't the limit; bottlenecks become transcript ingestion/ASR lag and alert fan-out. Remediation: Kafka partitioned by call\_id → stateless auditor workers; a two-tier design where an LLM judge only reviews the \~1–5% of calls with near-miss signals or rule disagreement, closing the paraphrase gap; cross-call rules (contact frequency per customer) via a keyed state store (Redis); audio-level checks (ASR confidence, silence/talk-over) added upstream.

## 8\. AI Assistance Audit Log

Tools: Claude (Anthropic) for scaffolding code and tests; \[ADD ANY OTHERS YOU USE].
**Flaw 1 – negation leak.** AI-written `negated()` used a 25–30 *character* look-back. First run: THREAT recall 48.6%, CREDENTIAL 95.6%. Diagnosis (printing missed calls): "if you **don't** pay… we will inform your employer" and "not a human. Please read out the OTP" were treated as negated. Fix: clause-bounded 4-word window + regression tests.
**Flaw 2 – tokenizer swallow.** De-spacing regex absorbed the pronoun in "I g u a r a n t e e" → "iguarantee". Fix: emit joined word plus end-trimmed variants; test added.
**Flaw 3 – window too short.** The first fix (3 words) missed "not arrest you **or** call your family"; widened to 4.


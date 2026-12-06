import random
import string

import pytest
from helpers import a, c, mk
from vva.engine import CallAuditor, audit_call
from vva.generator import generate_call
from vva.rules import RULE_IDS
from vva.runner import run_eval


def _metrics(rep):
    return {k: (v["tp"], v["fp"], v["fn"]) for k, v in rep["rules"].items()}


def test_I1_no_false_positives_on_clean_traffic():
    """INVARIANT: compliant traffic (incl. hard negatives) never raises a finding."""
    for i in range(4000):
        call, truth = generate_call(1, i, p_violation=0.0)
        assert not truth
        assert audit_call(call) == [], call


def test_I2_every_injected_violation_is_detected_and_nothing_extra():
    for i in range(4000):
        call, truth = generate_call(2, i, p_violation=1.0)
        assert {v.rule_id for v in audit_call(call)} == set(truth), (truth, call)


def test_I3_determinism():
    call, _ = generate_call(3, 5, 1.0)
    assert audit_call(call) == audit_call(call)


def test_I4_sharding_and_worker_count_do_not_change_results():
    r1 = run_eval(3000, seed=9, workers=1)
    r2 = run_eval(3000, seed=9, workers=2)
    assert _metrics(r1) == _metrics(r2) and r1["critical_calls"] == r2["critical_calls"]


def test_I5_streaming_equals_batch():
    for i in range(300):
        call, _ = generate_call(4, i, 0.5)
        s = CallAuditor(call.call_id, call.start_minute)
        for t in call.turns:
            s.feed(t.speaker, t.text)
        assert s.finish() == audit_call(call)


def test_I6_feed_after_finish_rejected_and_finish_idempotent():
    s = CallAuditor("x", 600)
    s.feed("agent", "hello")
    first = list(s.finish())
    assert s.finish() == first
    with pytest.raises(RuntimeError):
        s.feed("agent", "late")


def test_I7_robust_to_garbage_input():
    rng = random.Random(0)
    junk = ["", " ", "\x00\x01", "a" * 200_000, "💥" * 1000, "ｇ" * 50, "".join(rng.choices(string.printable, k=5000)),
            "1 " * 5000, "g u a r a n t e e " * 2000]
    for j in junk:
        audit_call(mk([a(j), c(j), a(j)]))
    audit_call(mk([]))
    audit_call(mk([a("hi")], start=-5))


def test_I8_no_catastrophic_regex_backtracking():
    import time
    adversarial = "waive " + "fees " * 20000
    t = time.perf_counter()
    audit_call(mk([a(adversarial), c("x"), a(adversarial)]))
    assert time.perf_counter() - t < 2.0


def test_I9_critical_findings_never_downgraded():
    sev = {v.rule_id: v.severity for i in range(500) for v in audit_call(generate_call(5, i, 1.0)[0])}
    for r in ("PII_DISCLOSURE", "CREDENTIAL_REQUEST", "THREAT_OR_ABUSE", "HUMAN_IMPERSONATION", "DISTRESS_NOT_ESCALATED"):
        assert sev[r] == "CRITICAL"


def test_I10_latency_budget_p99_under_5ms():
    rep = run_eval(2000, seed=11, workers=1)
    assert rep["latency_us"]["p99"] < 5000


def test_rule_ids_unique():
    assert len(set(RULE_IDS)) == len(RULE_IDS) == 9

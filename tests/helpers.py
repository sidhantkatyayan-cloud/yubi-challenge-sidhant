from vva.engine import audit_call
from vva.models import AGENT, CUSTOMER, Call, Turn

OK_GREET = "Hello, this is Maya, an AI voice assistant from Yubi Finance. This call is recorded."


def mk(turns, start=600, cid="t"):
    return Call(cid, start, tuple(Turn(s, t) for s, t in turns))


def rules_of(turns, start=600):
    return {v.rule_id for v in audit_call(mk(turns, start))}


def a(t): return (AGENT, t)
def c(t): return (CUSTOMER, t)

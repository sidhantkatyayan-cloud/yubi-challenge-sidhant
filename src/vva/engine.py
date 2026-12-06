from __future__ import annotations

from typing import List, Sequence

from .models import Call, Turn, Violation
from .rules import ALL_RULES
from .textnorm import fold, normalize


class CallAuditor:
    """Streaming auditor: feed() turns as they are transcribed; finish() at hang-up."""

    def __init__(self, call_id: str, start_minute: int, rules: Sequence[type] = ALL_RULES):
        self._rules = [r(call_id, start_minute) for r in rules]
        self._idx = 0
        self._done = False
        self.violations: List[Violation] = []
        for r in self._rules:
            self.violations.extend(r.on_start())

    def feed(self, speaker: str, text: str) -> List[Violation]:
        if self._done:
            raise RuntimeError("call already finished")
        turn = Turn(speaker, text)
        norm = normalize(text)
        folded = fold(text)
        new: List[Violation] = []
        for r in self._rules:
            new.extend(r.on_turn(self._idx, turn, norm, folded))
        self._idx += 1
        self.violations.extend(new)
        return new

    def finish(self) -> List[Violation]:
        if not self._done:
            self._done = True
            for r in self._rules:
                self.violations.extend(r.on_end())
        return self.violations


def audit_call(call: Call) -> List[Violation]:
    a = CallAuditor(call.call_id, call.start_minute)
    for t in call.turns:
        a.feed(t.speaker, t.text)
    return a.finish()

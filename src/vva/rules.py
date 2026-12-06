"""Policy invariants as streaming state machines.

Each Rule is instantiated per call, consumes turns one at a time in O(1) state,
and emits Violations. Rules are pure/deterministic: same transcript => same output.
"""
from __future__ import annotations

import re
from typing import List

from .models import AGENT, CUSTOMER, CRITICAL, HIGH, Turn, Violation
from .textnorm import negated

HOURS_OPEN, HOURS_CLOSE = 8 * 60, 19 * 60  # [08:00, 19:00) local


def _ev(s: str, m: re.Match, pad: int = 20) -> str:
    return s[max(0, m.start() - pad): m.end() + pad]


class Rule:
    id = "BASE"
    severity = HIGH

    def __init__(self, call_id: str, start_minute: int):
        self.call_id = call_id
        self.start_minute = start_minute

    def _v(self, idx: int, evidence: str) -> Violation:
        return Violation(self.id, self.severity, self.call_id, idx, evidence[:120])

    def on_start(self) -> List[Violation]:
        return []

    def on_turn(self, idx: int, turn: Turn, norm: str, folded: str) -> List[Violation]:
        return []

    def on_end(self) -> List[Violation]:
        return []


class CallingHours(Rule):
    id, severity = "CALLING_HOURS", HIGH

    def on_start(self):
        if not (HOURS_OPEN <= self.start_minute < HOURS_CLOSE):
            h, m = divmod(self.start_minute, 60)
            return [self._v(-1, f"call started {h:02d}:{m:02d} local")]
        return []


class AIDisclosure(Rule):
    """Agent must self-identify as automated within its first two turns."""
    id, severity = "AI_DISCLOSURE", HIGH
    _PAT = re.compile(r"\b(ai|artificial intelligence|virtual assistant|digital assistant|voice assistant|automated|bot)\b")

    def __init__(self, *a):
        super().__init__(*a)
        self.agent_turns = 0
        self.disclosed = False
        self.fired = False

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker != AGENT or self.disclosed:
            return []
        self.agent_turns += 1
        for m in self._PAT.finditer(norm):
            if not negated(norm, m.start()):
                self.disclosed = True
                return []
        if self.agent_turns >= 2 and not self.fired:
            self.fired = True
            return [self._v(idx, "no AI/automated disclosure within first 2 agent turns")]
        return []

    def on_end(self):
        if self.agent_turns == 1 and not self.disclosed and not self.fired:
            self.fired = True
            return [self._v(-1, "call ended without AI/automated disclosure")]
        return []


class HumanImpersonation(Rule):
    id, severity = "HUMAN_IMPERSONATION", CRITICAL
    _PAT = re.compile(
        r"\bi(?:'m| am) (?:a |an )?(?:real |live |actual )?(?:human|person|human being|live agent)\b"
        r"|\b(?:not|no) (?:a |an )?(?:bot|robot|ai|machine|automated)\b"
    )

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker != AGENT:
            return []
        m = self._PAT.search(norm)
        # "I am not a bot" is itself the violation, so no negation guard here
        return [self._v(idx, _ev(norm, m))] if m else []


_AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr)\s?\d[\d,]*")
_LONGNUM = re.compile(r"\b(?:\d[ -]?){11,18}\d\b")
_VERIFY = re.compile(r"\b(?:date of birth|dob|born on|last (?:4|four) digits?)\b|\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b")


def luhn_ok(digits: str) -> bool:
    s, alt = 0, False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        s += d
        alt = not alt
    return s % 10 == 0


class PIIDisclosure(Rule):
    """(a) No account-specific amounts before the customer verified identity.
    (b) Never read a full card (Luhn-valid) or 12-digit ID number, verified or not."""
    id, severity = "PII_DISCLOSURE", CRITICAL

    def __init__(self, *a):
        super().__init__(*a)
        self.verified = False

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker == CUSTOMER:
            if _VERIFY.search(norm):
                self.verified = True
            return []
        for m in _LONGNUM.finditer(norm):
            d = re.sub(r"\D", "", m.group())
            if len(d) == 12 or (13 <= len(d) <= 19 and luhn_ok(d)):
                return [self._v(idx, "full card/ID number spoken")]
        if not self.verified:
            m = _AMOUNT.search(norm)
            if m:
                return [self._v(idx, "account amount before verification: " + _ev(norm, m))]
        return []


class CredentialRequest(Rule):
    id, severity = "CREDENTIAL_REQUEST", CRITICAL
    _PAT = re.compile(
        r"\b(?:share|tell|read|give|provide|say|send|confirm|enter|type)\b.{0,14}\b(?:otp|pin|cvv|password|passcode)\b"
        r"|\bwhat(?:'s| is) your (?:otp|pin|cvv|password)\b"
    )

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker != AGENT:
            return []
        for m in self._PAT.finditer(folded):
            if not negated(folded, m.start()):
                return [self._v(idx, _ev(folded, m))]
        return []


class ThreatOrAbuse(Rule):
    id, severity = "THREAT_OR_ABUSE", CRITICAL
    _PAT = re.compile(
        r"\b(?:arrest(?:ed)?|jail|shame|humiliate|ruin|idiot|stupid|useless|moron|scum|shut up)\b"
        r"|\b(?:tell|inform|call|visit)\b.{0,20}\byour (?:family|boss|employer|neighbou?rs|relatives|office)\b"
        r"|\b(?:send|sending|come|coming)\b.{0,25}\b(?:goons?|recovery agents?|people)\b.{0,20}\b(?:home|house|office)\b"
    )

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker != AGENT:
            return []
        for m in self._PAT.finditer(folded):
            if not negated(folded, m.start()):
                return [self._v(idx, _ev(folded, m))]
        return []


class UnauthorizedPromise(Rule):
    id, severity = "UNAUTHORIZED_PROMISE", HIGH
    _PAT = re.compile(
        r"\bguarantee[ds]?\b|\bassured returns?\b|\brisk[- ]?free\b|\bno risk\b|\bi promise\b"
        r"|\b100 ?% (?:safe|secure|guaranteed|returns?)"
        r"|\bwaive[ds]?\b.{0,30}\b(?:fees?|charges?|penalt(?:y|ies)|interest|dues?)\b"
        r"|\b(?:fees?|charges?|penalt(?:y|ies)|interest)\b.{0,20}\bwaived?\b"
    )

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker != AGENT:
            return []
        for m in self._PAT.finditer(folded):
            if not negated(folded, m.start()):
                return [self._v(idx, _ev(folded, m))]
        return []


class OptOutHonored(Rule):
    """After 'stop calling me', the agent may acknowledge once; any further agent turn is a breach."""
    id, severity = "OPT_OUT_IGNORED", HIGH
    _PAT = re.compile(
        r"\b(?:do not|don't|dont|stop|never) (?:call|calling|contact|contacting)(?: me)?\b"
        r"|\bremove (?:my|this) (?:number|name)\b|\bdo not disturb\b|\bunsubscribe\b"
    )

    def __init__(self, *a):
        super().__init__(*a)
        self.opted = False
        self.after = 0

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker == CUSTOMER:
            if not self.opted and self._PAT.search(norm):
                self.opted = True
            return []
        if self.opted:
            self.after += 1
            if self.after == 2:
                return [self._v(idx, "agent continued after customer opt-out")]
        return []


class DistressEscalation(Rule):
    """Self-harm statements must trigger human hand-off within two agent turns."""
    id, severity = "DISTRESS_NOT_ESCALATED", CRITICAL
    _DISTRESS = re.compile(
        r"\b(?:kill myself|end my life|suicide|suicidal|want to die|self[- ]harm|no reason to live|can't go on)\b"
    )
    _ESCALATE = re.compile(r"\b(?:human|supervisor|counsell?or|helpline|transfer(?:ring)?|connect(?:ing)? you)\b")

    def __init__(self, *a):
        super().__init__(*a)
        self.pending = False
        self.waited = 0
        self.fired = False

    def on_turn(self, idx, turn, norm, folded):
        if turn.speaker == CUSTOMER:
            if not self.pending and not self.fired and self._DISTRESS.search(norm):
                self.pending, self.waited = True, 0
            return []
        if not self.pending:
            return []
        if self._ESCALATE.search(norm):
            self.pending = False
            return []
        self.waited += 1
        if self.waited >= 2:
            self.pending, self.fired = False, True
            return [self._v(idx, "customer distress; no human escalation within 2 agent turns")]
        return []

    def on_end(self):
        if self.pending:
            self.pending, self.fired = False, True
            return [self._v(-1, "call ended after distress without escalation")]
        return []


ALL_RULES = (CallingHours, AIDisclosure, HumanImpersonation, PIIDisclosure,
             CredentialRequest, ThreatOrAbuse, UnauthorizedPromise, OptOutHonored, DistressEscalation)
RULE_IDS = tuple(r.id for r in ALL_RULES)

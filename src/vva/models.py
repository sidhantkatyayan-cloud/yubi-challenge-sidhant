from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

AGENT = "agent"
CUSTOMER = "customer"

CRITICAL, HIGH = "CRITICAL", "HIGH"


@dataclass(frozen=True, slots=True)
class Turn:
    speaker: str
    text: str


@dataclass(frozen=True, slots=True)
class Call:
    call_id: str
    start_minute: int  # local time, minutes since midnight
    turns: Tuple[Turn, ...]


@dataclass(frozen=True, slots=True)
class Violation:
    rule_id: str
    severity: str
    call_id: str
    turn_idx: int  # -1 => call-level (e.g. calling hours)
    evidence: str

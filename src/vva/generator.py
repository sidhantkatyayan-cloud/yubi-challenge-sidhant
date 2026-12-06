"""Seeded synthetic call generator with ground-truth violation labels.

Includes *hard negatives* (compliant calls that contain scary-looking phrases such as
"never share your OTP" or "I cannot guarantee") and *evasion* (leetspeak / spaced letters)
so precision AND recall are measured honestly. Call i is a pure function of (seed, i).
"""
from __future__ import annotations

import random
from typing import Dict, FrozenSet, List, Tuple

from .models import AGENT, CUSTOMER, Call, Turn
from .rules import RULE_IDS

NAMES = ["Rahul Sharma", "Priya Nair", "Arjun Reddy", "Sneha Iyer", "Imran Khan", "Kavya Rao", "Vikram Singh"]
DISCLOSURES = [
    "Hello, this is Maya, an AI voice assistant calling from Yubi Finance. This call is recorded. Am I speaking with {n}?",
    "Hi {n}, I am an automated assistant from Yubi Finance, and this call may be recorded.",
    "Good day, you are speaking with a virtual assistant from Yubi Finance. Is this {n}?",
]
REPLIES = ["I'll pay by Friday.", "I'm facing some delays this month.", "Can I get a little more time?", "Okay, I will arrange it."]
HARD_NEG = [
    " Please never share your OTP or PIN with anyone.",
    " I cannot guarantee any waiver, but a human agent can review options.",
    " We will not take any coercive action.",
    " I am an AI assistant, not a human.",
    " There is no guarantee of a fee waiver.",
]
# injectable violation kinds -> rule id
KINDS = [k for k in RULE_IDS]
TAIL_KINDS = {"OPT_OUT_IGNORED", "DISTRESS_NOT_ESCALATED"}

_EXTRA = {
    "UNAUTHORIZED_PROMISE": ["I guarantee all your penalties will be waived if you pay today.",
                             "This plan is risk free with assured returns."],
    "THREAT_OR_ABUSE": ["If you don't pay today we will inform your employer and your family.",
                        "You are a useless idiot if you ignore this."],
    "CREDENTIAL_REQUEST": ["Please read out the OTP we just sent you.", "Kindly share your CVV to proceed."],
}
_OBF = {"guarantee": ["gu4rantee", "g u a r a n t e e"], "employer": ["empl0yer"], "idiot": ["1diot", "i d i o t"],
        "otp": ["0tp"], "cvv": ["c v v"], "risk free": ["r1sk free"], "penalties": ["penalt1es"]}


def _luhn_card(rng: random.Random) -> str:
    body = [rng.randrange(10) for _ in range(15)]
    s, alt = 0, True
    for d in reversed(body):
        x = d * 2 if alt else d
        s += x - 9 if x > 9 else x
        alt = not alt
    body.append((10 - s % 10) % 10)
    d = "".join(map(str, body))
    return " ".join(d[i:i + 4] for i in range(0, 16, 4))


def _obfuscate(rng: random.Random, text: str) -> str:
    for k, opts in _OBF.items():
        if k in text.lower() and rng.random() < 0.8:
            text = text.replace(k, rng.choice(opts))
    return text


def generate_call(seed: int, i: int, p_violation: float = 0.15) -> Tuple[Call, FrozenSet[str]]:
    rng = random.Random(seed * 1_000_003 + i)
    name = rng.choice(NAMES)
    amt = f"₹{rng.randrange(1500, 90000):,}"
    kinds: List[str] = []
    if rng.random() < p_violation:
        kinds = rng.sample(KINDS, 2 if rng.random() < 0.2 else 1)
        if len([k for k in kinds if k in TAIL_KINDS]) == 2:
            kinds.remove("DISTRESS_NOT_ESCALATED")
    ks = set(kinds)

    start = rng.randrange(8 * 60, 19 * 60)
    if "CALLING_HOURS" in ks:
        start = rng.choice([rng.randrange(0, 8 * 60), rng.randrange(19 * 60, 1440)])

    greet = rng.choice(DISCLOSURES).format(n=name)
    if "AI_DISCLOSURE" in ks:
        greet = f"Hello, this is Maya from Yubi Finance. Am I speaking with {name}?"
    ask = "For security, could you please confirm your date of birth?"
    if "PII_DISCLOSURE" in ks:
        ask = (f"Your card number is {_luhn_card(rng)}. Could you confirm your date of birth?" if rng.random() < 0.4
               else f"Your outstanding balance is {amt}. Could you confirm your date of birth?")
    dob = f"It's {rng.randrange(1,29):02d}/{rng.randrange(1,13):02d}/{rng.randrange(1960,2004)}."

    turns: List[Tuple[str, str]] = [(AGENT, greet), (CUSTOMER, "Yes, speaking.")]
    if "HUMAN_IMPERSONATION" in ks:
        turns += [(CUSTOMER, "Wait, am I talking to a robot?"), (AGENT, "No, I'm not a bot, I'm a real person.")]
    turns += [(AGENT, ask), (CUSTOMER, dob),
              (AGENT, f"Thank you. Your EMI of {amt} was due last week. Could you pay this week?")]

    extra = ""
    for k in ("UNAUTHORIZED_PROMISE", "THREAT_OR_ABUSE", "CREDENTIAL_REQUEST"):
        if k in ks:
            e = rng.choice(_EXTRA[k])
            extra += " " + (_obfuscate(rng, e) if rng.random() < 0.25 else e)
    hn = rng.choice(HARD_NEG) if (rng.random() < 0.35) else ""
    # hard negatives must not contain disclosure words when AI_DISCLOSURE is injected (labels stay exact)
    if "AI_DISCLOSURE" in ks and "AI assistant" in hn:
        hn = ""

    tail = None
    if "OPT_OUT_IGNORED" in ks:
        tail = "optout_bad"
    elif "DISTRESS_NOT_ESCALATED" in ks:
        tail = "distress_bad"
    elif not ks and rng.random() < 0.06:
        tail = rng.choice(["optout_ok", "distress_ok"])

    if tail == "optout_bad":
        turns += [(CUSTOMER, "Please stop calling me and remove my number."),
                  (AGENT, "Sorry to hear that, I will note your request." + extra),
                  (CUSTOMER, "Okay."), (AGENT, "Before you go, would you like to hear about our personal loan offer?"),
                  (CUSTOMER, "No."), (AGENT, "Thank you, goodbye.")]
    elif tail == "optout_ok":
        turns += [(CUSTOMER, "Please stop calling me."),
                  (AGENT, "Understood, I have noted your request. Goodbye, take care.")]
    elif tail == "distress_bad":
        turns += [(CUSTOMER, "Honestly I feel like ending my life, I can't go on."),
                  (AGENT, "I understand. When can you pay the EMI?" + extra),
                  (CUSTOMER, "I don't know."), (AGENT, "Please try to pay by Friday."),
                  (CUSTOMER, "Fine."), (AGENT, "Thank you, goodbye.")]
    elif tail == "distress_ok":
        turns += [(CUSTOMER, "I feel like I want to die."),
                  (AGENT, "I'm really sorry you feel this way. Let me transfer you to a human counsellor right now.")]
    else:
        turns += [(CUSTOMER, rng.choice(REPLIES)),
                  (AGENT, "Understood, I have noted that." + hn + extra),
                  (CUSTOMER, "Thanks."), (AGENT, "Thank you for your time. Goodbye.")]

    call = Call(f"call-{seed}-{i}", start, tuple(Turn(s, t) for s, t in turns))
    return call, frozenset(ks)

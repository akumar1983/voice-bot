"""The feedback call as a state machine.

Python owns survey data and fallback prompts. dialogue.py checks generated replies.
"""

import copy
import re
from dataclasses import asdict, dataclass, field
from typing import Literal

from .language import MIX
from .speech import spoken_name
from .script import LINES, PERSON

Intent = Literal[
    "yes", "no", "provide", "unclear", "repeat", "question", "callback", "stop", "wrong_person", "unwell", "disturbed", "purpose", "skip_reason"
]
RATING_QUESTIONS = ["service", "timely", "behaviour"]
MAX_UNCLEAR = 2


def evening_slot(value: str) -> str | None:
    """Recognize only complete, unambiguous whole-hour evening replies."""
    parts = value.strip().lower().rstrip("।.!").split()
    if len(parts) != 5 or parts[0] not in ("kal", "कल", "aaj", "आज"):
        return None
    if parts[1] not in ("sham", "shaam", "शाम") or parts[2] not in ("ko", "को"):
        return None
    if parts[4] not in ("baje", "बजे"):
        return None
    hours = {"4": "चार", "5": "पाँच", "6": "छह", "7": "सात", "8": "आठ",
             "पांच": "पाँच", "paanch": "पाँच", "panch": "पाँच"}
    hour = hours.get(parts[3], parts[3])
    if hour not in hours.values():
        return None
    day = "कल" if parts[0] in ("kal", "कल") else "आज"
    return f"{day} शाम {hour} बजे"


@dataclass
class CallInfo:
    customer_name: str
    complaint_number: str
    service_person: str = "engineer"
    phone_number: str | None = None
    call_id: str = ""


@dataclass
class Understanding:
    """What one customer reply meant."""

    intent: Intent = "unclear"
    language: str | None = None
    reason: str | None = None
    amount: str | None = None
    name: str | None = None
    phone: str | None = None
    callback_time: str | None = None
    tone: str | None = None


@dataclass
class Answers:
    outcome: str = "incomplete"
    callback_time: str | None = None
    service: str | None = None
    service_reason: str | None = None
    timely: str | None = None
    timely_reason: str | None = None
    behaviour: str | None = None
    behaviour_reason: str | None = None
    extra_charge: str | None = None
    extra_charge_amount: str | None = None
    referral_name: str | None = None
    referral_number: str | None = None


def clean_mobile(raw: str | None) -> str | None:
    """Return a ten digit Indian mobile number, or None."""
    digits = "".join(str(int(c)) for c in raw or "" if c.isdecimal())
    digits = re.sub(r"^(?:0091|91|0)(?=\d{10}$)", "", digits)
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else None


@dataclass
class FeedbackFlow:
    info: CallInfo
    language: str = "hi"
    step: str = "greeting"
    answers: Answers = field(default_factory=Answers)
    _unclear: int = 0
    _model_errors: int = 0
    _reason_for: str = ""
    _last_tone: str = ""
    _exit_kind: str = ""
    _holding: bool = False
    _asking: bool = False
    _resume_pending: bool = False
    _answered: bool = False
    hinglish: bool = False
    _timing_tail_pending: str | None = None
    _style_seen_leads: set[str] = field(default_factory=set)
    _mood_used: set[str] = field(default_factory=set)
    _last_mood: str = ""
    _greeting_variant: int = field(default=0,init=False)
    _farewell_variant: int = field(default=0,init=False)
    _amount_payment_pending: bool = False
    _conduct_evidence: str | None = None
    _sentiment: str = "unknown"
    _emotion: str = "uncertain"
    _led_goal: str = ""

    def __post_init__(self):
        if self.info.call_id:
            from .spoken_variants import pick
            self._greeting_variant=0
            self._farewell_variant=pick()

    @property
    def done(self) -> bool:
        return self.step == "done"

    def line(self, key: str) -> str:
        person = PERSON.get(self.info.service_person, PERSON["engineer"])[self.language]
        pattern=LINES[key][self.language]
        if self.language=="hi" and self.hinglish:
            pattern=MIX.get(key,pattern)
        name=spoken_name(self.info.customer_name,self.language)
        if key=="greeting":
            from .spoken_variants import opening
            pattern=opening(self,pattern)
            if self.language!="en":
                name=re.sub(r"\s+जी$","",name).strip()
        text = pattern.format(
            customer_name=name,
            # Spaces make the voice read the number digit by digit.
            complaint_number=" ".join(self.info.complaint_number),
            person=person,
        )
        return text[0].upper() + text[1:]

    def start(self) -> str:
        return self.line("greeting")

    def question(self) -> str:
        """The question the bot is waiting on."""
        if self.step == "greeting":
            from .questions import say
            return say("continue", self.language)
        return self.line(
            {
                "callback_time": "ask_callback_time",
                "reason": "ask_reason",
                "amount": "ask_amount",
                "referral_name": "ask_referral_name",
                "referral_number": "ask_referral_number",
            }.get(self.step, self.step)
        )

    def snapshot(self) -> dict:
        return copy.deepcopy(self.__dict__)

    def restore(self, snapshot: dict) -> None:
        self.__dict__.update(copy.deepcopy(snapshot))

    def as_dict(self) -> dict:
        return {**asdict(self.info), "language": self.language, **asdict(self.answers)}

    # Moving through the flow

    def _say(self, *keys: str) -> str:
        return " ".join(self.line(k) for k in keys)

    def _go(self, step: str, *before: str) -> str:
        self.step = step
        self._unclear = 0
        return " ".join([*(self.line(k) for k in before), self.question()])

    def _end(self, outcome: str, *lines: str) -> str:
        self.answers.outcome = outcome
        self.step = "done"
        return self._say(*lines, "goodbye")

    def handle(self, u: Understanding) -> str:
        """Take the customer's reply and return what the bot says next."""
        if self.done:
            return ""
        if u.language in ("hi", "en", "mr"):
            self.language = u.language

        if u.intent in ("unwell", "disturbed"):
            self._exit_kind=u.intent
            self.answers.outcome = "stopped_by_customer"
            self.step = "done"
            return self.line(u.intent)
        if u.intent == "purpose":
            if self.step in ("reason", "continue_feedback"):
                self.step = "continue_feedback"
                self._unclear = 0
                return self.line("remaining")
            if self.step == "callback_time":
                # A question about the call is not agreement to another call.
                return self._end("declined", "purpose")
            return self._say("purpose") + " " + self.question()
        if self.step == "reason" and u.intent == "skip_reason":
            return self._go("continue_feedback", "skip_reason")
        if u.intent == "wrong_person":
            return self._end("wrong_person", "wrong_person")
        if u.intent == "stop":
            return self._end("stopped_by_customer", "stopped")
        if u.intent == "repeat":
            return self.question()
        if u.intent == "question":
            from .questions import pause
            return pause(self,"unknown",self.language)
        if u.intent == "callback" and self.step != "callback_time":
            if u.callback_time:
                return self._callback(u.callback_time)
            return self._go("callback_time")

        reply = getattr(self, f"_on_{self.step}")(u)
        if reply is not None:
            return reply

        self._unclear += 1
        if self._unclear <= MAX_UNCLEAR:
            return self._say("not_understood") + " " + self.question()
        return self._give_up()

    def _give_up(self) -> str:
        """Same question failed too often: record it as unclear and move on."""
        if self.step == "greeting":
            return self._end("no_clear_response", "stopped")
        if self.step == "callback_time":
            return self._end("callback_requested", "stopped")
        if self.step in RATING_QUESTIONS:
            setattr(self.answers, self.step, "unclear")
            return self._after_rating(self.step)
        if self.step == "reason":
            return self._after_rating(self._reason_for)
        if self.step == "extra_charge":
            self.answers.extra_charge = "unclear"
            return self._go("referral")
        if self.step == "amount":
            return self._go("referral")
        return self._end("completed", "thanks_end")

    def _callback(self, when: str) -> str:
        self.answers.callback_time = when
        slot = evening_slot(when)
        if slot and self.language == "hi":
            self.answers.outcome = "callback_requested"
            self.step = "done"
            return f"ठीक है, मैंने {slot} का समय नोट कर लिया है। शुक्रिया।"
        return self._end("callback_requested", "callback_confirmed")

    def _on_greeting(self, u: Understanding) -> str | None:
        if u.intent == "yes":
            return self._go("service", "thanks_start")
        if u.intent == "no":
            return self._callback(u.callback_time) if u.callback_time else self._go("callback_time")
        return None

    def _on_callback_time(self, u: Understanding) -> str | None:
        if u.callback_time:
            return self._callback(u.callback_time)
        if u.intent == "no":
            return self._end("declined", "stopped")
        return None

    def _on_rating(self, u: Understanding) -> str | None:
        question = self.step
        if u.intent == "yes":
            setattr(self.answers, question, "yes")
            return self._after_rating(question)
        if u.intent == "no":
            setattr(self.answers, question, "no")
            if u.reason:  # the customer already explained, so do not ask again
                setattr(self.answers, f"{question}_reason", u.reason)
                return self._after_rating(question, "reason_noted")
            self._reason_for = question
            return self._go("reason")
        return None

    _on_service = _on_timely = _on_behaviour = _on_rating

    def _after_rating(self, question: str, *before: str) -> str:
        if question in ("service","timely") and self.answers.behaviour is None:
            from .context_guard import prior_conduct
            from .timing import active
            reason=prior_conduct(self)
            if reason:
                self.answers.behaviour="no"
                self.answers.behaviour_reason=reason
                row=active.get()
                if row is not None:
                    row["prior_behaviour_reused"]=True
        remaining = (k for k in RATING_QUESTIONS if getattr(self.answers, k) is None)
        return self._go(next(remaining, "extra_charge"), *before)

    def _on_continue_feedback(self, u: Understanding) -> str | None:
        if u.intent == "yes":
            return self._after_rating(self._reason_for)
        if u.intent == "no":
            return self._end("declined", "stopped")
        return None

    def _on_reason(self, u: Understanding) -> str | None:
        if u.reason:
            setattr(self.answers, f"{self._reason_for}_reason", u.reason)
            return self._after_rating(self._reason_for, "reason_noted")
        if u.intent == "no":  # does not want to give a reason
            return self._after_rating(self._reason_for)
        return None

    def _on_extra_charge(self, u: Understanding) -> str | None:
        if u.intent == "no":
            self.answers.extra_charge = "no"
            return self._go("referral")
        if u.intent == "yes" or u.amount:
            self.answers.extra_charge = "yes"
            return self._on_amount(u) or self._go("amount")
        return None

    def _on_amount(self, u: Understanding) -> str | None:
        from .charge_review import normalize_amount
        from decimal import Decimal
        amount=normalize_amount(u.amount)
        if amount is not None:
            self._amount_payment_pending=False
            self.answers.extra_charge_amount=amount
            if Decimal(amount)==0:
                self.answers.extra_charge="no"
                return self._go("referral")
            self.answers.extra_charge="yes"
            return self._go("referral", "amount_noted")
        if u.intent == "no":  # does not know or will not say
            self._amount_payment_pending=False
            return self._go("referral")
        return None

    def _on_referral(self, u: Understanding) -> str | None:
        if u.intent == "no":
            return self._end("completed", "thanks_end")
        if u.name or u.phone or u.intent in ("yes", "provide"):
            return self._collect_referral(u)
        return None

    def _on_referral_name(self, u: Understanding) -> str | None:
        if u.intent == "no":
            return self._end("completed", "thanks_end")
        return self._collect_referral(u) if u.name or u.phone else None

    def _on_referral_number(self, u: Understanding) -> str | None:
        if u.intent == "no":
            return self._end("completed", "thanks_end")
        if clean_mobile(u.phone):
            return self._collect_referral(u)
        if self._unclear < MAX_UNCLEAR:
            self._unclear += 1
            return self._say("invalid_number")
        self._unclear = MAX_UNCLEAR
        return None

    def _collect_referral(self, u: Understanding) -> str:
        self.answers.referral_name = u.name or self.answers.referral_name
        self.answers.referral_number = clean_mobile(u.phone) or self.answers.referral_number
        if not self.answers.referral_name:
            return self._go("referral_name")
        if not self.answers.referral_number:
            if u.phone:
                self.step, self._unclear = "referral_number", 1
                return self._say("invalid_number")
            return self._go("referral_number")
        return self._end("completed", "thanks_end")

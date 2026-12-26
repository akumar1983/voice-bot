import pytest

from shakti.flow import CallInfo, FeedbackFlow, Understanding as U, clean_mobile
from shakti.nlu import parse, quick_match
from shakti.script import LINES

YES, NO = U("yes"), U("no")


def flow_at(*replies, language="en"):
    flow = FeedbackFlow(CallInfo("Prakash", "6512"), language=language)
    said = [flow.start()] + [flow.handle(r) for r in replies]
    return flow, said


def text(key, language="en"):
    return LINES[key][language]


def test_happy_path_follows_the_chart_in_order():
    flow, said = flow_at(YES, YES, YES, YES, NO, YES, U("provide", name="Rohan Kumar"),
                         U("provide", phone="9876543210"))
    assert "6 5 1 2" in said[0]
    assert said[1].startswith(text("thanks_start")) and "services provided" in said[1]
    assert said[2] == text("timely")
    assert "behaviour of the engineer" in said[3]
    assert "extra charge" in said[4]
    assert said[5] == text("referral")
    assert said[6] == text("ask_referral_name")
    assert said[7] == text("ask_referral_number")
    assert said[8] == f"{text('thanks_end')} {text('goodbye')}"
    assert flow.done and flow.answers.outcome == "completed"
    assert flow.answers.referral_name == "Rohan Kumar"
    assert flow.answers.referral_number == "9876543210"


def test_no_time_asks_for_a_time_then_ends():
    flow, said = flow_at(NO, U("provide", callback_time="tomorrow 5 pm"))
    assert said[1] == text("ask_callback_time")
    assert said[2] == f"{text('callback_confirmed')} {text('goodbye')}"
    assert flow.answers.callback_time == "tomorrow 5 pm"
    assert flow.answers.outcome == "callback_requested"


@pytest.mark.parametrize("position,question,following", [
    (0, "service", "timely"), (1, "timely", "behaviour"), (2, "behaviour", "extra_charge"),
])
def test_every_no_asks_the_reason_then_moves_on(position, question, following):
    flow, said = flow_at(YES, *[YES] * position, NO, U("provide", reason="came late"))
    assert said[-2] == text("ask_reason")
    assert said[-1].startswith(text("reason_noted"))
    assert flow.step == following
    assert getattr(flow.answers, question) == "no"
    assert getattr(flow.answers, f"{question}_reason") == "came late"


def test_reason_given_with_the_no_is_not_asked_again():
    flow, said = flow_at(YES, U("no", reason="rude"))
    assert flow.step == "timely" and flow.answers.service_reason == "rude"
    assert text("ask_reason") not in said[-1]


def test_extra_charge_asks_the_amount():
    flow, said = flow_at(YES, YES, YES, YES, YES, U("provide", amount="500"))
    assert said[-2] == text("ask_amount")
    assert said[-1] == f"{text('amount_noted')} {text('referral')}"
    assert flow.answers.extra_charge_amount == "500"


def test_name_and_number_together_end_the_call():
    flow, _ = flow_at(YES, YES, YES, YES, NO, U("provide", name="Rohan", phone="98765 43210"))
    assert flow.done and flow.answers.referral_number == "9876543210"


def test_no_referral_ends_the_call():
    flow, said = flow_at(YES, YES, YES, YES, NO, NO)
    assert flow.done and text("ask_reason") not in said[-1]


def test_short_number_is_asked_again_then_dropped():
    flow, said = flow_at(YES, YES, YES, YES, NO, U("provide", name="Rohan"),
                         U("provide", phone="98765"), U("provide", phone="98765"),
                         U("provide", phone="98765"))
    assert said[-3] == said[-2] == text("invalid_number")
    assert flow.done and flow.answers.referral_number is None


def test_language_follows_the_customer():
    flow, said = flow_at(U("yes", "mr"), U("yes", "hi"), U("yes", None), language="hi")
    assert said[1].startswith(text("thanks_start", "mr"))
    assert said[2] == text("timely", "hi")
    assert "इंजीनियर" in said[3]


@pytest.mark.parametrize("replies", [
    [], [NO], [YES], [YES, NO], [YES, YES], [YES, YES, YES], [YES] * 4, [YES] * 5,
    [YES, YES, YES, YES, NO], [YES, YES, YES, YES, NO, YES],
    [YES, YES, YES, YES, NO, U("provide", name="R")],
])
def test_unclear_answers_never_loop_forever(replies):
    flow, _ = flow_at(*replies)
    for _ in range(40):
        flow.handle(U())
    assert flow.done


@pytest.mark.parametrize("intent,outcome", [
    ("stop", "stopped_by_customer"), ("wrong_person", "wrong_person"),
])
def test_customer_can_leave_at_any_time(intent, outcome):
    flow, _ = flow_at(YES, YES, U(intent))
    assert flow.done and flow.answers.outcome == outcome


def test_busy_midway_keeps_earlier_answers():
    flow, _ = flow_at(YES, YES, U("callback"), U("provide", callback_time="6 pm"))
    assert flow.answers.service == "yes" and flow.answers.callback_time == "6 pm"


def test_repeat_and_question_stay_on_the_same_step():
    flow, said = flow_at(YES, U("repeat"), U("question"))
    assert flow.step == "service" and said[-1].endswith(said[-2])


def test_every_line_exists_in_all_languages():
    for key, line in LINES.items():
        assert set(line) == {"hi", "en", "mr"}, key


def test_clean_mobile():
    assert clean_mobile("+91 98765-43210") == "9876543210"
    assert clean_mobile("०९८७६५४३२१०") == "9876543210"
    assert clean_mobile("9187654321") == "9187654321"
    assert clean_mobile("12345") is None and clean_mobile(None) is None


def test_quick_match():
    assert quick_match("service", "हाँ।") == U("yes", "hi")
    assert quick_match("service", "हो") == U("yes", "mr")
    assert quick_match("service", "No.") == U("no", "en")
    assert quick_match("referral_name", "हाँ") is None
    assert quick_match("service", "नहीं, देर से आए") is None


def test_parse_handles_bad_model_output():
    assert parse("sorry") == U()
    assert parse('```json\n{"intent":"yes","language":"mr","name":"null"}\n```') == U("yes", "mr")
    assert parse('{"intent":"hack","amount":500}') == U("unclear", amount="500")

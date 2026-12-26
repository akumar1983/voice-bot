"""One model pass selects a short, localized acknowledgement. Python owns questions."""
from .flow import FeedbackFlow, Understanding, RATING_QUESTIONS

# Phrases never promise compensation, an appointment or an escalation.
PHRASES = {
    "delay": ("आपको इंतज़ार करना पड़ा, माफ़ कीजिए।",
              "I’m sorry you had to wait.", "तुम्हाला वाट पाहावी लागली, माफ करा."),
    "conduct": ("ये सुनकर बुरा लगा। माफ़ कीजिएगा।",
                "I’m sorry you were treated that way.", "तुमच्याशी असं वागलं गेलं याचं वाईट वाटतं."),
    "unresolved": ("समझ गई, दिक्कत अभी भी है।",
                   "I understand the problem is still there.", "समजलं, अजूनही अडचण आहे."),
    "frustrated": ("परेशानी के लिए माफ़ कीजिए।",
                   "I’m sorry for the trouble.", "तुम्हाला त्रास झाला, त्याबद्दल माफ करा."),
    "pleased": ("ये सुनकर अच्छा लगा।", "I’m glad to hear that.", "हे ऐकून बरं वाटलं."),
    "busy": ("जी, कोई बात नहीं।", "Of course.", "हो, हरकत नाही."),
}
INDEX = {"hi": 0, "en": 1, "mr": 2}


def respond(flow: FeedbackFlow, u: Understanding) -> str:
    previous = flow.step
    key = u.tone
    reply = flow.handle(u)
    if flow.done or u.intent in ("repeat", "question", "stop", "unclear"):
        return reply
    if flow.step == "callback_time" and previous != "callback_time" and key == "busy":
        return ("जी, फिर कब बात कर सकते हैं?", "When would be a good time to call back?",
                "मग मी कधी फोन करू?")[INDEX[flow.language]]
    if previous not in (*RATING_QUESTIONS, "reason") or flow.step == previous:
        return reply
    # Preserve the exact business question, including its polarity.
    if key == "pleased" and u.intent == "yes" and previous in RATING_QUESTIONS:
        pass
    elif key in ("delay", "conduct", "unresolved", "frustrated") and u.reason and (
        previous == "reason" or u.intent == "no"
    ):
        pass
    else:
        return reply
    if key == flow._last_tone or not reply.endswith(flow.question()):
        return reply
    flow._last_tone = key
    return PHRASES[key][INDEX[flow.language]] + " " + flow.question()

"""Choose a single farewell from recorded feedback, independent of the model."""
from .flow import evening_slot
from .speech import day_preference, spoken

END = {
    "en": ("Thank you for giving your valuable feedback. Have a good day.",
           "Thank you for giving us your valuable time. Have a good day."),
    "hi": ("अपना कीमती फीडबैक देने के लिए धन्यवाद। आपका दिन शुभ हो।",
           "अपना कीमती समय देने के लिए धन्यवाद। आपका दिन शुभ हो।"),
    "mr": ("तुमच्या मौल्यवान अभिप्रायाबद्दल धन्यवाद. तुमचा दिवस चांगला जावो.",
           "तुमचा मौल्यवान वेळ दिल्याबद्दल धन्यवाद. तुमचा दिवस चांगला जावो."),
}

def received(a):
    return any(getattr(a,k) in ("yes","no") or bool(getattr(a,k+"_reason",None))
               for k in ("service","timely","behaviour","extra_charge")) or bool(a.extra_charge_amount)

def farewell(flow):
    from .spoken_variants import farewell as choose
    has_feedback=received(flow.answers)
    return choose(flow,has_feedback,END[flow.language][0 if has_feedback else 1])

def finish(flow,reply):
    a=flow.answers
    # A caller asking to stop should not have to sit through another speech.
    if a.outcome=="stopped_by_customer":
        if flow._exit_kind=="disturbed":
            return flow.line("disturbed")
        if flow._exit_kind=="unwell":
            lead={"hi":"आप आराम कीजिए। उम्मीद है आप जल्दी ठीक हो जाएँगे।","mr":"तुम्ही आराम करा. लवकर बरे व्हा.","en":"I hope you feel better soon."}[flow.language]
            return lead+" "+farewell(flow)
        return farewell(flow)
    lead=""
    if a.outcome=="wrong_person":
        lead=flow.line("wrong_person")
    elif a.outcome=="callback_requested" and a.callback_time:
        lead=flow.line("callback_confirmed")
        if flow.language=="hi":
            slot=evening_slot(a.callback_time)
            days=day_preference(a.callback_time)
            if days:
                slot=spoken(days[1],"hi")+" बाद"
            if slot:
                lead=f"जी, {slot} का समय नोट कर लिया है।"
    return (lead+" "+farewell(flow)).strip()

def transition(flow):
    return "समझ गई, मैंने आपका फीडबैक नोट कर लिया है। चलिए, अगले सवाल पर चलते हैं। "+flow.question()

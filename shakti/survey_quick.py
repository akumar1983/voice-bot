"""Complete, stage-specific polite replies; never generalize ambiguous payment or partial answers."""
import re
import unicodedata
from .flow import Understanding

def norm(text):
    return re.sub(r"[\s,.।!…]+"," ",unicodedata.normalize("NFC",text).casefold()).strip()
YES=r"(?:हाँ|हां|हा|yes|yeah|haan|han|बिल्कुल|हो|होय)"
NO=r"(?:नहीं|नही|no|nahi|nahin|नाही)"
POLITE=r"(?:जी|मैडम|मैम|सर|madam|ma'am|sir|ji)"
def full(pattern,text):
    return not text.strip().endswith("?") and bool(re.fullmatch(unicodedata.normalize("NFC",pattern),norm(text),re.I))

def route(flow,text,language):
    if flow._asking or flow._holding:return None
    step=flow.step
    # Polite repeated replies only (plain yes/no already has a local route).
    if step in ("service","timely","behaviour","extra_charge","referral","continue_feedback"):
        if full(rf"(?:{POLITE} )?{YES}(?: {POLITE})(?: {YES})?",text) or full(rf"{YES} {YES}(?: {POLITE})?",text):
            return Understanding("yes",language)
        if full(rf"(?:{POLITE} )?{NO}(?: {POLITE})(?: {NO})?",text) or full(rf"{NO} {NO}(?: {POLITE})?",text):
            # Preserve existing earlier reason-reuse implementation for ratings.
            if step in ("timely","behaviour"):
                from .fast_answers import prior_reason
                return Understanding("no",language,reason=prior_reason(flow,step),tone="delay" if step=="timely" else "conduct")
            return Understanding("no",language)
    if step=="timely" and full(
        rf"{YES}(?: {POLITE})? (?:(?:काम |समस्या |issue )?(?:समय पर |टाइम पर )?)?(?:हल |सॉल्व |सोल्व |पूरा )?हो (?:गई|गयी|गया|गए)(?: थी| था| थे)?(?: {POLITE})?",text):
        return Understanding("yes",language)
    if step=="behaviour" and full(
        rf"(?:{NO} )?(?:{POLITE} )?(?:इंजीनियर का|उनका|उसका) (?:व्यवहार|बर्ताव) (?:तो )?(?:अच्छा नहीं था|ठीक नहीं था|बहुत खराब था)(?: और मैं संतुष्ट भी नहीं (?:हूं|हूँ))?(?: {POLITE})?",text):
        # Negative rating but not yet a concrete explanation. Ask what happened.
        return Understanding("no",language)
    if step=="reason" and flow._reason_for=="behaviour" and full(
        rf"(?:{POLITE} )?(?:वह|वो|वे|इंजीनियर|इंजीनियर साहब) (?:बहुत(?: ही)? )?(?:रूडली बिहेव|रूड बिहेव|rude behave|rudely behave|बुरा व्यवहार) कर रहे थे(?: {POLITE})?",text):
        return Understanding("provide",language,reason=text.strip(" ।.!"),tone="conduct")
    return None

def habitual_payment(flow,text):
    # They generally take money is NOT proof this customer actually paid.
    return not flow._asking and flow.step=="extra_charge" and full(
        rf"{YES}(?: {POLITE})? (?:पैसे )?(?:लेते हैं|लेता है|लेती है|लेते है|लेता हैं|lete hain)(?: {POLITE})?",text)

"""High-confidence context repair; never turn an off-topic tail into a new rating."""
import re
import unicodedata

def norm(text):
    return re.sub(r"[\s,.।!…]+"," ",unicodedata.normalize("NFC",text).casefold()).strip()

YES=r"(?:हाँ|हां|हा|जी|yes|yeah|haan|han)"
NO=r"(?:नहीं|नही|no|nahi|nahin)"
TIME=r"(?:समय पर|टाइम पर|टाइम पे|time pe|time par|samay par|on time)"
POLITE=r"(?:जी|मैडम|मैम|सर|madam|ma'am|sir|ji)"
POS_TAIL=r"(?:(?:सॉल्व|सोल्व|हल|ठीक|पूरा|solve|resolved|fixed) )?(?:हो (?:गई|गयी|गया|गए|गये)(?: थी| था| थे)?|हुई(?: थी)?|हुआ(?: था)?|ho (?:gayi|gai|gaya)(?: thi| tha)?)"
NEG_TAIL=r"(?:(?:सॉल्व|सोल्व|हल|ठीक|पूरा|solve) )?(?:नहीं|नही|nahi|nahin) (?:हो (?:पाई|पाया)|हुई|हुआ|हो (?:गई|गया|गयी)|hui|hua)(?: थी| था| thi| tha)?"
def match(pattern,text):
    return bool(re.fullmatch(unicodedata.normalize("NFC",pattern),norm(text),re.I))

def prefix_kind(text):
    """Only explicit unfinished timing affirmations; bare topic remains existing repair."""
    if text.strip().endswith("?"):return None
    if match(rf"{YES}(?: {POLITE})? (?:काम |समस्या |issue )?{TIME}",text):return "yes"
    # 'हाँ समय पर नहीं' is an incomplete negative, not a positive.
    if match(rf"(?:{YES} )?(?:काम |समस्या )?{TIME} {NO}",text):return "no"
    return None

def timing_tail(text):
    if text.strip().endswith("?"):return None
    if match(rf"{POS_TAIL}(?: {POLITE})?",text):return "yes"
    if match(rf"{NEG_TAIL}(?: {POLITE})?",text):return "no"
    return None

def complete_timing(text):
    """Explicit time + completed predicate. A late arrival alone is not late resolution."""
    if text.strip().endswith("?"):return None
    prefix=rf"(?:(?:{YES}|{NO})(?: {POLITE})? )?(?:काम |समस्या |issue |सर्विस )?{TIME} "
    if match(prefix+rf"{NEG_TAIL}(?: {POLITE})?",text):return "no"
    # Contradictory explicit 'no' plus positive predicate needs clarification.
    yesprefix=rf"(?:{YES}(?: {POLITE})? )?(?:काम |समस्या |issue |सर्विस )?{TIME} "
    if match(yesprefix+rf"{POS_TAIL}(?: {POLITE})?",text):return "yes"
    return None

# Require a verbatim, explicit rating about the worker's behaviour (not generic
# dissatisfaction, assumed delay, or an accusation about somebody else).
CONDUCT_SUBJECT=r"(?:उनका|उनके|उसका|उसके|इंजीनियर का|इंजीनियर साहब का|आपके इंजीनियर का)"
CONDUCT_NEG=rf"{CONDUCT_SUBJECT} (?:व्यवहार|बर्ताव) (?:भी )?(?:(?:बहुत |काफी )?(?:खराब|बुरा) था|अच्छा नहीं था|ठीक नहीं था)"
CONDUCT_POS=rf"{CONDUCT_SUBJECT} (?:व्यवहार|बर्ताव) (?:भी )?(?:बहुत )?(?:अच्छा|ठीक) था"
EN_NEG=r"(?:the engineer's|his|their) behavio[u]?r was (?:not good|bad|poor|rude)"
EN_POS=r"(?:the engineer's|his|their) behavio[u]?r was (?:good|fine|polite|very good)"
def conduct_value(text):
    if text.strip().endswith("?"):return None
    if match(CONDUCT_NEG,text) or match(EN_NEG,text):return "no"
    if match(CONDUCT_POS,text) or match(EN_POS,text):return "yes"
    return None

def prior_conduct(flow):
    """Only unambiguous earlier negative feedback. Preserve original literal span."""
    negatives=[]
    for raw in (flow.answers.service_reason,flow.answers.timely_reason):
        if not raw:continue
        # Conditional/contradictory/multi-worker attribution is not reliable.
        if re.search(r"लेकिन|मगर|परंतु|हालांकि|हालाँकि|अगर|शायद|दूसरे इंजीनियर|दूसरा इंजीनियर|\b(?:but|however|if|maybe|another engineer|other engineer)\b|\?",raw,re.I):
            return None
        for clause in re.split(r"[,।;.!]+|\s+(?:और(?:\s+दूसरा)?|and)\s+",raw,flags=re.I):
            clause=re.sub(r"^\s*(?:एक तो|पहले तो|दूसरा|दूसरी बात)\s+","",clause).strip()
            result=conduct_value(clause)
            if result=="yes":return None
            if result=="no":negatives.append(clause)
    if negatives:return negatives[-1]
    from . import complaint_memory
    return complaint_memory.prior(flow) if complaint_memory.enabled() else None

def identity_question(text):
    # Exact standalone questions only. Negations, requests to stop, and mixed
    # feedback remain with normal handling.
    v=norm(text).rstrip("?").strip()
    return bool(re.fullmatch(
        r"(?:क्या )?(?:आप|तुम) (?:एक )?(?:बॉट|रोबोट|एआई|ए आई|AI|bot|robot|मशीन|इंसान|मनुष्य|ह्यूमन)(?: हैं| हो| है)(?: या (?:बॉट|एआई|रोबोट|इंसान|ह्यूमन))?|"
        r"(?:आप|तुम) (?:बॉट|एआई|रोबोट|इंसान) (?:हो|हैं) या (?:बॉट|एआई|रोबोट|इंसान)|"
        r"are you (?:an? )?(?:ai|bot|robot|human|real person|automated assistant)(?: or (?:an? )?(?:ai|bot|robot|human|real person))?|"
        r"aap (?:ai|bot|robot|insaan|human) (?:ho|hain)|तुम्ही (?:बॉट|एआय|रोबोट|माणूस) आहात का",v,re.I))

IDENTITY={"hi":"मैं एक एआई वॉइस असिस्टेंट हूँ, शक्ति पंप्स की ओर से बात कर रही हूँ।",
          "en":"I'm an AI voice assistant calling on behalf of Shakti Pumps.",
          "mr":"मी शक्ती पंप्सतर्फे बोलणारी एआय व्हॉइस असिस्टंट आहे."}

def correction(flow,text):
    """Explicit current correction to a known behaviour grade at another stage."""
    if flow.step not in ("service","timely","extra_charge","amount","referral") or (flow.step not in ("service","timely") and flow.answers.behaviour not in ("yes","no")):
        return None
    raw=re.sub(r"^(?:नहीं|नही|हाँ|हां|जी|no|yes)[ ,]+","",text.strip(),flags=re.I)
    value=conduct_value(raw)
    if value is None:return None
    flow.answers.behaviour=value
    flow.answers.behaviour_reason=raw.strip(" ।.!") if value=="no" else None
    return value

def ack(flow):
    return {"hi":"अच्छा।","en":"I see.","mr":"समजलं."}[flow.language]

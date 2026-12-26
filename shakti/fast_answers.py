"""Stage-specific, complete answers: no LLM, no guessing from fragments."""
import re
import unicodedata
from .flow import Understanding
from . import quality

def norm(text):
    return re.sub(r"[\s,.।!…]+"," ",unicodedata.normalize("NFC",text).casefold()).strip()

YES=r"(?:हाँ|हां|हा|जी|बिल्कुल|यस|yes|yeah|haan|han)"
NO=r"(?:नहीं|नही|no|nahi|nahin)"
POLITE=r"(?:जी|मैडम|मैम|सर|madam|ma'am|sir|ji)"
PREFIX=rf"(?:{YES} ){{1,2}}(?:{POLITE} )?"
SUFFIX=rf"(?: {POLITE})?"
POSITIVE={
    "service":rf"(?:{PREFIX})?(?:मैं )?(?:संतुष्ट (?:हूँ|हूं|है|हो|था|थी)|संतुष्ट|सेटिस्फाइड|सैटिस्फाइड|सैटिसफाइड|satisfied){SUFFIX}",
    "timely":rf"{PREFIX}(?:(?:काम |सर्विस )?(?:समय|टाइम) पर )?(?:पूरा |हल )?हो (?:गया|गई) (?:था|थी){SUFFIX}",
    "behaviour":rf"{PREFIX}(?:अच्छे से बात (?:की|की थी)|ठीक (?:था|थे|थी)){SUFFIX}",
}
SERVICE_NO=rf"(?:{NO} )?(?:{POLITE} )?(?:मैं )?संतुष्ट {NO} (?:हूँ|हूं|था|थी|है){SUFFIX}"
BEHAVIOUR_NO=rf"(?:{NO} )?(?:{POLITE} )?(?:(?:वो|वह|उन्होंने) )?अच्छे से बात (?:तो )?{NO} की(?: थी)?{SUFFIX}"
TIMING_NO=rf"{NO}(?: {POLITE})? (?:इतने|बहुत|काफी) (?:लेट|देर से) (?:आए|आये)(?: थे)? तो (?:समय|टाइम) पर (?:कहां|कहाँ) (?:हल हो(?:ता|ती)|होगा|होगी|लोगे|पूरा होता|होता|हुआ|हुई)"
CONDUCT=(
    r"(?:आपका|आपके|उनका|उनके|इंजीनियर का|आपका इंजीनियर का|आपके इंजीनियर का) (?:व्यवहार|बर्ताव) (?:भी )?(?:बहुत )?(?:खराब|बुरा|अच्छा नहीं) था",
    r"(?:वह|वो|उन्होंने|इंजीनियर) (?:बहुत )?(?:गुस्सा|झगड़ा|झगड़ा|अजीब सा व्यवहार|बुरा व्यवहार) कर रहे थे",
)
def matches(pattern,value):
    return re.fullmatch(unicodedata.normalize("NFC",pattern),value,re.I) is not None

def prior_reason(flow,topic):
    sources=[flow.answers.service_reason]
    if topic=="behaviour":sources.append(flow.answers.timely_reason)
    for raw in sources:
        if not raw or re.search(r"लेकिन|मगर|परंतु|\b(?:but|however)\b",raw,re.I):continue
        for clause in re.split(r"[,।;.!]+|\s+(?:दूसरा|ऊपर से|और|and)\s+",raw,flags=re.I):
            text=clause.strip()
            n=norm(text)
            if topic=="timely" and (quality.explicit_late_clause(text) or matches(
                r"(?:अरे )?(?:एक तो )?(?:वह|वो|इंजीनियर|वे) (?:समय|टाइम) पर नहीं (?:आए|आये)(?: थे)?",n)):
                return text
            if topic=="behaviour" and any(matches(p,n) for p in CONDUCT):
                return text
    return None

def route(flow,text,lang):
    stage=flow.step
    value=norm(text)
    if not value or flow._asking or flow._holding:return None
    extra=additional_route(flow,text,lang)
    if extra is not None:return extra
    # A polite question "बताइए क्या बात करनी है?" following explicit consent.
    if stage=="greeting" and matches(
        rf"{PREFIX}(?:(?:हो सकता है )?(?:बताइए|बताइये|बोलिए|पूछिए) क्या बात करनी है)\??",value):
        return Understanding("yes",lang)
    if text.strip().endswith("?") and not (stage=="timely" and matches(TIMING_NO,value.rstrip("?"))):
        return None
    if stage=="callback_time" and matches(
        rf"{NO}(?: {POLITE})?(?: आप)? (?:मेरे को|मुझे) (?:कॉल|फोन|फ़ोन) मत करना",value):
        return Understanding("stop",lang)
    if stage in POSITIVE and matches(POSITIVE[stage],value):
        return Understanding("yes",lang)
    if stage=="greeting" and matches(rf"{NO}(?: {POLITE})?",value):
        return Understanding("no",lang)
    if stage=="service" and matches(SERVICE_NO,value):
        return Understanding("no",lang)
    if stage=="behaviour" and (matches(BEHAVIOUR_NO,value) or matches(rf"{NO}(?: {POLITE})?",value)):
        return Understanding("no",lang,reason=prior_reason(flow,stage),tone="conduct")
    if stage=="timely" and (matches(TIMING_NO,value.rstrip("?")) or quality.clear_timing_no(text)):
        return Understanding("no",lang,reason=prior_reason(flow,stage),tone="delay")
    if stage=="reason" and any(matches(p,value) for p in CONDUCT):
        return Understanding("provide",lang,reason=text.strip(" ।."),tone="conduct")
    if stage=="extra_charge" and matches(rf"{YES}(?: {POLITE})? लिख देना",value):
        return Understanding("yes",lang)
    return None


# SHAKTI_LOCAL_SURVEY_V2: narrow, complete contextual answers.
def additional_route(flow,text,lang):
    stage=flow.step
    value=norm(text)
    if flow._asking or flow._holding or not value:return None
    if stage=="greeting" and matches(
        rf"(?:(?:{PREFIX})(?:हो सकत[ीेा] (?:है|हैं) )?)?(?:बताइए|बताइये|बोलिए|पूछिए|पूछिये)(?: {POLITE})?(?: क्या बात (?:करना|करनी) है| क्या बात है)?\??",value):
        # A direct invitation to speak, not a generic request to explain policy.
        return Understanding("yes",lang)
    if text.strip().endswith("?"):return None
    if stage=="timely" and matches(
        rf"{PREFIX}लगभग (?:(?:समय|टाइम) पर )?(?:पूरा )?हो (?:गया|गई) (?:था|थी){SUFFIX}",value):
        return Understanding("yes",lang)
    if stage=="behaviour" and matches(
        rf"{PREFIX}(?:(?:बहुत )?अच्छे लोग थे|(?:वे|वो|वह) अच्छे थे|अच्छा व्यवहार था){SUFFIX}",value):
        return Understanding("yes",lang)
    if stage=="extra_charge" and matches(
        rf"(?:{NO} )?(?:{POLITE} )?(?:(?:मेरा|हमारा) पंप (?:गारंटी|वारंटी) में था तो )?(?:कोई (?:भी )?)?(?:पैसा|पैसे|रुपये|रुपए) (?:चार्ज नहीं किया|नहीं लिया|नहीं लिए|नहीं लिये)(?: उन्होंने)?{SUFFIX}",value):
        return Understanding("no",lang)
    if stage=="referral_number" and flow.answers.referral_name:
        # Only a full, explicitly supplied digit string; no guessing missing digits,
        # alternatives, other people's numbers, dates, or arbitrary numeric sentences.
        raw=unicodedata.normalize("NFC",text).strip(" ।.!…")
        prefix=rf"(?:(?:{POLITE})[ ,]+)?(?:(?:उसका|उनका|उसके|उनके|उस) (?:फोन |फ़ोन |मोबाइल )?नंबर(?: है)?[ ,:]+|(?:his|her|their) (?:phone |mobile )?number (?:is )?)?"
        m=re.fullmatch(prefix+r"(?P<number>\+?\d(?:[\d ,\-]{8,20}\d))",raw,re.I)
        if m:
            from .flow import clean_mobile
            phone=clean_mobile(m["number"])
            if phone:return Understanding("provide",lang,phone=phone)
    if stage=="referral_name":
        # Require an explicit name introduction and a short literal span. Unknown,
        # negated, qualified or multi-part statements still use the model.
        raw=unicodedata.normalize("NFC",text).strip(" ।.!…")
        m=re.fullmatch(rf"(?:(?:{POLITE})[ ,]+)?(?:उसका|उनका) नाम (?P<name>[\u0900-\u097fA-Za-z]+(?: [\u0900-\u097fA-Za-z]+){{0,2}}) है",raw,re.I)
        if m:
            name=m["name"]
            bad=r"नहीं|नही|याद|पता|शायद|कुछ|कोई|कौन|बत|गुप्त|गलत|अभी|बाद|नंबर|फोन|और|लेकिन|मैडम|मैम|सर|\b(?:not|no|maybe|unknown|name|number|and|or|different)\b"
            if not re.search(bad,name,re.I) and not any(c.isdecimal() for c in name):
                return Understanding("provide",lang,name=name)
    return None

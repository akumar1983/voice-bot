"""High-confidence, explicit in-call evidence and complete local replies."""
import re,unicodedata,os
from .flow import Understanding
from . import quality, affect
def norm(t):return re.sub(r"[\s,.।!…]+"," ",unicodedata.normalize("NFC",t).casefold()).strip()
MIX=r"लेकिन|मगर|परंतु|हालांकि|हालाँकि|अगर|शायद|दूसरे इंजीनियर|दूसरा इंजीनियर|\b(?:but|however|if|maybe|another engineer|other engineer)\b"
SUB=r"(?:(?:आपका|आपके|यह|ये|वह|वो|वे|उनका|उसका|इंजीनियर साहब|इंजीनियर|आपका इंजीनियर|आपके इंजीनियर|वो इंजीनियर|वह इंजीनियर))"
SEVERE=r"(?:नालायक और )?(?:बदतमी[ज़ज]|झगड़ाकू|झगडाकू|रूड|बत्तमी[ज़ज])"
BEHAVE=r"(?:बहुत(?: ही)? |काफी |काफ़ी )?"
CONDUCT=(
    rf"(?:अरे )?{SUB} {BEHAVE}{SEVERE}(?: किस्म के)? (?:था|थे|थी)",
    rf"(?:अरे )?{SUB} {BEHAVE}(?:वाहियात|बदतमी[ज़ज]ी से|गलत|बुरी) बात(?:ें)? कर रह(?:ा था|े थे|ी थी)",
    rf"(?:अरे )?{SUB} {BEHAVE}(?:गुस्सा|झगड़ा|झगड़ा|झगड[़]?ा|बहस|बदतमी[ज़ज]ी) कर रह(?:ा था|े थे|ी थी)",
    rf"(?:अरे )?(?:उन्होंने|उसने|इंजीनियर ने) (?:मुझसे |हमसे |मेरे साथ )?{BEHAVE}(?:बदतमी[ज़ज]ी|बहस|झगड़ा|गाली गलौज) (?:की|किया|करी|करे थे)",
    r"(?:the engineer|he|they) (?:was|were) (?:very |extremely )?(?:rude|abusive|disrespectful)",
)
def explicit_conduct(text):
    if not text or "?" in text or re.search(MIX,text,re.I):return None
    # A literal whole clause, including actor and behaviour predicate. Do not
    # mine mere emotion words, allegations about other people, or negation.
    for clause in re.split(r"[,।;.!]+|\s+(?:दूसरा|ऊपर से)\s+",text):
        raw=re.sub(r"^\s*(?:एक तो|पहले तो)\s+","",clause).strip()
        v=norm(raw)
        if any(re.fullmatch(p,v,re.I) for p in CONDUCT):return raw
    return None

def remember(flow,text):
    if flow._asking or flow._holding or flow.step not in ("service","timely","behaviour","reason"):return
    reason=explicit_conduct(text)
    if reason and flow.answers.behaviour is None:
        flow._conduct_evidence=reason

def prior(flow):
    if flow.answers.behaviour=="yes":return None
    return flow._conduct_evidence or next((r for text in (flow.answers.service_reason,flow.answers.timely_reason) if (r:=explicit_conduct(text))),None)

def enabled():return os.getenv("SHAKTI_COMPLAINT_MEMORY","on").lower()!="off"
YES=r"(?:हाँ|हां|हा|yes|haan|han)"
NO=r"(?:नहीं|नही|no|nahi|nahin)"
POL=r"(?:जी|मैडम|मैम|सर|madam|sir|ji)"
def match(p,v):return bool(re.fullmatch(p,v,re.I))
def local(flow,text,lang):
    if not enabled() or flow._asking or flow._holding:return None
    step=flow.step; v=norm(text)
    if step=="greeting" and match(rf"{YES}(?: {POL})? (?:बताइए|बताइये|बोलिए) क्या बात करनी है(?: आपको)?\??",v):
        return Understanding("yes",lang)
    if text.strip().endswith("?"):return None
    if step=="service" and match(rf"{NO}(?: {POL})? कुछ नहीं",v):
        return Understanding("no",lang)
    if step in ("service","behaviour") and match(rf"{NO}(?: {POL})? (?:ठीक नहीं था|ठीक नहीं थी|अच्छा नहीं था|अच्छी नहीं थी)",v):
        return Understanding("no",lang,reason=prior(flow) if step=="behaviour" else None)
    if step=="behaviour" and match(rf"{NO}(?: {POL})? (?:बात नहीं की अच्छे से|अच्छे से बात नहीं की)(?: थी)?",v):
        return Understanding("no",lang,reason=prior(flow),tone="conduct")
    if step=="timely" and match(rf"{NO}(?: {POL})? (?:(?:समय|टाइम) पर (?:तो )?(?:हल |पूरा |सॉल्व )?{NO} (?:हुई|हुआ|हो पाई|हो पाया)(?: थी| था)?|{NO} (?:हुई|हुआ|हो पाई|हो पाया)(?: थी| था)?)",v):
        return Understanding("no",lang,reason=quality.remembered_delay(flow),tone="delay")
    if step=="referral" and match(rf"{NO}(?: {POL})? बिल्कुल भी {NO}",v):
        return Understanding("no",lang)
    if step=="extra_charge" and match(rf"{YES}(?: {POL})? (?:लेके|ले के|लेकर) गए हैं(?: ना)?",v):
        return Understanding("yes",lang)
    if step=="reason" and flow._reason_for=="behaviour":
        reason=explicit_conduct(text)
        if reason:return Understanding("provide",lang,reason=reason,tone="conduct")
    return None

def ambiguous_payment(flow,text):
    return enabled() and not flow._asking and flow.step=="extra_charge" and match(rf"{YES}(?: {POL})? ले रहे(?: हैं)? ना",norm(text))
def mixed_rating(flow,text):
    return enabled() and not flow._asking and flow.step in ("service","timely","behaviour") and match(r"(?:ठीक से तो नहीं कह सकता|ठीक से तो नहीं कह सकती) फिर भी ठीक है",norm(text))
def skip_referral(flow):
    # Opt-in business policy, not an inferred emotion: verified conversation
    # evidence of conduct complaint, or a confirmed positive paid amount.
    if os.getenv("SHAKTI_SKIP_COMPLAINT_REFERRAL","off").lower()!="on":return False
    from .charge_review import normalize_amount
    from decimal import Decimal
    amount=normalize_amount(flow.answers.extra_charge_amount)
    return bool((flow.answers.behaviour=="no" and (prior(flow) or explicit_conduct(flow.answers.behaviour_reason))) or
                (flow.answers.extra_charge=="yes" and amount is not None and Decimal(amount)>0))

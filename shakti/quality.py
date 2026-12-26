"""Conservative local handling of explicit complaints; preserve verbatim transcript."""
import re
import unicodedata
from .flow import Understanding
from .timing import active

_STOP=re.compile(
    r"(?:(?:आप|तुम|मैडम|madam|please)\s+)*(?:" 
    r"(?:फोन|फ़ोन|कॉल|call|phone)(?:\s+को)?\s+(?:डिस्कनेक्ट|disconnect|बंद|रख)(?:\s+(?:कर|कीजिए|करिए|दो|दीजिए|दें|दोनों|करो|दो जी|कर दो|कर दीजिए))*"
    r"|मुझे\s+आपसे\s+बात\s+नहीं\s+करनी(?:\s+है)?"
    r"|(?:please\s+)?disconnect(?:\s+the)?\s+call"
    r"|i\s+do\s+not\s+want\s+to\s+talk"
    r")(?:\s+(?:मैडम|madam|जी|please))?",re.I
)
# Exclusions are intentionally broad; uncertain/side-question speech stays with the model.
_EXCLUDE=re.compile(
    r"फोन\s+(?:कर|रख)|फ़ोन\s+(?:कर|रख)|कॉल\s+(?:कर|बंद)|डिस्कनेक्ट|disconnect|hang up|"
    r"बाद\s+में\s+(?:बात|कॉल|फोन)|call\s+(?:me\s+)?(?:back|later)|"
    r"बात\s+नहीं\s+करनी|परेशान\s+मत|मुझे\s+परेशान|don't\s+(?:call|want)|do not\s+(?:call|want)|"
    r"तबीयत|तबियत|बीमार|unwell|not feeling well|wrong number|गलत\s+नंबर|"
    r"पता\s+नहीं|याद\s+नहीं|नहीं\s+बत|नही\s+बत|don't remember|don.t know|"
    r"क्या\s+(?:आप|तुम|मुझे|मैं|कंपनी)|कैसे\s+(?:कर|होगा)|कब\s+(?:आए|आएंगे|करेंगे)|"
    r"can\s+(?:you|i)|could\s+(?:you|i)|how\s+(?:do|can)|what\s+(?:is|are)|where\s+(?:is|can)",
    re.I)
_ACTOR=re.compile(r"उन्होंने|उनका|उनकी|उनके|उनसे|उन्हें|वो|वह|इंजीनियर|टेक्नीशियन|कंपनी|सर्विस|काम|पंप|समस्या|परेशानी|व्यवहार|बर्ताव|पैसे|engineer|technician|service|company|pump|work|behavio[u]?r|payment|they|he\b",re.I)
_CONDUCT=re.compile(r"ड्रामा|नाटक|बदतमीज|बदतमीज़|बुरा\s+व्यवहार|कष्टकारी|रूखा|गलत\s+बात|गाली|rude|misbehav|unprofessional|drama|argu|shout",re.I)
_DELAY=re.compile(r"देर|लेट|इंतज़ार|इंतजार|समय\s+पर\s+नहीं|दिन\s+बाद|late|delay|waited|not on time",re.I)
_UNRESOLVED=re.compile(r"ठीक\s+नहीं|हल\s+नहीं|काम\s+नहीं|अभी\s+भी|नहीं\s+हुआ|नहीं\s+हुई|not fixed|not resolved|still broken|did not fix",re.I)
_MONEY=re.compile(r"पैसे\s+(?:नहीं\s+दे(?:ती|ते)|मांग|माँग|देने\s+पड़ेंगे|देना\s+पड़ेगा|लिए|ले\s+लिए)|(?:पैसे|रुपये|रुपए).*(?:मांग|माँग)|extra\s+(?:money|charge|payment)|asked\s+for\s+money|demanded\s+money|charged\s+extra",re.I)
_FRUSTRATED=re.compile(r"बहुत\s+परेशानी|खराब|बेकार|दिक्कत|कष्ट|poor|terrible|problem|trouble",re.I)
_RHETORICAL=re.compile(r"(?:कहां|कहाँ|कहा)\s+(?:हल|हॉल|हेलो|सॉल्व)\s+(?:हुई|हुआ)\s+(?:थी|था)",re.I)

def normalize(text):
    return unicodedata.normalize("NFC",text).strip(" \t\r\n?!.।…,")

def explicit_stop(text):
    value=re.sub(r"[.,?।!…\s]+"," ",normalize(text).casefold()).strip()
    return bool(_STOP.fullmatch(value))

def specific_reason(text,lang,step):
    """Only confident complaint statements (not arbitrary speech or inferred ratings)."""
    value=normalize(text)
    if not 8<=len(value)<=300 or len(value.split())<3 or _EXCLUDE.search(value):
        return None
    # Trailing question is probably a genuine question. Leading noise punctuation is ignored.
    if text.strip().endswith("?"):
        return None
    if not _ACTOR.search(value):
        return None
    tone=("conduct" if _CONDUCT.search(value) else "delay" if _DELAY.search(value) else
          "unresolved" if _UNRESOLVED.search(value) else
          "frustrated" if _MONEY.search(value) or _FRUSTRATED.search(value) else None)
    if tone is None:
        return None
    # Don't create a negative rating based on unrelated criticism. Only the
    # immediate, rhetorical unresolved answer to the pending timing question.
    if step=="timely" and not _RHETORICAL.search(value):
        return None
    if step not in ("reason","timely"):
        return None
    return Understanding("provide" if step=="reason" else "no",lang,reason=value,tone=tone)

def literal_reason_fallback(text):
    """Recover the literal utterance when the model explicitly classified it as a reason."""
    value=normalize(text)
    if not 8<=len(value)<=300 or len(value.split())<3 or _EXCLUDE.search(value) or text.strip().endswith("?"):
        return None
    if re.fullmatch(r"(?:जी|हाँ|हां|नहीं|नही|ठीक है|yes|no|okay|ok|thank you|धन्यवाद)",value,re.I):
        return None
    return value

def trace(path):
    row=active.get()
    if row is not None:
        row["quality_path"]=path

def clarify_reason(flow):
    """One repair attempt, then move on without fabricating optional detail."""
    flow._unclear+=1
    if flow._unclear<2:
        trace("reason_clarification")
        return {"hi":"माफ़ कीजिए, वजह ठीक से सुन नहीं पाई। एक बार फिर बताएँगे?",
                "en":"Sorry, I didn't catch the reason. Could you tell me once more?",
                "mr":"माफ करा, कारण नीट ऐकू आलं नाही. पुन्हा सांगाल का?"}[flow.language]
    trace("reason_skipped_after_clarification")
    flow._model_errors=0
    next_question=flow._after_rating(flow._reason_for)
    return {"hi":"कोई बात नहीं। ","en":"That's okay. ","mr":"हरकत नाही. "}[flow.language]+next_question


def current_path():
    row=active.get()
    return row.get("quality_path") if row is not None else None


# SHAKTI_CHARGE_ACK_V1: contextual yes/no to the question "was money taken?"
def charge_ack(text):
    value = re.sub(r"[\s,.!?।…]+", " ", normalize(text).casefold()).strip()
    positive = (
        r"(?:(?:हाँ|हां|हा|जी|बिल्कुल)(?:\s+जी)?\s+)?"
        r"(?:पैसे\s+)?(?:लिए|लिये|ले\s+लिए)\s+(?:थे|हैं|है|था)"
        r"(?:\s+(?:जी|मैडम|सर))?"
    )
    negative = (
        r"(?:जी\s+)?(?:(?:नहीं|नही|न|नहीं जी)\s+)?"
        r"(?:कोई\s+)?(?:पैसे\s+)?(?:नहीं|नही)\s+(?:लिए|लिये|ले\s+लिए)(?:\s+(?:थे|हैं|है|था))?"
        r"(?:\s+(?:जी|मैडम|सर))?"
    )
    roman_positive = r"(?:(?:haan|han|ha|ji|yes)\s+)?(?:paise\s+)?(?:liye|lie|liya)\s+(?:the|tha|hain|hai)(?:\s+(?:ji|madam|sir))?"
    roman_negative = r"(?:(?:ji|no|nahi|nahin)\s+)?(?:paise\s+)?(?:nahi|nahin)\s+(?:liye|lie|liya)(?:\s+(?:the|tha|hain|hai))?"
    en_positive = r"yes(?:\s+(?:he|she|they))?\s+(?:did|took(?:\s+(?:extra\s+)?money)?)(?:\s+(?:sir|madam))?"
    en_negative = r"no(?:\s+(?:he|she|they))?\s+(?:did not|didn.t|did not take money|didn.t take money)(?:\s+(?:sir|madam))?"
    if any(re.fullmatch(p, value, re.I) for p in (negative,roman_negative,en_negative)):
        return "no"
    if any(re.fullmatch(p, value, re.I) for p in (positive,roman_positive,en_positive)):
        return "yes"
    return None


# SHAKTI_FAST_CLEAR_POSITIVES_V1: whole-utterance confirmations only.
def positive_ack(step, text):
    value = re.sub(r"[\s,.!?।…]+", " ", normalize(text).casefold()).strip()
    yes=r"(?:हाँ|हां|हा|जी|बिल्कुल|haan|han|ha|ji|yes|yeah)"
    respectful=r"(?:\s+(?:जी|मैडम|सर|ji|madam|sir))?"
    # No partial matching: contradictory or detailed feedback still goes to the model.
    patterns={
        "greeting": [
            rf"(?:{yes}\s+)?(?:अभी\s+)?(?:बात\s+)?(?:हो|कर)\s+सकत[ीेा]\s+(?:है|हैं|हो)(?:\s+(?:बताइए|बताइये|पूछिए|पूछिये|बोलिए)){respectful}",
            rf"{yes}\s+(?:बताइए|बताइये|पूछिए|पूछिये|बोलिए){respectful}",
            rf"(?:{yes}\s+)?(?:baat\s+)?(?:ho|kar)\s+sakt(?:i|e|a)\s+(?:hai|hain|he)\s+(?:bataiye|bataye|puchiye|poochiye|boliye){respectful}",
        ],
        "service": [
            rf"{yes}\s+(?:संतोष\s+से|संतुष्ट\s+(?:हूँ|हूं|हैं|था|थे)|(?:सर्विस|काम)\s+अच्छ[ाी]\s+(?:था|थी|है)|(?:सब\s+)?ठीक\s+(?:था|थी|है)){respectful}",
            rf"{yes}\s+(?:santusht\s+(?:hoon|hun|hu)|satisfied|(?:service|kaam)\s+ach[ch]*[ai]\s+th[ai]){respectful}",
        ],
        "timely": [
            rf"{yes}\s+(?:(?:समय\s+पर|टाइम\s+पर)\s+)?(?:हो\s+गया\s+था|हो\s+गई\s+थी|हल\s+हो\s+गई\s+थी|पूरा\s+हो\s+गया\s+था){respectful}",
            rf"{yes}\s+(?:(?:time\s+pe|samay\s+par)\s+)?(?:ho\s+gaya\s+tha|ho\s+gayi\s+thi|it\s+was\s+on\s+time){respectful}",
        ],
        "behaviour": [
            rf"{yes}\s+(?:ठीक\s+(?:था|थे|थी)|अच्छ[ाेी]\s+(?:था|थे|थी)|अच्छे\s+से\s+बात\s+की\s+थी){respectful}",
            rf"{yes}\s+(?:thik|theek|achha|accha|acha)\s+(?:tha|the|thi){respectful}",
        ],
    }
    return any(re.fullmatch(pattern,value,re.I) for pattern in patterns.get(step,()))


# SHAKTI_TURN_REPAIR_V1
def incomplete_rating_fragment(step, text):
    """A bare topic isn't a rating. Never interpret it as an affirmative."""
    if step != "timely":
        return False
    value = re.sub(r"[\s,.!?।…]+", " ", normalize(text).casefold()).strip()
    return value in {"समय", "समय पर", "टाइम", "टाइम पर", "time", "on time", "samay", "samay par", "time pe"}


def explicit_delay_answer(step, text, lang):
    """A whole answer explicitly denying on-time completion AND stating late arrival."""
    if step != "timely" or text.strip().endswith("?") or _EXCLUDE.search(text):
        return None
    value = re.sub(r"[\s,.!?।…]+"," ",normalize(text).casefold()).strip()
    patterns = (
        r"(?:(?:नहीं|नही)\s+)?(?:काम\s+)?(?:समय|टाइम)\s+पर\s+(?:तो\s+)?(?:नहीं|नही)\s+(?:हुआ|हुई|हो पाया|पूरा हुआ)(?:\s+(?:था|थी))?(?:\s+(?:जी|मैडम|सर))?\s+(?:इंजीनियर|टेक्नीशियन|वह|वो)(?:\s+(?:साहब|सब|जी))?\s+(?:बहुत\s+|काफी\s+|थोड़ा\s+)?(?:लेट|देर से)\s+(?:आए|आये|आया|आयी|आई)(?:\s+(?:थे|था|थी))?",
        r"(?:no\s+)?(?:the\s+)?(?:work|repair|service)\s+(?:was not|wasn't|did not get)\s+(?:completed|finished|done)\s+on time\s+(?:(?:because|as)\s+)?(?:the\s+)?(?:engineer|technician)\s+(?:arrived|came)\s+(?:(?:very|quite|a little)\s+)?late",
        r"no\s+(?:the\s+)?(?:engineer|technician)\s+(?:arrived|came)\s+(?:(?:very|quite|a little)\s+)?late",
    )
    if not 8<=len(value)<=300:
        return None
    if any(re.fullmatch(p,value,re.I) for p in patterns):
        return Understanding("no",lang,reason=normalize(text),tone="delay")
    return None


# SHAKTI_REUSE_DELAY_REASON_V1
def clear_timing_no(text):
    """Short whole negative reply, not a fragment with mixed feedback."""
    value=re.sub(r"[\s,.!।…]+"," ",normalize(text).casefold()).strip()
    return not text.strip().endswith("?") and bool(re.fullmatch(
        r"(?:नहीं|नही|ना|no|nahi|nahin)(?:\s+(?:जी|मैडम|सर|madam|ma'am|sir|ji))?",value,re.I))

def explicit_late_clause(text):
    """A standalone complaint clause about arrival delay, with no contradiction."""
    value=normalize(text)
    if not 3<=len(value.split())<=18 or _EXCLUDE.search(value) or text.strip().endswith("?"):
        return None
    if re.search(r"नहीं|नही|न था|न थे|\b(?:not|never|but|however|nahi|nahin)\b|लेकिन|मगर|परंतु",value,re.I):
        return None
    compact=re.sub(r"[\s,.।!…]+"," ",value.casefold()).strip()
    late=r"(?:लेट|देर से|late|der se)"
    patterns=(
        rf"(?:(?:एक तो|पहले तो)\s+)?(?:(?:इंजीनियर|टेक्नीशियन|वो|वह|वे|उन्होंने)(?:\s+(?:सर|साहब|जी|सब))?\s+)?(?:(?:बहुत|काफी|काफ़ी|थोड़ा)\s+)?{late}\s+(?:आए|आये|आया|आई|आयी)(?:\s+(?:थे|था|थी))?",
        r"(?:(?:the\s+)?(?:engineer|technician|he|they)\s+)?(?:arrived|came)\s+(?:(?:very|quite|a little)\s+)?late",
        r"(?:(?:engineer|technician|woh|wo)(?:\s+(?:sir|sahab))?\s+)?(?:(?:bahut|bohot|kaafi|thoda)\s+)?(?:late|der se)\s+(?:aaye|aye|aaya)(?:\s+(?:the|tha))?",
    )
    return value if any(re.fullmatch(p,compact,re.I) for p in patterns) else None

def remembered_delay(flow):
    """Reuse only a verbatim explicit arrival-delay clause already in this call."""
    raw=flow.answers.service_reason
    if not raw or re.search(r"लेकिन|मगर|परंतु|\b(?:but|however)\b",raw,re.I):
        return None
    for clause in re.split(r"[,।;.!]+|\s+(?:दूसरा|और|and)\s+",raw,flags=re.I):
        found=explicit_late_clause(clause)
        if found:return found
    return None

def direct_delay_no(text,lang):
    # No + explicit arrival delay. A standalone late arrival by itself does
    # not prove the repair finished late.
    match=re.fullmatch(r"\s*(?:नहीं|नही|no|nahi|nahin)(?:[ ,।]+(?:जी|मैडम|सर|madam|sir|ji))?[ ,।]+(.+?)\s*",text,re.I)
    if not match:return None
    clause=explicit_late_clause(match[1])
    return Understanding("no",lang,reason=clause,tone="delay") if clause else None

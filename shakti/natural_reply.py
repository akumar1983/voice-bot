"""Prefer one-pass natural model speech only for verifiable survey transitions."""
import os
import re

class GeneratedSpeech(str):
    """Internal marker: a validated generated line, not a scripted fallback."""

def enabled():
    return os.getenv("SHAKTI_NATURAL_REPLY","on").strip().lower()!="off"

# Conservative topic evidence for spoken question, not for classification.
# If a paraphrase is unfamiliar, use the existing safe local fallback.
SERVICE=r"सर्विस|सेवा|संतुष्ट|काम|सुधार|service|repair|work|satisf"
TIMELY=r"समय|टाइम|वक्त|वक़्त|वेळ|on time|in time|timely"
RESOLVED=r"पूर[ाीे]|हल|ठीक|हो (?:गया|गई|गए)|हुआ|हुई|झाल|सॉल्व|सोल्व|काम|fix|resolv|complet|finish|repair|work"
BEHAVIOUR=r"व्यवहार|बात|बर्ताव|तमीज़|तमीज|बोल|वाग|behavio[u]?r|polite|respect|treat|speak|talk|courteous|conduct"
EXTRA=r"अलग|अतिरिक्त|एक्स्ट्रा|ज्यादा|ज़्यादा|जास्त|extra|additional"
PAID=r"पैस[ेाों]|रुपय|रुपए|रक्कम|money|pay|paid|charged|charge|took"
TAKEN=r"लिए|लिये|ली|लिया|देने पड़े|दिए|दिये|दिया|दिली|घेत|दिल[ेी]|pay|paid|took|charged"
WHY=r"क्या हुआ|क्या दिक्कत|क्या परेशानी|क्या समस्या|किस वजह|क्यों|क्यूँ|कैसी दिक्कत|क्या कमी|काय|का झाल|what|why|how"
NEGATIVE_Q=r"नहीं|नही|नाही|ना हुआ|न हुआ|बुरा|खराब|देर से|लेट|\b(?:not|didn.t|wasn.t|weren.t|bad|poor|late|delay)\b"
FORMAL=r"अगले सवाल|अगले प्रश्न|आपका फीडबैक नोट कर लिया|next question|move on to the next|valuable feedback"
CHEER=r"^(?:बहुत बढ़िया|बहुत अच्छा|अच्छा[, ]*बढ़िया|शानदार|great|excellent|wonderful|fantastic|खूप छान)"
PROMISE=r"रिफंड|पैसे वापस|मुआवज़ा|मुआवजा|कार्रवाई (?:होगी|करेंगे|करूँगी)|(?:भेज|कर|दिल|दे) (?:देंगे|दूँगी)|\b(?:refund|compensat\w*|guarantee|will (?:send|resolve|fix|compensate|investigate))\b"
def has(pattern, text):
    return bool(re.search(pattern,text,re.I))

def eligible(flow,line,prior,history):
    if not enabled() or prior==flow.step or flow.done or flow._asking or flow._holding:
        return False
    if flow.step not in ("service","timely","behaviour","reason","extra_charge"):
        return False
    if not isinstance(line,str) or line.count("?")!=1 or not line.endswith("?"):
        return False
    if len(line.split())>24 or has(FORMAL,line) or has(PROMISE,line):
        return False
    # One short reaction, then the one verified question. Reject multi-question
    # prompts and inverted rating polarity (payment question is affirmative).
    q=re.split(r"[।.!…]+",line[:-1])[-1].strip()
    if not q or has(NEGATIVE_Q,q) and flow.step not in ("reason",):
        return False
    if flow.step=="service":
        ok=has(SERVICE,q) and not has(TIMELY+"|"+BEHAVIOUR+"|"+EXTRA,q)
    elif flow.step=="timely":
        ok=has(TIMELY,q) and has(RESOLVED,q) and not has(EXTRA+"|"+BEHAVIOUR,q)
    elif flow.step=="behaviour":
        ok=has(BEHAVIOUR,q) and not has(EXTRA+"|"+TIMELY,q)
    elif flow.step=="extra_charge":
        ok=has(EXTRA,q) and has(PAID,q) and has(TAKEN,q)
    else:
        ok=has(WHY,q) and not has(EXTRA,q)
    if not ok:
        return False
    topic=flow._reason_for if prior=="reason" else prior
    # A complaint must never be greeted with cheerful praise.
    if (getattr(flow.answers,topic,None)=="no" or flow.step=="reason" or getattr(flow,"_sentiment","unknown") in ("negative","mixed")) and has(CHEER,line):
        return False
    # A repeated acknowledgement should fall back rather than be spoken again.
    lead=re.split(r"[।.!…]+",line,1)[0].strip().casefold()
    if lead!=q.casefold() and any(role=="assistant" and re.split(r"[।.!…]+",old,1)[0].strip().casefold()==lead
            for role,old in history):
        return False
    return True

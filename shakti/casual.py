"""Conversation control is distinct from pending survey data."""
from __future__ import annotations
import re
import unicodedata
from . import quality, questions

def norm(text):
    return re.sub(r"[\s,.?!।…]+"," ",unicodedata.normalize("NFC",text).casefold()).strip()
def full(text,pattern):
    return bool(re.fullmatch(unicodedata.normalize("NFC",pattern),norm(text),re.I))

YES=r"(?:हाँ|हां|हा|जी|yes|yeah|yep|haan|han|हो)"
NO=r"(?:नहीं|नही|ना|no|nope|nahi|nahin|नाही)"
POLITE=r"(?:जी|मैडम|मैम|सर|madam|ma'am|sir|ji)"
SHORT_YES=rf"{YES}(?: {POLITE})?"
SHORT_NO=rf"{NO}(?: {POLITE})?(?: {NO})?"
INVITE=r"(?:(?:मैडम|जी|सर) )?(?:कोई और बात कर सकते हैं|कुछ और बात कर सकते हैं|किसी और विषय पर बात कर सकते हैं|दूसरी बात कर सकते हैं|क्या (?:हम|मैं|आपसे) (?:कुछ और|कोई और|दूसरी) बात कर (?:सकते हैं|सकता हूँ|सकता हूं|सकती हूँ)|क्या हम किसी और चीज़ पर बात कर सकते हैं|can (?:we|i) talk about (?:something|anything) else|can i ask (?:a|another) question|may i ask (?:a|another) question|can we chat|koi aur baat kar sakte hain)"
DURATION=r"(?:(?:मैडम|जी|सर) )?(?:मैं कितनी देर तक आपसे बात कर सकत[ाी] (?:हूं|हूँ)|मैं आपसे कितनी देर बात कर सकता हूं|हम कितनी देर बात कर सकते हैं|कितनी देर तक बात कर सकते हैं|आप कितनी देर बात कर सकती हैं|कितनी देर बात हो सकती है|how long can (?:i|we) (?:talk|speak|chat)(?: (?:with|to) you)?|how much time do (?:we|you) have|kitni der baat kar sakte hain)"
COFFEE=r"(?:(?:मैडम|जी|सर) )?(?:क्या हम (?:कॉफी|कॉफ़ी|चाय|coffee|tea) पीने चल सकते हैं|(?:कॉफी|कॉफ़ी|चाय) पीने चलोगी|क्या आप (?:कॉफी|कॉफ़ी|चाय) पीने चलेंगी|can we (?:go for|have|get) (?:a )?(?:coffee|tea)|would you like to (?:have|get) (?:a )?(?:coffee|tea)|coffee pe chalogi)"
CAPITAL=r"(?:भारत की राजधानी क्या है|इंडिया की राजधानी क्या है|भारत की राजधानी कौन सी है|what is (?:the )?capital of india|what is india['’]s capital|bharat ki rajdhani kya hai|india ki rajdhani kya hai|भारताची राजधानी काय आहे)"
FRUSTRATION=r"(?:(?:नहीं|नही|no) )?(?:(?:यार|मैडम|अरे) )?(?:(?:तुम|आप) (?:सही नहीं हो|सही नहीं हैं|गलत हो|गलत हैं|मेरी बात नहीं समझ रही हो|मेरी बात नहीं समझ रही हैं|समझ नहीं रही हो)|(?:तुम्हें|आपको) कुछ नहीं पता|you (?:are not right|aren't right|are wrong|are not listening|aren't listening|don't understand me)|you're wrong)"
DECLINE=r"(?:(?:नहीं|नही|ना|no) )?(?:(?:जी|मैडम|सर|madam|sir) )?(?:मुझे (?:अब )?(?:बात नहीं करनी|फीडबैक नहीं देना|सर्विस पर बात नहीं करनी)|(?:मैं|हम) फीडबैक नहीं देना चाहते|फीडबैक नहीं देना(?: है)?|(?:सर्विस|फीडबैक) (?:पर|के बारे में) बात नहीं (?:कर सकते|करनी|करना)|आगे बात नहीं करनी|मुझे (?:अब )?बात नहीं करना(?: है)?|i (?:do not|don't) want to (?:give feedback|continue|talk)|not interested in (?:feedback|talking)|no more (?:questions|feedback)|let's stop here|मला पुढे बोलायचं नाही)"
PAUSED_DECLINE=rf"(?:{NO})(?: {POLITE})?(?: {NO})? (?:कर सकते|कर सकता|कर सकती|बात कर सकते|बात करनी|बात करना|continue|can talk)(?: हैं| हूं| हूँ)?|(?:नहीं|नही) (?:बात|फीडबैक) नहीं (?:कर सकते|करनी|देना)|no(?: (?:madam|sir))? (?:we|i) (?:can't|cannot|can not) (?:talk|continue)|nahi madam nahi kar sakte"
RESUME=r"(?:(?:हाँ|हां|जी|yes|okay|ok|ठीक है) )?(?:अब (?:आप |तुम )?(?:पूछिए|पूछो|पूछिये|सवाल पूछिए|आगे बढ़ें)|फीडबैक जारी रखिए|सर्विस पर बात करते हैं|go ahead|please continue|resume|let's continue|ab aap puchiye|आता विचारा)"
ACK=r"(?:ठीक है|अच्छा|okay|ok|thanks|thank you|धन्यवाद|ठीक आहे)"

REPLIES={
 "invite":("ज़रूर, बताइए।","Of course, go ahead.","नक्की, सांगा."),
 "duration":("कुछ मिनट बात कर सकते हैं। बताइए।","We can talk for a few minutes. Go ahead.","काही मिनिटं बोलू शकतो. सांगा."),
 "coffee":("कॉफी तो नहीं पी सकती, मैं एआई हूँ। बात ज़रूर कर सकती हूँ।","Coffee is out, I'm an AI. But we can chat.","कॉफी प्यायला येऊ शकत नाही, मी एआय आहे. पण बोलू शकते."),
 "capital":("भारत की राजधानी नई दिल्ली है।","India's capital is New Delhi.","भारताची राजधानी नवी दिल्ली आहे."),
 "frustration":("माफ़ कीजिए। आगे बात करना चाहेंगे?","Sorry about that. Would you like to continue?","माफ करा. पुढे बोलायचं आहे का?"),
 "confirm_resume":("क्या आगे फीडबैक देना चाहेंगे?","Would you like to continue the feedback?","पुढे अभिप्राय द्यायचा आहे का?"),
 "decline":("कोई बात नहीं, आपके समय के लिए धन्यवाद।","No problem. Thank you for your time.","हरकत नाही. वेळ दिल्याबद्दल धन्यवाद."),
}
def line(key,lang):
    return REPLIES[key][{"hi":0,"en":1,"mr":2}[lang]]

def mode(flow):
    return "resume" if flow._resume_pending else "chat" if flow._asking else "survey"

def classify(text,state):
    # Rules only classify full utterances; actual complaint questions and
    # complex mixed answers belong to the existing model path.
    if full(text,DECLINE) or (state in ("chat","resume") and full(text,PAUSED_DECLINE)):return "decline"
    if state=="resume" and full(text,SHORT_NO):return "decline"
    if state=="resume" and full(text,SHORT_YES):return "resume"
    if state in ("chat","resume") and (full(text,RESUME) or full(text,ACK)):return "resume"
    if state=="chat" and full(text,SHORT_NO):return "confirm_resume"
    for label,pattern in (("frustration",FRUSTRATION),("invite",INVITE),("duration",DURATION),("coffee",COFFEE),("capital",CAPITAL)):
        if full(text,pattern):return label
    return None

def apply(flow,text):
    state=mode(flow)
    label=classify(text,state)
    if not label:
        from . import casual_memory
        label=casual_memory.lookup(state,text)
    if not label:return None
    row=quality.active.get()
    if row is not None:row["casual_intent"]=label
    quality.trace("casual_local")
    flow._model_errors=0
    if label=="decline":
        # A refusal to continue NEVER writes a rating and never asks follow-up.
        flow._asking=flow._answered=flow._resume_pending=False
        flow._exit_kind="survey_declined"
        flow.answers.outcome="declined"
        flow.step="done"
        from . import closing
        return ({"hi":"कोई बात नहीं। ","en":"No problem. ","mr":"हरकत नाही. "}[flow.language]+closing.farewell(flow))
    if label=="resume":
        return questions.resume(flow)
    flow._asking=True
    flow._answered=label!="invite"
    flow._resume_pending=label in ("frustration","confirm_resume")
    return line(label,flow.language)

def ask_resume(flow):
    flow._asking=flow._answered=flow._resume_pending=True
    quality.trace("casual_resume_clarify")
    return line("confirm_resume",flow.language)

# When paused, the LLM may resume on a TRUE explicit answer to the pending
# question. Require actual topic evidence; short yes/no and pronoun-only
# answers are unsafe until the survey question is spoken again.
TOPICS={
 "service":r"सर्विस|सेवा|काम|पंप|संतुष्ट|service|repair|work|pump|satisfied",
 "timely":r"समय|टाइम|वक्त|देर|लेट|हल हुआ|हल हुई|समयावर|वेळेवर|on time|late|delay|time pe|samay",
 "behaviour":r"व्यवहार|बर्ताव|अच्छे से बात|रूखा|बदतमी|वागणूक|behavio[u]?r|polite|rude|respectful",
 "extra_charge":r"पैसे|रुपये|रुपए|शुल्क|चार्ज|पेमेंट|extra charge|payment|money|rupees",
 "amount":r"\d|रुपये|रुपए|लाख|हजार|हज़ार|करोड़|rupees|thousand|lakh|crore",
 "referral":r"सलाह|सुझाव|रिकमेंड|recommend|refer|referral",
 "referral_name":r"नाम|name",
 "referral_number":r"नंबर|number|\d",
 "callback_time":r"कॉल|फोन|कल|आज|बजे|दिन|time|tomorrow|later|\d",
 "reason":r"इंजीनियर|काम|पंप|सर्विस|व्यवहार|बात नहीं की|देर|लेट|परेशानी|पैसे|engineer|work|problem|late|rude|service",
}
def explicit_pending(step,text):
    # Only the pending survey topic, never a meta question about doing feedback.
    if not text or text.strip().endswith("?") or full(text,DECLINE) or full(text,PAUSED_DECLINE):
        return False
    if re.search(r"फीडबैक (?:देना|जारी)|सर्विस (?:पर|के बारे में) बात|बात नहीं कर|मुझे काम है|मेरे पास (?:काम|समय|टाइम)|मैं (?:अभी )?(?:व्यस्त|बिजी)|आपसे बात|तुमसे बात|feedback|continue|talk about|क्या (?:आप|हम)|can (?:we|you)|\b(?:i am busy|i.m busy|i have work|i don.t have time)\b",text,re.I):
        return False
    p=TOPICS.get(step)
    return bool(p and re.search(p,text,re.I))

# Strip only invitations to resume a survey appended by a side-question LLM
# reply. Do not strip substantive questions about what the caller asked.
RESUME_TAIL=re.compile(
 r"(?:क्या (?:हम|मैं|आप) (?:अब )?(?:फीडबैक (?:जारी रखें|पर वापस आएं|पर वापस आएँ|देना चाहेंगे)|सर्विस(?: फीडबैक)? पर (?:वापस आएं|वापस आएँ|बात कर सकते हैं)|सर्विस के बारे में बात करें)[ ?।]*|"
 r"(?:can|may|shall|would) (?:we|you|i) (?:continue|resume|return to|go back to) (?:the |your )?(?:feedback|survey|service feedback)[ ?.]*|"
 r"(?:आता|पुन्हा) सेवेबद्दल बोलूया का[ ?.]*?)$",re.I)
def strip_resume(text):
    text=text.strip()
    match=RESUME_TAIL.search(text)
    return text[:match.start()].strip(" ,;") if match else text

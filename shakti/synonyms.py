"""Whole utterances only. Preserve longer answers for contextual interpretation."""
import re
import unicodedata

# goal, meaning, language, alternate expressions
GROUPS=[
("greeting","yes","hi","haan zaroor|haan jarur|bilkul poochiye|bilkul puchiye|ji boliye|haan bolo|haan boliye|haan pucho|haan poochho|haan baat ho sakti hai|abhi free hoon|haan i am free|जी बोलिए|हाँ बोलिए|बिल्कुल पूछिए|जी ज़रूर|हाँ ज़रूर|हाँ बोलो|अभी फ्री हूँ"),
("greeting","yes","en","absolutely|certainly|of course you can|yes absolutely|sure thing|now works for me|i'm available|i am available|i have time|yes i have time|we can speak|yes we can|yes please go ahead|you may proceed|fire away"),
("greeting","no","hi","abhi busy hoon|abhi busy hu|abhi time nahi hai|abhi waqt nahi hai|abhi possible nahi hai|फिलहाल नहीं|अभी टाइम नहीं है|अभी समय नहीं है|अभी बिजी हूँ"),
("greeting","no","en","not right now|not now|i am busy right now|i'm busy right now|this isn't a good time|now is not a good time"),
("service","yes","hi","bahut achha|bahut accha|bahut badhiya|badhiya|badiya|sab badhiya tha|kaam achha tha|service acchi thi|service achhi thi|service badhiya thi|main satisfied hoon|koi problem nahi thi|बहुत बढ़िया|बढ़िया|बहुत अच्छा|काम अच्छा था|सब ठीक था|कोई दिक्कत नहीं थी|सर्विस अच्छी थी"),
("service","no","hi","bekar|bekaar|bilkul nahi|achha nahi tha|service achhi nahi thi|service acchi nahi thi|main satisfied nahi hoon|khush nahi hoon|बेकार|बिल्कुल नहीं|सर्विस अच्छी नहीं थी|खुश नहीं हूँ"),
("service","yes","en","excellent|great|very good|very satisfied|satisfied|i am satisfied|i'm happy with it|i'm satisfied|it was good|it was great|great service|no complaints|no problem|no issues"),
("service","no","en","poor|terrible|very poor|bad service|not good|it was bad|not satisfied|not happy|i am not satisfied|i'm not satisfied|unsatisfied|dissatisfied|not at all"),
("timely","yes","hi","time pe|time par|time pe hua|samay par|waqt par|समय पर|टाइम पर|समय पर हुआ था"),
("timely","yes","en","on time|right on time|yes on time|no delay|it was on time"),
("behaviour","yes","hi","achhe se baat ki|achhe se|अच्छे से|अच्छे से बात की"),
("behaviour","yes","en","very polite|polite|he was polite|very respectful|very professional"),
("extra_charge","no","hi","kuch nahi|koi extra charge nahi|ek rupaya bhi nahi|कुछ नहीं|कुछ भी नहीं|एक रुपया भी नहीं|कोई एक्स्ट्रा चार्ज नहीं"),
("extra_charge","no","en","nothing|nothing extra|no additional charge|not a penny|no extra charges|no extra charge|no charge"),
]

def normalize(text):
    return re.sub(r"[\s.,!।…]+"," ",unicodedata.normalize("NFC",text).casefold().replace("’","'")).strip()

LOOKUP={(goal,normalize(phrase)):(answer,lang) for goal,answer,lang,phrases in GROUPS for phrase in phrases.split("|")}

def match(goal,text):
    return LOOKUP.get((goal,normalize(text)))

STYLE="""Use varied, everyday vocabulary. Avoid repeating the previous assistant opener.
Match the caller's register. Hindi: परेशानी, दिक्कत, समस्या. Hinglish: issue, problem, दिक्कत.
English: 'What happened?', 'What went wrong?', 'What could have gone better?' depending on context.
When a caller gives a reason, acknowledge the specific point rather than asking for it again.
Do not change question polarity, names, dates, amounts, complaint references or commitments.
Consider the whole sentence. 'No complaints' is positive service feedback, 'no extra charge' answers no,
'not bad' is not automatically negative. A bare acknowledgement is not permission to end the call."""

ALTERNATE={
    "service":("क्या आप पंप की सर्विस से संतुष्ट हैं?", "Were you satisfied with the service?", "पंपाच्या सेवेबद्दल तुम्ही समाधानी आहात का?", "आपको service अच्छी लगी?"),
    "timely":("काम समय पर हो गया था?", "Was the issue fixed on time?", "काम वेळेवर झालं का?", "आपका काम टाइम पर हुआ था?"),
    "behaviour":("क्या उन्होंने आपसे ठीक से बात की?", "Were they polite with you?", "ते तुमच्याशी नीट बोलले का?", "उनका behaviour ठीक था?"),
    "reason":("क्या आप बता सकते हैं कि कहाँ परेशानी हुई?", "Could you tell me what went wrong?", "नेमकी काय अडचण आली?", "क्या problem हुई थी?"),
    "extra_charge":("क्या आपसे अलग से कोई पैसे लिए गए?", "Did you pay anything extra?", "तुमच्याकडून जास्तीचे पैसे घेतले का?", "आपसे कोई extra payment ली थी?"),
}
def rephrase(flow,line,history):
    if flow._asking or flow.step not in ALTERNATE or line!=flow.question():
        return line
    previous=next((v for role,v in reversed(history) if role=="assistant"),"")
    if not previous.endswith(line):
        return line
    return ALTERNATE[flow.step][3 if flow.hinglish else {"hi":0,"en":1,"mr":2}[flow.language]]

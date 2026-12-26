"""Conversation style is separate from the speech provider's locale."""
import re
from .speech import hint, requested

MIX = {
    "greeting":"हेलो {customer_name} जी, सुहानी शक्ति पंप्स से। Service पर बात हो सकती है?",
    "thanks_start":"थैंक्स।",
    "service":"आप {person} की service से खुश हैं?",
    "timely":"आपका issue टाइम पर solve हुआ था?",
    "behaviour":"{person} ने आपसे ठीक से बात की थी?",
    "ask_reason":"सॉरी, क्या problem आई थी?",
    "reason_noted":"समझ गई, मैंने ये note कर लिया है।",
    "extra_charge":"क्या {person} ने आपसे extra पैसे लिए थे?",
    "ask_callback_time":"कोई बात नहीं, किस टाइम call करना ठीक रहेगा?",
    "callback_confirmed":"ठीक है, मैंने आपका preferred time नोट कर लिया है।",
    "thanks_end":"Feedback देने के लिए थैंक्स।",
    "not_understood":"सॉरी, एक बार फिर बताएँगे?",
}
def select(flow, mode):
    flow.language="hi" if mode=="hinglish" else mode
    flow.hinglish=mode=="hinglish"

def start_flow(info,mode):
    from .flow import FeedbackFlow
    flow=FeedbackFlow(info)
    select(flow,mode if mode in ("en","hi","mr","hinglish") else "hi")
    return flow

def explicit(text):
    s=" ".join(text.casefold().strip(" ?.।!").split())
    s=re.sub(r"^(?:please |can you |could you |let['’]s |आप )+", "",s)
    s=re.sub(r"^(?:(?:speak|talk|continue|reply|switch)(?: to| in)? )","",s)
    s=re.sub(r" (?:please|प्लीज़)$","",s)
    for code,choice in (("hinglish","hinglish|हिंग्लिश|हिंगलिश|hindi and english|hindi english mix"),("en","english|इंग्लिश|अंग्रेज़ी"),("hi","hindi|हिंदी|हिन्दी"),("mr","marathi|मराठी")):
        if re.fullmatch(r"(?:"+choice+r")(?: में| me| mein|त)?(?: बात करो| बात कीजिए| बोलो| बोलिए| बोला| bolo| boliye| baat karo| baat kijiye| baat kar sakte hain| बात कर सकते हैं)?",s):
            return code
    return requested(text)

def short(text):
    return re.fullmatch(r"(?:yes|no|yep|yeah|nope|ok|okay|sure|thanks|thank you|hmm|[\d :./–-]+)",text.strip(" ,.?!।").lower())

def english_permission(text):
    s=" ".join(re.sub(r"[,!.।]+"," ",text.lower()).split())
    return re.fullmatch(r"(?:(?:yes|yeah|sure|okay|ok|of course) )?(?:go ahead|we can talk(?: now)?|i can talk(?: now)?|i have a minute|now is fine|now is a good time|please go ahead|i am free|i'm free|please ask|that's fine|sure)",s)

def choose(flow,text):
    if short(text):
        return flow.language
    s=text.casefold()
    words=set(re.split(r"[\s,.?!।]+",s))
    base=hint(text,flow.language)
    if base=="mr":
        select(flow,"mr")
        return "mr"
    hindi=words & set("aap mera meri kar hai tha thi theek nahi hain abhi ka ki mujhe kal baad karo yaar sakte सेवा है हैं थी था मुझे मेरी आप अभी बाद अच्छा ठीक आया नहीं करना लेकिन बहुत देर कल".split())
    mixed=words & set("call feedback service time issue engineer problem visit delay late extra charge charges payment satisfied warranty pump solve fixed busy available question questions please happy good working".split())
    if (hindi or base=="hi") and mixed:
        select(flow,"hinglish")
        return "hi"
    if base=="hi" or hindi:
        select(flow,"hinglish" if flow.hinglish else "hi")
        return "hi"
    if base=="en" or words & set("was were could would should did does where what when how why who satisfied delayed arrived".split()):
        select(flow,"en")
        return "en"
    return base

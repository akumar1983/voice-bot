"""Handle the caller's questions separately from feedback data."""
import re
from datetime import date

LINES = {
    "invite": ("हाँ जी, ज़रूर पूछिए। जो मुझे पता होगा, वो मैं आपको बताऊँगी।",
               "Of course, go ahead. I’ll help with what I know.",
               "हो, नक्की विचारा. मला जे माहीत आहे ते मी सांगेन."),
    "pump": ("इसके लिए आप शक्ति पंप्स के कस्टमर केयर से बात कीजिए। वे आपके पंप की सही जानकारी दे पाएँगे।",
             "Please contact Shakti Pumps customer care for that. They can check the details for your pump.",
             "यासाठी शक्ती पंप्सच्या ग्राहक सेवेशी संपर्क करा. ते तुमच्या पंपाबद्दल योग्य माहिती देऊ शकतील."),
    "unknown": ("इसका सही जवाब मुझे अभी नहीं पता।", "I’m not sure about that.", "याचं उत्तर मला नक्की माहीत नाही."),
    "continue": ("अब सर्विस के बारे में बात कर सकते हैं?", "Can we talk about your service now?", "आता सेवेबद्दल बोलूया का?"),
    "wait": ("जी, मैं सुन रही हूँ।", "I’m listening.", "हो, मी ऐकतेय."),
    "pm": ("भारत के प्रधानमंत्री नरेंद्र मोदी हैं।", "India’s Prime Minister is Narendra Modi.", "भारताचे पंतप्रधान नरेंद्र मोदी आहेत."),
}

def say(key,language):
    return LINES[key][{"hi":0,"en":1,"mr":2}[language]]

def local_route(text):
    s=" ".join(text.lower().strip(" ?!।.,").split())
    if re.search(r"मत करो|बंद करो|नहीं पूछ|do not|don't|stop calling|hang up|बाद में कॉल",s):
        return None
    # No product advice. A complaint statement is still useful survey feedback.
    if re.search(r"पंप|पम्प|वारंटी|वॉरंटी|warranty|\bpumps?\b|मोटर|स्पेयर",s) and (
        "?" in text or re.search(r"कैसे|कितन|कब तक|कहाँ|कीमत|क्या है|काय|किती|how |where |what |which |price|kaise|kitn",s)
    ):
        return "pump"
    if re.search(r"मेरे कुछ क्वेश्च|मेरे (?:कुछ |एक )?सवाल|मैं .*पूछ सकता|मैं .*पूछ सकती|पूछूँ|कुछ पूछना|एक बात पूछ|can i ask|may i ask|i have (?:a |some |a few )?questions?|kuch (?:questions?|sawaal|saval)|ek (?:baat|sawal) (?:puch|pooch)|प्रश्न विचारू|मला काही प्रश्न",s) and not re.search(r"कौन|कितन|क्या है|who is|what is|how (?:do|many)",s):
        return "invite"
    # Verified at https://www.pmindia.gov.in/en/ on 2026-12-24. Expire this snapshot.
    if re.fullmatch(r"(?:who is (?:the )?(?:current )?(?:prime minister|pm) of india|who is india['’]s (?:prime minister|pm)|(?:भारत|इंडिया) (?:के|का) (?:वर्तमान )?(?:प्रधानमंत्री|प्रधान मंत्री|पीएम|प्राइम मिनिस्टर) कौन (?:है|हैं)|(?:india|bharat) (?:ka|ke) (?:pm|pradhan mantri|prime minister) (?:kaun|kon) hai[n]?|भारताचे पंतप्रधान कोण आहेत)",s):
        return "pm" if date.today() <= date(2027,1,23) else "unknown"
    return None

def resume(flow):
    flow._resume_pending=False
    flow._answered=False
    flow._asking=False
    return flow.question()

def pause(flow,kind,language):
    flow._resume_pending=False
    flow._answered=kind!="invite"
    flow._asking=True
    flow.language=language
    return say(kind,language)

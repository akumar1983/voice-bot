"""Pronunciation overrides and conservative language hints. Never edit CRM data."""
import json
import os
import re

NAMES={"prakash":"प्रकाश","abhishek":"अभिषेक","rahul":"राहुल","rohan":"रोहन","priya":"प्रिया","kumar":"कुमार"}
try:
    for key,val in json.loads(os.getenv("SHAKTI_NAMES","{}")).items():
        if isinstance(val,str) and re.fullmatch(r"[ऀ-ॿ .-]{1,80}",val) and val.strip():
            NAMES[key.casefold()]=val.strip()
except (ValueError,AttributeError):
    pass

def spoken_name(name,lang):
    if lang=="en":
        return name
    return NAMES.get(name.casefold(),re.sub("[a-zA-Z]+",lambda m:NAMES.get(m[0].lower(),m[0]),name))

def requested(text):
    s=text.lower().strip(" ?.।!")
    for lang,choice in {
        "hi":r"hindi|हिंदी|हिन्दी",
        "mr":r"marathi|मराठी",
        "en":r"english|अंग्रेजी|अंग्रेज़ी|इंग्लिश"
    }.items():
        if re.fullmatch(r"(?:(?:can you |please )?(?:speak |talk |switch to |reply in |speak in )?|कृपया )(?:"+choice+r")(?: में| me| mein|त| मधून|तून)?(?: बोलो| बात करो| बोलिए| बोलिये| बोला| bolo| bola| baat karo| please)?",s):
            return lang

def hint(text,current):
    s=text.lower().strip(" ,.?!।")
    if re.fullmatch(r"(?:ok|okay|hmm|अच्छा|ठीक|ठीक है|जी|जी हाँ|thanks|thank you|[\d :./–-]+)",s):
        return current
    words=set(re.split(r"[\s,.?!।]+",s))
    if words & {"माझी","माझं","मला","आहे","नाही","दिवसांनी","करा","आहेत","मी","mala","aahe","ahe","nantar","maza","majhi"}:
        return "mr"
    if words & {"मुझे","मेरी","है","हैं","दिन","करना","लेना","सकते","बाद","हूँ","mujhe","nahi","baad","sakte","hai","hoon","karo","haan"}:
        return "hi"
    if len(words & {"please","can","could","call","later","back","days","my","you","i","am","the","would","in"})>=2:
        return "en"
    return None

NUM={
    "hi":"शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस",
    "mr":"शून्य एक दोन तीन चार पाच सहा सात आठ नऊ दहा अकरा बारा तेरा चौदा पंधरा सोळा सतरा अठरा एकोणीस वीस",
    "en":"zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty",
}
DAY=r"दिन(?:ों)?|दिवस(?:ांनी|ांनंतर)?|days?|din"
SPAN=rf"(?<![\d./:-])(\d{{1,2}})\s*[-–—]\s*(\d{{1,2}})\s+({DAY})(?![a-zA-Zऀ-ॿ])"

def spoken(text,lang):
    nums=NUM[lang].split()
    def number(m):
        a,b=int(m[1]),int(m[2])
        if not 0<a<b<len(nums):
            return m[0]
        joiner={"en":" to ","hi":" से ","mr":" ते "}[lang]
        if b==a+1 and lang!="en":
            joiner=" "
        unit={"en":"days","mr":"दिवस","hi":"दिन"}[lang]
        if lang=="mr" and m[3].startswith("दिवस"):
            unit=m[3]
        return nums[a]+joiner+nums[b]+" "+unit
    text=re.sub(SPAN,number,text,flags=re.I)
    if lang=="hi":
        text=re.sub(r"आपको तबि?यत खराब है|आपको तबीयत खराब है","आपकी तबीयत ठीक नहीं है",text)
        text=re.sub("माफ़ कीजिएगा, आपकी तबीयत ठीक नहीं है।", "माफ़ कीजिएगा, मैंने आपको परेशान किया।",text)
        text=text.replace("तबियत","तबीयत").replace("ख्याल","ख़याल")
        text=re.sub(r"मैं अभी (?:कॉल|फ़ोन|फोन) नहीं करूँगी[।.]\s*","",text)
        text=text.replace("आपको कब कॉल करना सही रहेगा?", "फिर कब बात करें?")
    if lang!="en":
        text=re.sub(r"[A-Za-z]+",lambda m:NAMES.get(m[0].lower(),m[0]),text)
    return text

def day_preference(text):
    return re.fullmatch(rf"({SPAN})\s*(?:बाद|के बाद|baad|नंतर)?(?: कर लेना| कॉल कर लेना| कर देना| करना| kar lena| फोन करा)?[।.! ]*",text.strip(),re.I)

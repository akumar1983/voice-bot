"""Text-based affect cues for speech selection only, never a survey rating."""
import os,re,unicodedata
from .timing import active

SENTIMENT=("positive","negative","mixed","neutral","unknown")
EMOTION=("pleased","frustrated","concerned","confused","neutral","uncertain")
POS=r"बढ़िया|बढिया|शानदार|बेहतरीन|बहुत (?:अच्छा|अच्छी|अच्छे)|खुश|संतुष्ट|excellent|great service|very good|happy|satisfied|खूप छान"
NEG=r"बदतमी[ज़ज]|वाहियात|नालायक|झगड़|झगड|गुस्सा|गाली|खराब|बेकार|दिक्कत|परेशानी|लेट आए|देर से|काम (?:पूरा|कंप्लीट) नहीं|अच्छ[ेाी] (?:से )?नहीं|नहीं (?:हुआ|हुई|की|था|थी|हो)|ठीक नहीं|rude|angry|terrible|unresolved|not fixed|not satisfied|delay|उशीर|त्रास"
FRUSTRATED=r"कितनी बार|बार बार|बार-बार|पहले (?:ही )?बता|बदतमी[ज़ज]|वाहियात|नालायक|झगड़|झगड|गुस्सा|गाली|बहस|rude|angry|frustrat|how many times|already told"
CONCERN=r"चिंता|डर|परेशानी|अभी भी|काम (?:पूरा|कंप्लीट) नहीं|not fixed|worried|concern|त्रास"
CONFUSED=r"समझ नहीं (?:आया|आई|आ रहा)|पता नहीं|ठीक से तो नहीं कह|confused|not sure|don.t understand"
MIXED=r"लेकिन|मगर|फिर भी|परंतु|हालांकि|\b(?:but|however|although)\b"
REPEAT=r"(?:मैं )?(?:आपको|तुम्हें) कितनी बार बताऊं|कितनी बार बताऊँ|पहले ही बता दिया|(?:i )?already told you|how many times (?:do i|should i) tell"
def norm(t):return re.sub(r"[\s,.।!…]+"," ",unicodedata.normalize("NFC",t).casefold()).strip()
def has(p,s):return bool(re.search(p,s,re.I))
def enabled():return os.getenv("SHAKTI_AFFECT","on").strip().lower()!="off"
def classify(text,step):
    v=norm(text)
    if not v:return ("unknown","uncertain")
    # Negated praise is not positive. Neither is a positive rating inferred
    # from payment denial. Deliberately avoid assigning emotion to bare yes/no.
    positive=has(POS,v)
    negative=has(NEG,v)
    negated_praise=has(r"(?:अच्छ[ाीे]|खुश|संतुष्ट)(?: से)? नहीं|नहीं (?:खुश|संतुष्ट)|not (?:happy|satisfied|good)|नहीं कह सकता",v)
    if negated_praise:positive=False;negative=True
    if has(MIXED,v) and (positive or negative or has(CONFUSED,v)):
        return ("mixed","uncertain")
    if has(r"(?:बदतमी[ज़ज]|गुस्सा|झगड़ाकू|रूड) नहीं (?:था|थे|थी|किया)|(?:not|wasn.t|weren.t) (?:rude|angry)",v):return ("unknown","uncertain")
    if has(FRUSTRATED,v):return ("negative","frustrated")
    if has(CONFUSED,v):return ("unknown","confused")
    if negative:return ("negative","concerned" if has(CONCERN,v) else "uncertain")
    if positive:return ("positive","pleased")
    if step in ("service","timely","behaviour") and re.fullmatch(r"(?:नहीं|नही|no)(?: (?:जी|मैडम|सर|madam|sir))?",v):return ("negative","uncertain")
    if re.fullmatch(r"(?:हाँ|हां|जी|yes|no|नहीं|नही|ठीक है|okay|ok|धन्यवाद|thanks)(?: (?:जी|मैडम|सर))?|[\d₹, ]+",v):return ("neutral","neutral")
    return ("unknown","uncertain")
def record(flow,sentiment,emotion,source):
    if not enabled():return
    flow._sentiment=sentiment
    flow._emotion=emotion
    row=active.get()
    if row is not None:
        row.update(sentiment=sentiment,emotion=emotion,affect_source=source)
def observe(flow,text):
    if enabled():record(flow,*classify(text,flow.step),"text_rules")
def from_model(flow,data,text):
    # Model evidence is optional; require literal current-turn quote and never
    # override a strong text cue. Do not change ratings or infer from acoustics.
    if not enabled() or flow._sentiment not in ("unknown","neutral") or flow._emotion not in ("uncertain","neutral"):return
    s,e,q=data.get("sentiment"),data.get("emotion"),data.get("affect_quote")
    if s not in SENTIMENT or e not in EMOTION or not isinstance(q,str) or not 2<=len(q.strip())<=180:return
    if q.strip().casefold() not in text.casefold():return
    if s=="unknown" and e=="uncertain":return
    # No positive mood from a bare yes/no, money amount or neutral phrase.
    if flow._sentiment=="neutral":return
    record(flow,s,e,"llm_text_evidence")
def note_reaction(label):
    row=active.get()
    if row is not None:row["reaction_mode"]=label
def repeat_frustration(text):
    return bool(re.fullmatch(r"(?:"+REPEAT+r")(?: मैडम| जी)?\??",norm(text),re.I))
def previous_ack(flow):
    return {"hi":"सॉरी, आपने पहले ही बताया था।","en":"Sorry, you already told me.","mr":"माफ करा, तुम्ही आधीच सांगितलं होतं."}[flow.language]

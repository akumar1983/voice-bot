"""Contextual reaction selection. State/ratings are already validated by dialogue.
No classification API, added wait, or survey data mutation.
"""
import os
import re
from . import quality,human_style
from .flow import RATING_QUESTIONS

PRAISE=re.compile(r"बहुत (?:अच्छा|अच्छी|अच्छे|बढ़िया|बढिया)|बढ़िया|शानदार|बेहतरीन|excellent|very good|great service|wonderful|खूप छान|उत्तम",re.I)
NEGATION=re.compile(r"नहीं|नही|नाही|लेकिन|मगर|परंतु|खराब|दिक्कत|परेशानी|\b(?:not|no|but|however|bad|poor)\b",re.I)
SERIOUS=re.compile(r"झगड़ा|झगड़ाकू|झगड़ा|बदतमी[जज़]|रूडली|रूड बिहेव|गाली|धमकी|बेइज्जत|अपमान|मारपीट|rude|argu|abusive|threat|misbehav|shout|गैरवर्तन|उर्मट",re.I)
DELAY=re.compile(r"देर|लेट|इंतज़ार|इंतजार|late|delay|wait|उशीर",re.I)

REACTIONS={
"hi":{
 "praise":("अच्छा, बढ़िया।","ये सुनकर अच्छा लगा।","बहुत अच्छा।"),
 "neutral":("जी, ठीक है।","अच्छा।","समझ गई।"),
 "negative":("माफ़ कीजिए।","ओह, ये तो ठीक नहीं हुआ।","समझ गई।"),
 "complaint":("ओह, ये तो ठीक नहीं हुआ।","ये सुनकर बुरा लगा।","परेशानी के लिए माफ़ कीजिए।"),
 "serious":("ओह, सॉरी। ऐसा नहीं होना चाहिए था।","ये सुनकर बुरा लगा। माफ़ कीजिएगा।","आपकी बात समझ गई, माफ़ कीजिए।"),
 "delay":("आपको इंतज़ार करना पड़ा, माफ़ कीजिए।","देरी के लिए माफ़ कीजिए।","आपकी बात समझ गई।"),
},
"en":{
 "praise":("That's great to hear.","I'm glad to hear that.","Good to know."),
 "neutral":("Okay.","I see.","Alright."),
 "negative":("I'm sorry to hear that.","I understand.","Okay, I'm sorry."),
 "complaint":("I'm sorry that happened.","That doesn't sound right.","I'm sorry for the trouble."),
 "serious":("Oh, I'm sorry. That shouldn't have happened.","I'm sorry you were treated that way.","I understand. That's not okay."),
 "delay":("I'm sorry you had to wait.","I'm sorry about the delay.","I understand."),
},
"mr":{
 "praise":("हे ऐकून बरं वाटलं.","छान.","खूप छान."),
 "neutral":("ठीक आहे.","समजलं.","हो."),
 "negative":("माफ करा.","हे ऐकून वाईट वाटलं.","समजलं."),
 "complaint":("असं व्हायला नको होतं.","तुम्हाला त्रास झाला, माफ करा.","हे ऐकून वाईट वाटलं."),
 "serious":("असं वागायला नको होतं. माफ करा.","हे ऐकून वाईट वाटलं.","तुमचं म्हणणं समजलं, माफ करा."),
 "delay":("तुम्हाला वाट पाहावी लागली, माफ करा.","उशिराबद्दल माफ करा.","समजलं."),
},
}
WHY={
"hi":{"service":"क्या दिक्कत हुई थी?","timely":"देरी किस वजह से हुई थी?","behaviour":"उनके व्यवहार में क्या दिक्कत थी?"},
"en":{"service":"What went wrong?","timely":"What caused the delay?","behaviour":"What did they say or do?"},
"mr":{"service":"काय अडचण आली होती?","timely":"उशीर का झाला?","behaviour":"त्यांच्या वागण्यात काय अडचण आली?"},
}
CLARIFY={
"hi":{"service":"क्या पंप की सर्विस ठीक रही?","timely":"क्या काम समय पर पूरा हुआ था?","behaviour":"क्या इंजीनियर ने आपसे ठीक से बात की थी?"},
"en":{"service":"Were you satisfied with the work?","timely":"Was the problem resolved on time?","behaviour":"Did they treat you well?"},
"mr":{"service":"काम नीट झालं होतं का?","timely":"काम वेळेवर झालं होतं का?","behaviour":"ते तुमच्याशी नीट बोलले का?"},
}

def enabled():
    return human_style.enabled() and os.getenv("SHAKTI_MOOD_REACTIONS","on").lower()!="off"

def reaction(flow,category,history):
    recent=[v.strip() for role,v in history if role=="assistant"]
    # No generic filler repeated after each turn. Never omit an available
    # sincere reaction just because the previous one was also apologetic.
    if category=="neutral" and flow._last_mood=="neutral":
        flow._last_mood=category
        return ""
    options=REACTIONS[flow.language][category]
    used=flow._mood_used
    chosen=next((x for x in options if x not in used and not any(v.startswith(x) for v in recent)), "")
    if chosen:used.add(chosen)
    flow._last_mood=category
    return chosen

def trace(label):
    row=quality.active.get()
    if row is not None:row["reaction_mode"]=label

def combine(flow,category,question,history):
    trace(category)
    return (reaction(flow,category,history)+" "+question).strip()

def complaint_category(topic,text):
    if SERIOUS.search(text):return "serious"
    if topic=="timely" and DELAY.search(text):return "delay"
    return "complaint"

def apply(flow,previous,text,line,history,old_reason_topic,old_reasons,old_ratings,old_unclear,old_errors):
    if not enabled() or flow.done or flow._asking or flow._holding:
        return None
    # Preserve critical management acknowledgement; explicitly state it is
    # being noted FOR review, never that a refund or follow-up is guaranteed.
    if previous=="amount" and flow.step=="referral" and flow.answers.extra_charge=="yes" and flow.answers.extra_charge_amount:
        if not re.search(r"^\s*0+(?:\.0+)?\s*$",str(flow.answers.extra_charge_amount)):
            trace("payment_review")
            # Keep existing management wording in other languages.
            if flow.language=="hi":
                return "मैनेजमेंट की जाँच के लिए रकम नोट की। "+flow.question()
        return None
    # Habitual taking/demand-only/actual payment clarification remains as
    # written by the payment guard; never pre-acknowledge a payment not made.
    if previous=="extra_charge" or previous=="amount":
        if previous=="extra_charge" and flow.step=="amount" and flow.answers.extra_charge=="yes":
            return combine(flow,"neutral",flow.question(),history)
        return None
    # Only actual unclear classification/recovery, not explicit repeats,
    # incomplete fragments, or held/off-topic conversation.
    if previous==flow.step and previous in RATING_QUESTIONS:
        if (flow._unclear>old_unclear or flow._model_errors>old_errors) and getattr(flow.answers,previous)==old_ratings.get(previous):
            trace("clarify")
            return CLARIFY[flow.language][previous]
        return None
    if previous==flow.step:
        return None
    if previous in RATING_QUESTIONS and flow.step=="reason" and getattr(flow.answers,previous)=="no":
        category="negative" if not SERIOUS.search(text) else "serious"
        return combine(flow,category,WHY[flow.language][previous],history)
    if flow.step not in (*RATING_QUESTIONS,"extra_charge"):
        return None
    if previous in RATING_QUESTIONS:
        current=getattr(flow.answers,previous)
        if current=="yes" and old_ratings.get(previous)!=current:
            if NEGATION.search(text) or flow._sentiment in ("mixed","negative"):return None
            category="praise" if (PRAISE.search(text) or flow._emotion=="pleased") and not NEGATION.search(text) else "neutral"
            return combine(flow,category,flow.question(),history)
        if current=="no":
            reason=getattr(flow.answers,previous+"_reason")
            if reason and reason!=old_reasons.get(previous):
                category=complaint_category(previous,reason)
                q=flow.question()
                if previous=="behaviour" and flow.step=="extra_charge" and flow.language=="hi":
                    q="उन्होंने आपसे अलग से पैसे भी लिए थे क्या?"
                return combine(flow,category,q,history)
    if previous=="reason" and old_reason_topic in RATING_QUESTIONS:
        reason=getattr(flow.answers,old_reason_topic+"_reason")
        if reason and reason!=old_reasons.get(old_reason_topic):
            category=complaint_category(old_reason_topic,reason)
            q=flow.question()
            if old_reason_topic=="behaviour" and flow.step=="extra_charge" and flow.language=="hi":
                q="उन्होंने आपसे अलग से पैसे भी लिए थे क्या?"
            return combine(flow,category,q,history)
    return None

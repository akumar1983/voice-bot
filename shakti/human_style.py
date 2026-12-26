"""Spoken survey transitions with no extra model calls or artificial delay."""
import os,re

def enabled():
    return os.getenv("SHAKTI_HUMAN_STYLE","natural").strip().lower()!="off"

def choose(options,history):
    # Prefer a lead that was not spoken recently. No random or shared call state.
    recent=[v.strip() for role,v in history if role=="assistant"]
    return next((x for x in options if not any(v.startswith(x) for v in recent)),"")

# Use explicit, non-invented acknowledgement. The actual survey question stays canonical.
REASON_ACK={
    "hi":("माफ़ कीजिए, आपको परेशानी हुई।","आपकी बात समझ गई।"),
    "en":("I’m sorry you had that experience.","I understand. I’ve noted what you said."),
    "mr":("तुम्हाला त्रास झाला, त्याबद्दल माफ करा.","समजलं. तुमचं म्हणणं नोंदवलं आहे."),
}
def reason_transition(flow,line,history,old_reasons,force=False):
    if not enabled():return line
    q=flow.question()
    # Never replace a specific acknowledgement emitted by existing local logic.
    if not force and not (line==q or line.startswith(("समझ गई। मैंने","समझ गई, मैंने","Thanks for explaining.","समजलं. मी नोंद"))):
        return line
    # Speak to the validated rating, not to unverified details or speculation.
    changed=[k for k,old in zip(("service","timely","behaviour"),old_reasons)
             if getattr(flow.answers,k+"_reason")!=old]
    topic=changed[-1] if changed else None
    specific={
        "hi":{"timely":("देरी के लिए माफ़ कीजिए।","देरी नोट कर ली।"),
              "behaviour":("ये सुनकर बुरा लगा। माफ़ कीजिएगा।","आपकी शिकायत नोट कर ली।")},
        "en":{"timely":("I'm sorry the work wasn't completed on time.","I’ve noted the delay."),
              "behaviour":("I’m sorry you weren't treated well.","I’ve noted your concern about the way you were treated.")},
        "mr":{"timely":("काम वेळेवर झालं नाही, त्याबद्दल माफ करा.","उशिराची नोंद केली आहे."),
              "behaviour":("तुमच्याशी नीट वागलं गेलं नाही, त्याबद्दल वाईट वाटलं.","वागणुकीबद्दल तुमची तक्रार नोंदवली आहे.")}
    }
    options=specific[flow.language].get(topic) if topic and getattr(flow.answers,topic)=="no" else None
    lead=choose(options or REASON_ACK[flow.language],history)
    return (lead+" "+q).strip()

REASON_PROMPTS={
 "hi":{
    "service":"माफ़ कीजिए। क्या दिक्कत हुई थी?",
    "timely":"माफ़ कीजिएगा। देरी किस वजह से हुई थी?",
    "behaviour":"माफ़ कीजिए। उनके व्यवहार में क्या हुआ था?",
 },
 "en":{
    "service":"I’m sorry to hear that. What went wrong?",
    "timely":"I’m sorry about the delay. What happened?",
    "behaviour":"I’m sorry to hear that. What did they say or do?",
 },
 "mr":{
    "service":"माफ करा. नेमकी काय अडचण आली होती?",
    "timely":"उशीर झाला, त्याबद्दल माफ करा. काय झालं होतं?",
    "behaviour":"हे ऐकून वाईट वाटलं. त्यांच्या वागण्यात काय अडचण आली?",
 },
}
# Leads only on canonical transitions. Never modify substantive generated answers.
POSITIVE={
 "hi":{
    "service":("जी, धन्यवाद।", "जी, ठीक है।"),
    "timely":("ये सुनकर अच्छा लगा।","अच्छा, ठीक है।"),
    "behaviour":("अच्छा।","ठीक है।"),
    "extra_charge":("एक और बात।","ठीक है।"),
    "referral":("जी, ठीक है।","अच्छा।"),
    "referral_name":("ज़रूर।","जी।"),
    "referral_number":("जी।","ठीक है।"),
 },
 "en":{
    "service":("Thanks.","Of course."),
    "timely":("Glad to hear that.","Good to know."),
    "behaviour":("Okay.","I see."),
    "extra_charge":("One more thing.","Okay."),
    "referral":("Okay.","I see."),
    "referral_name":("Sure.","Okay."),
    "referral_number":("Thanks.","Okay."),
 },
 "mr":{
    "service":("धन्यवाद.","हो, ठीक आहे."),
    "timely":("हे ऐकून बरं वाटलं.","ठीक आहे."),
    "behaviour":("अच्छा.","ठीक आहे."),
    "extra_charge":("आणखी एक गोष्ट.","ठीक आहे."),
    "referral":("ठीक आहे.","समजलं."),
    "referral_name":("हो, नक्की.","ठीक आहे."),
    "referral_number":("धन्यवाद.","ठीक आहे."),
 },
}
GENERIC={
 "hi":("शुक्रिया।","धन्यवाद।","बहुत बढ़िया।","बहुत धन्यवाद।","बहुत अच्छा।","ये सुनकर अच्छा लगा।",
       "समझ गई।","समझ गई, मैंने आपका फीडबैक नोट कर लिया है।","ठीक है।","अच्छा।","जी।"),
 "en":("Thanks.","Thank you.","Great.","That's great.","I’m glad to hear that.","Okay.","I see."),
 "mr":("धन्यवाद.","ठीक आहे.","समजलं."),
}
def shape(flow,previous,line,history,old_reasons):
    if not enabled() or flow._asking or previous==flow.step or flow.done:return line
    if flow.step=="reason":
        from . import repair
        if line in (flow.question(),repair.line("negative",flow.language)):
            return REASON_PROMPTS[flow.language].get(flow._reason_for,line)
        return line
    current=[getattr(flow.answers,k+"_reason") for k in ("service","timely","behaviour")]
    if current!=old_reasons:
        return reason_transition(flow,line,history,old_reasons)
    if flow.step not in POSITIVE.get(flow.language,{}):return line
    q=flow.question()
    # Guard management and specific acknowledgements: only exact canonical form
    # or a known generic opener plus canonical question may be changed.
    if line!=q and line not in tuple(x+" "+q for x in GENERIC[flow.language]):
        return line
    if previous in ("service","timely","behaviour") and getattr(flow.answers,previous)!="yes":
        return line
    lead=choose(POSITIVE[flow.language][flow.step],history)
    # Avoid "yes, thanks" in front of a question with its own acknowledgement.
    if q.startswith(("ठीक है,","Okay,","ठीक आहे,")):return q
    return (lead+" "+q).strip()


def polish(flow,line,history):
    """A narrow spoken-style pass, never truncate critical details or side answers."""
    if not enabled() or not line or flow._asking:
        return line
    if flow.language=="hi" and flow.info.service_person=="engineer":
        line=re.sub(r"तकनीशियन|टेक्नीशियन|टेक्निशियन", "इंजीनियर",line)
    # The opening already addresses the customer by name + जी; avoid repeating direct addresses.
    from .speech import spoken_name
    for name in {flow.info.customer_name,spoken_name(flow.info.customer_name,flow.language)}:
        if name:
            line=re.sub(r"^"+re.escape(name)+r"(?:(?: जी)?[,।:]+\s*| जी\s+)", "",line,flags=re.I)
    if not flow.done:
        if flow.language=="hi":
            excess=re.match(r"^(?:बहुत अच्छे|बहुत अच्छा|बहुत बढ़िया|बढ़िया)[।.!]\s*",line)
            if excess and "?" in line[excess.end():]:
                lead=choose(("अच्छा।","जी।"),history)
                line=(lead+" "+line[excess.end():]).strip()
        q=flow.question()
        if q and line.endswith(q) and line!=q:
            lead=line[:-len(q)].strip()
            # Strip only exact generic repeated reactions; preserve apology,
            # specific acknowledgements and money/management information.
            if lead in GENERIC.get(flow.language,()):
                if lead in flow._style_seen_leads or any(
                    role=="assistant" and old.strip().startswith(lead) for role,old in history):
                    line=q
                else:
                    flow._style_seen_leads.add(lead)
    return line

"""Handle short conversational turns before asking the model for a survey action."""
import re
from .questions import say

PAUSE = re.compile(r"(?:अभी बैठो|(?:ज़रा |जरा |अभी )?(?:रुकिए|रुकिये|रुको|ठहरिए|ठहरो)|एक (?:मिनट|सेकंड)(?: रुको)?|abhi baitho|(?:ek (?:minute|min|second) )?(?:ruko|rukiye)|ek minute|(?:please )?(?:wait|hold on|one moment|one second|give me a moment)(?: please)?|थोडं थांबा|एक मिनिट)")
READY = re.compile(r"(?:हाँ बोलिए|अब बोलो|अब बोलिए|बोलिए|अब पूछिए|अब पूछो|go ahead|i'm back|please continue|continue|आता बोला|ab bolo)")
FRUSTRATED = re.compile(r"(?:(?:या|यार|अरे) )?(?:तुम|आप) (?:तो )?(?:बहुत )?(?:बेवकूफ|बेवकूफ़|समझ नहीं रह[ेी]) (?:हो|हैं)|you(?:'re| are) (?:so |very )?(?:stupid|not listening)|tum (?:bahut )?bewakoof ho")
TEXT = {
"hold":("जी, मैं रुकती हूँ।","Of course. Take your time.","हो, मी थांबते."),
"repair":("माफ़ कीजिए, मैं आपकी बात ठीक से समझ नहीं पाई। आप बताइए, मैं सुन रही हूँ।","Sorry, I misunderstood you. I’m listening.","माफ करा, मला नीट समजलं नाही. सांगा, मी ऐकतेय."),
"negative":("माफ़ कीजिएगा। क्या दिक्कत हुई थी?","I’m sorry to hear that. What went wrong?","माफ करा. काय अडचण आली होती?"),
}
def line(key,lang):
    return TEXT[key][{"hi":0,"en":1,"mr":2}[lang]]

def control(flow,text):
    words=re.sub(r"[.,!?।…\s]+"," ",text.lower()).strip()
    if PAUSE.fullmatch(words):
        flow._holding=True
        return line("hold",flow.language)
    waiting=flow._holding
    flow._holding=False
    if waiting and READY.fullmatch(words):
        return say("invite",flow.language) if flow._asking else flow.question()
    if FRUSTRATED.fullmatch(words):
        return line("repair",flow.language)
    return None

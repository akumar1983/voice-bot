"""Standalone permission to speak, never a service rating."""
import re
import unicodedata

_YES = r"(?:ha+n|ha+|ji|jee|bilkul|हाँ|हां|जी|बिलकुल|बिल्कुल)"
_TALK = (
    r"(?:(?:abhi |अभी )?(?:baat |बात )?(?:ho|kar|हो|कर) "
    r"(?:sakt[iae]|सकत[ीेा]) (?:hai[n]?|he|है|हैं|हूँ|हो)|"
    r"(?:aap |आप )?(?:puchiye|poochiye|poochhiye|boliye|पूछिए|पूछिये|बोलिए))"
)
_TAIL = r"(?:ya+r|ji|jee|yaar|sir|जी|यार|सर)"
_PERMISSION = re.compile(rf"(?:{_YES} ){{0,2}}{_TALK}(?: {_TAIL})?",re.I)

def permission(text):
    words=re.sub(r"[.,।!…\s]+"," ",unicodedata.normalize("NFC",text)).strip()
    return bool(_PERMISSION.fullmatch(words))

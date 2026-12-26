"""Stage-aware supervised conversation intent memory, local-only, with shadow evaluation.
Live exact matches require manual approval; fuzzy predictions never change a call.
"""
from __future__ import annotations
import argparse
import collections
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from . import intent_memory, casual

MODES={"survey","chat","resume"}
LABELS={"invite","duration","coffee","capital","frustration","confirm_resume","resume","decline","other"}
# Deliberately leave stop/decline to the deterministic control route, not
# learned matches. Learned categories are harmless conversational replies.
LIVE_LABELS={"invite","duration","coffee","capital","frustration","confirm_resume","resume"}
BLOCK=re.compile(r"[\d@]|https?://|\b(?:otp|password|email|address|phone|callback|money|rupees|charge|refund|warranty|pump)\b|"
                r"ओटीपी|पासवर्ड|मोबाइल|फोन नंबर|रुपये|रुपए|पैसे|रिफंड|वारंटी|तबीयत|तबियत|बीमार|बाद में|"
                r"मत करो|बंद करो|डिस्कनेक्ट|लेकिन|मगर|परंतु|\b(?:but|however|unless)\b",re.I)
LIMIT=10000
def path():
    base=Path(os.getenv("CALLS_DIR") or Path(__file__).parent.parent/"data"/"calls")
    return base/"intent_training"/"casual_reviewed.json"
def admissible(mode,text):
    return mode in MODES and isinstance(text,str) and 2<=len(text)<=120 and bool(casual.norm(text)) and not BLOCK.search(text)
def load(p):
    if not p.exists():return {}
    data=json.loads(p.read_text())
    if data.get("version")!=1 or not isinstance(data.get("rows"),list) or len(data["rows"])>LIMIT:raise ValueError("Invalid casual review data")
    out={}
    for row in data["rows"]:
        m,t,l,g=row["mode"],row["text"],row["label"],row["group"]
        if not admissible(m,t) or l not in LABELS or not isinstance(g,str) or len(g)>80:raise ValueError("Invalid casual row")
        key=(m,casual.norm(t))
        if key in out and out[key][0]!=l:raise ValueError("Conflicting labels")
        out[key]=(l,g)
    return out
_cache_key=None
_cache={}
def current():
    global _cache_key,_cache
    p=path()
    try:
        st=p.stat() if p.exists() else None
        key=(str(p),st.st_mtime_ns if st else 0,st.st_size if st else 0)
        if key!=_cache_key:_cache=load(p);_cache_key=key
        return _cache
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return {}
def lookup(mode,text):
    if os.getenv("SHAKTI_CASUAL_MEMORY","exact").lower()!="exact" or not admissible(mode,text):return None
    item=current().get((mode,casual.norm(text)))
    label=item[0] if item else None
    if label=="resume" and mode=="survey":return None
    if label=="confirm_resume" and mode=="survey":return None
    # A geographic question must be specifically about the capital of India.
    # Do not teach arbitrary fact questions into a fixed answer.
    if label=="capital":return None
    return label if label in LIVE_LABELS else None

def teach(mode,text,label,group="manual"):
    if not admissible(mode,text) or label not in LABELS:raise ValueError("Ineligible phrase or label; omit details/PII")
    if label in ("resume","confirm_resume") and mode=="survey":raise ValueError("Resume labels require chat/resume mode")
    p=path();p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (p.parent/"casual.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        rows=load(p);rows[(mode,casual.norm(text))]=(label,group)
        if len(rows)>LIMIT:raise ValueError("Reviewed dataset limit reached")
        fd,tmp=tempfile.mkstemp(prefix=".casual-",dir=p.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump({"version":1,"rows":[{"mode":m,"text":t,"label":l,"group":g} for (m,t),(l,g) in sorted(rows.items())]},f,ensure_ascii=False)
            os.replace(tmp,p)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

def candidates(base):
    # Include incomplete calls (where off-topic handling often failed). Never
    # mine misaligned interrupted transcripts or identity/contact details.
    for file in sorted(base.glob("*.json")):
        try:
            t=json.loads((base/"latency"/file.name).read_text())
            r=json.loads(file.read_text())
            if r.get("call_id")!=t.get("call_id"):continue
            spoken=[x["text"] for x in r["transcript"] if x.get("speaker")=="customer"]
            turns=t["turns"]
            if len(spoken)!=len(turns) or any(
                x.get("flow_trace",{}).get("user_message_count")!=1 or
                x.get("flow_trace",{}).get("restored_previous_snapshot") or
                x.get("gap_ms") is None for x in turns):continue
            group=hashlib.sha256(file.stem.encode()).hexdigest()[:16]
            identities=[str(r.get(k) or "").strip().casefold() for k in ("customer_name","phone_number","referral_name","referral_number","complaint_number")]
            for text,row in zip(spoken,turns):
                trace=row.get("flow_trace",{})
                m=trace.get("conversation_mode_before") or ("chat" if trace.get("asking_before") else "survey")
                if m=="survey" and not trace.get("asking_after") and not casual.classify(text,m):continue
                if row.get("model_requested") is not True:continue
                if not admissible(m,text) or any(v and len(v)>1 and v in text.casefold() for v in identities):continue
                yield m,text,group
        except (OSError,ValueError,TypeError,KeyError,AttributeError):continue

def predict_shadow(mode,text,rows,excluded_group):
    # Nearest reviewed character-gram prototype, not a calibrated confidence
    # score. Leave entire calls out to prevent within-call leakage.
    v=intent_memory.ngrams(casual.norm(text))
    scores=collections.defaultdict(float)
    for (m,t),(label,g) in rows.items():
        if m!=mode or g==excluded_group:continue
        scores[label]=max(scores[label],intent_memory.cosine(v,intent_memory.ngrams(t)))
    ranked=sorted(scores.items(),key=lambda x:x[1],reverse=True)
    if len(ranked)<2 or ranked[0][1]<.85 or ranked[0][1]-ranked[1][1]<.10:return None
    return ranked[0][0]

def status():
    rows=current()
    real={k:v for k,v in rows.items() if v[1]!="manual"}
    groups={g for l,g in real.values()}
    samples=list(sorted(real.items()))[:300]
    accepted=correct=0
    for (m,t),(label,g) in samples:
        pred=predict_shadow(m,t,real,g)
        if pred is not None:accepted+=1;correct+=pred==label
    print(json.dumps({"reviewed_examples":len(rows),"labels":dict(collections.Counter(v[0] for v in rows.values())),
        "historical_call_groups":len(groups),"shadow_leave_one_call_out":{"samples":len(samples),"accepted":accepted,"correct":correct,
        "precision":round(correct/accepted,4) if accepted else None,"coverage":round(accepted/len(samples),4) if samples else None},
        "live_policy":"explicit local rules + reviewed exact safe categories; no fuzzy live routing; refusal always rule-based or guarded Gemini"},ensure_ascii=False))

def review(limit):
    seen=set(current());count=0
    print("Review actual utterance; skip any name, PII, complaint details, mixed or ambiguous wording.")
    print("i invite | d duration | c coffee/chat invitation | f frustration | r resume | a confirm resume | x decline | o other | s skip | q quit")
    for mode,text,group in candidates(path().parent.parent):
        key=(mode,casual.norm(text))
        if key in seen:continue
        seen.add(key)
        if count>=limit:break
        print(f"\nMode: {mode}\nCustomer: {text}")
        a=input("Approve category: ").strip().lower()
        if a=="q":break
        label={"i":"invite","d":"duration","c":"coffee","f":"frustration","r":"resume","a":"confirm_resume","x":"decline","o":"other"}.get(a)
        if label:
            try:teach(mode,text,label,group)
            except ValueError as e:print(e)
        count+=1
    status()

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    r=s.add_parser("review");r.add_argument("--limit",type=int,default=30)
    s.add_parser("status")
    t=s.add_parser("teach");t.add_argument("--mode",choices=sorted(MODES),required=True);t.add_argument("--text",required=True);t.add_argument("--label",choices=sorted(LABELS),required=True)
    args=p.parse_args()
    if args.cmd=="review":review(max(1,min(100,args.limit)))
    elif args.cmd=="teach":teach(args.mode,args.text,args.label);status()
    else:status()
if __name__=="__main__":main()

"""Local, stage-specific supervised intent memory; no provider calls.
Exact reviewed phrases may route live. Similarity is diagnostic only.
"""
from __future__ import annotations
import argparse
import collections
import fcntl
import json
import math
import os
from pathlib import Path
import re
import tempfile
import unicodedata

STEPS={"greeting","service","timely","behaviour","extra_charge","referral","continue_feedback"}
LABELS={"yes","no","llm"}
# Short clear utterances, reviewed from test calls, not inferred from ratings.
SEEDS=[
 ("greeting","हां, हो सकती है मैडम, आगे बताइए।","yes"),
 ("timely","हां, समय पर तो हो गई थी।","yes"),
 ("behaviour","बात तो ठीक से की थी मैडम।","yes"),
 ("behaviour","हां, की थी।","yes"),
 ("extra_charge","हां, लिए थे ना मैडम।","yes"),
 ("extra_charge","हां, लिया था मैडम।","yes"),
 ("referral","नहीं मैडम, मैं वो किसी को सुझाव नहीं देना चाहूंगा।","no"),
]
# Do not learn contact details, money, sensitive controls, or a side question.
# Negation is preserved; a reviewer must reject ambiguity, complaints and mixed intents.
BLOCK=re.compile(r"[?？\d@]|https?://|\b(?:otp|password|phone|email|address|callback|hang up|stop calling|wrong number|unwell|sick)\b|"
 r"तबीयत|तबियत|बीमार|गलत नंबर|मोबाइल|पासवर्ड|ओटीपी|कॉल करो|फोन करो|बाद में|फोन रख|कॉल बंद|डिस्कनेक्ट|परेशान मत|"
 r"मांग|माँग|demand|asked for|\b(?:but|however|although|unless|if)\b|लेकिन|मगर|परंतु",re.I)
MAX_ROWS=20000
_cache_key=None
_cache={}

def normalize(value):
    if not isinstance(value,str):
        return ""
    return re.sub(r"[\s,.!।…]+"," ",unicodedata.normalize("NFC",value).casefold()).strip()

def admissible(step,text):
    return step in STEPS and isinstance(text,str) and 1<=len(text)<=120 and bool(normalize(text)) and not BLOCK.search(text)

def path():
    base=Path(os.getenv("CALLS_DIR") or Path(__file__).parent.parent/"data"/"calls")
    return base/"intent_training"/"reviewed.json"

def load_reviewed(p):
    if not p.exists(): return {}
    data=json.loads(p.read_text(encoding="utf-8"))
    if data.get("version")!=1 or not isinstance(data.get("rows"),list) or len(data["rows"])>MAX_ROWS:
        raise ValueError("Invalid reviewed data")
    result={}
    for row in data["rows"]:
        step, text, label=row["step"],row["text"],row["label"]
        if not admissible(step,text) or label not in LABELS: raise ValueError("Invalid reviewed row")
        k=(step,normalize(text))
        if k in result and result[k]!=label: raise ValueError("Conflicting labels")
        result[k]=label
    return result

def seed_map():
    return {(step,normalize(text)):label for step,text,label in SEEDS if admissible(step,text)}

def current():
    global _cache_key,_cache
    p=path()
    try:
        info=p.stat() if p.exists() else None
        key=(str(p),info.st_mtime_ns if info else None,info.st_size if info else 0)
        if key!=_cache_key:
            _cache={**seed_map(),**load_reviewed(p)}
            _cache_key=key
        return _cache
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        # Malformed training data is fail-closed: do not use stale user labels.
        return {}

def lookup(step,text):
    if os.getenv("SHAKTI_INTENT_MEMORY","exact").lower()!="exact" or not admissible(step,text):
        return None
    match=current().get((step,normalize(text)))
    return match if match in ("yes","no") else None

def teach(step,text,label):
    if not admissible(step,text) or label not in LABELS:
        raise ValueError("Phrase not eligible, or invalid label")
    # No learned greeting denial; it may imply stopping, not callback consent.
    if step=="greeting" and label=="no":
        raise ValueError("Greeting refusal belongs to the existing dialogue")
    p=path()
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (p.parent/"review.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        rows=load_reviewed(p)
        rows[(step,normalize(text))]=label
        if len(rows)>MAX_ROWS: raise ValueError("Reviewed dataset limit reached")
        fd,tmp=tempfile.mkstemp(prefix=".review-",dir=p.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump({"version":1,"rows":[{"step":s,"text":t,"label":l} for (s,t),l in sorted(rows.items())]},f,ensure_ascii=False)
            os.replace(tmp,p)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)

def candidates(base):
    """Use saved historical records only when transcript and trace align exactly."""
    for file in sorted(base.glob("*.json"),key=lambda p:p.name):
        sidecar=base/"latency"/file.name
        if not sidecar.is_file(): continue
        try:
            record=json.loads(file.read_text(encoding="utf-8"))
            timing=json.loads(sidecar.read_text(encoding="utf-8"))
            if record.get("outcome")!="completed" or record.get("call_id")!=timing.get("call_id"):continue
            # Include all actual customer messages; no uncertain zip after an interruption.
            spoken=[t["text"] for t in record["transcript"] if t.get("speaker")=="customer"]
            turns=timing["turns"]
            if len(spoken)!=len(turns) or any(
                r.get("gap_ms") is None or r.get("flow_trace",{}).get("user_message_count")!=1 or
                r.get("flow_trace",{}).get("restored_previous_snapshot") for r in turns
            ):continue
            for utterance,r in zip(spoken,turns):
                tr=r["flow_trace"]; step=tr.get("step_before")
                if not r.get("model_requested") or tr.get("asking_before") or tr.get("asking_after") or tr.get("holding_before") or tr.get("holding_after"):
                    continue
                if not admissible(step,utterance):continue
                # Suggestion is never approval. A reviewer must interpret the actual phrase.
                hint=tr.get("ratings_after",{}).get(step) or "unknown"
                if step=="extra_charge": hint=record.get("extra_charge","unknown")
                yield step,utterance,hint
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            continue

def ngrams(text):
    s=" "+text+" "
    return collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(max(0,len(s)-n+1)))

def cosine(a,b):
    denom=math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values()))
    return sum(v*b.get(k,0) for k,v in a.items())/denom if denom else 0

def predict_shadow(step,text,rows,exclude=None):
    if not admissible(step,text):return None
    v=ngrams(normalize(text))
    scores=collections.defaultdict(float)
    for key,label in rows.items():
        if key==exclude or key[0]!=step:continue
        scores[label]=max(scores[label],cosine(v,ngrams(key[1])))
    ranked=sorted(scores.items(),key=lambda pair:pair[1],reverse=True)
    if len(ranked)<2:return None
    label,score=ranked[0]
    # A similarity score is not a calibrated probability. Never used for live decisions.
    if score<.85 or score-ranked[1][1]<.10:return None
    return label

def status():
    rows=current()
    totals=collections.Counter(rows.values())
    # Bound diagnostic cost as the reviewed set grows. Prefer reproducible,
    # reproducible sample of the reviewed rows; live exact lookup still uses all rows.
    import random
    keys=list(sorted(rows))
    random.Random(2026).shuffle(keys)
    evaluation={key:rows[key] for key in keys[:400]}
    attempts=correct=0
    for key,label in evaluation.items():
        pred=predict_shadow(*key,evaluation,exclude=key)
        if pred is not None:
            attempts+=1
            correct+=pred==label
    print(json.dumps({"reviewed_examples":len(rows),"labels":dict(totals),"shadow_leave_one_phrase_out":{
        "samples":len(evaluation),"accepted":attempts,"correct":correct,
        "precision":round(correct/attempts,4) if attempts else None},"live_policy":"exact reviewed matches only"},ensure_ascii=False))

def review(limit):
    seen=set(current())
    count=0
    for step,text,hint in candidates(path().parent.parent):
        key=(step,normalize(text))
        if key in seen:continue
        seen.add(key)
        if count>=limit:break
        print(f"\nStage: {step} | prior bot label (unverified): {hint}\nCustomer: {text}")
        answer=input("Approve simple [y]es / [n]o / [l]lm (complex/unsafe) / [s]kip / [q]uit: ").strip().lower()
        if answer=="q":break
        label={"y":"yes","n":"no","l":"llm"}.get(answer)
        if label:
            try:teach(step,text,label)
            except ValueError as e:print(e)
        count+=1
    status()

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("review");p.add_argument("--limit",type=int,default=30)
    p=sub.add_parser("teach");p.add_argument("--step",required=True);p.add_argument("--text",required=True);p.add_argument("--label",choices=sorted(LABELS),required=True)
    sub.add_parser("status")
    args=parser.parse_args()
    if args.command=="review":review(max(1,min(args.limit,200)))
    elif args.command=="teach":
        teach(args.step,args.text,args.label);status()
    else:status()
if __name__=="__main__":main()

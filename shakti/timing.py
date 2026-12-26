"""Per-turn timing. No audio, prompts or transcripts are logged."""
import time, json, logging
from contextvars import ContextVar
from math import ceil
active=ContextVar("shakti_turn",default=None)
log=logging.getLogger("shakti.timing")

def mark(name):
    item=active.get()
    if item is not None:
        item.setdefault(name,time.monotonic())

def delta(a,b):
    return round((b-a)*1000) if a is not None and b is not None else None

def stats(values):
    s=sorted(values)
    return {"n":len(s),**{f"p{p}":s[ceil(len(s)*p/100)-1] for p in (50,95,99)}} if s else {"n":0}

class Timing:
    def __init__(self):
        self.rows=[]
        self.current=None
        self.end=None
        self.final=None

    def begin(self,msg):
        metrics=getattr(msg,"metrics",{}) or {}
        row={"turn":len(self.rows)+1,"start":time.monotonic(),"end":self.end,"final":self.final}
        self.end=self.final=None
        for source,target in (("transcription_delay","stt_ms"),("end_of_turn_delay","endpoint_ms")):
            if metrics.get(source) is not None:
                row[target]=round(metrics[source]*1000)
        self.rows.append(row)
        self.current=row
        return row

    def report(self,r):
        out={"turn":r["turn"],"model_requested":"llm" in r,
             "stt_ms":r.get("stt_ms"),"endpoint_ms":r.get("endpoint_ms"),
             "final_event_ms":delta(r.get("end"),r.get("final")),
             "ttft_ms":delta(r.get("llm"),r.get("token")),
             "model_ms":delta(r.get("llm"),r.get("complete")),
             "reply_ms":delta(r.get("start"),r.get("ready")),
             "tts_first_ms":delta(r.get("tts"),r.get("frame")),
             "gap_ms":r.get("gap_ms")}
        return {k:v for k,v in out.items() if v is not None}

    def speaking(self,at):
        r=self.current
        if r is None or "frame" not in r:
            return
        self.current=None
        gap=delta(r.get("end"),at)
        if gap is not None and gap>=0:
            r["gap_ms"]=gap
        log.info("V38_TURN %s",json.dumps(self.report(r),separators=(",",":")))

    def summary(self):
        rows=[self.report(r) for r in self.rows]
        result={key:stats([r[key] for r in rows if key in r]) for key in
                ("gap_ms","stt_ms","endpoint_ms","ttft_ms","model_ms","reply_ms","tts_first_ms")}
        log.info("V38_SUMMARY %s",json.dumps(result,separators=(",",":")))
        return result

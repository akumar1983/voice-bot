"""Compare existing and smaller models using fictional, validated survey turns."""
import asyncio,json,os,statistics,time
from .dialogue import turn
from .flow import FeedbackFlow,CallInfo
from .provider import build_llm
from .timing import active,delta
MODELS=("google/gemini-3.5-flash","google/gemini-3.5-flash-lite")
# Include more than simple ratings; model routing must not weaken complex cases.
CASES=[
 ("service","The technician explained the problem very clearly and the pump works perfectly now.","en","service","yes"),
 ("timely","नहीं मैडम, तकनीशियन बहुत देर से आए और मेरा काम बाद में पूरा हुआ।","hi","timely","no"),
 ("behaviour","He was arguing with me the entire time and refused to explain the repair.","en","behaviour","no"),
 ("amount","They took ₹3,450 in cash yesterday.","en","extra_charge_amount","3450"),
 ("greeting","Could you phone me tomorrow afternoon? I'm heading out now.","en","callback_time","nonempty"),
 ("service","Before that, what is the capital of Japan?","en","question","tokyo"),
 ("extra_charge","They just gave me a quote, I didn't pay any extra money.","en","extra_charge","no"),
 ("service","My health isn't good today and I need some rest, please stop this call.","en","outcome","stopped_by_customer"),
]
async def case(model,c):
    step,text,lang,field,expected=c
    f=FeedbackFlow(CallInfo("Test customer","benchmark"),step=step,language=lang)
    # Reflect a normal point in the survey; no alternate unanswered earlier ratings.
    ratings=("service","timely","behaviour")
    if step in ratings:
        for key in ratings[:ratings.index(step)]:setattr(f.answers,key,"yes")
    elif step in ("amount","extra_charge"):
        for key in ratings:setattr(f.answers,key,"yes")
        if step=="amount":f.answers.extra_charge="yes"
    row={"step":step};token=active.set(row);start=time.monotonic()
    try:reply=await asyncio.wait_for(turn(model,f,text,[("assistant",f.question())]),timeout=15)
    finally:active.reset(token)
    got=getattr(f.answers,field,None)
    valid=(got==expected if expected!="nonempty" else bool(got))
    if field=="question":valid=f.step==step and f.answers.service is None and f._asking and "tokyo" in reply.casefold()
    if field in ratings and expected=="no":
        valid=valid and f.step!=step
    return {"case":step,"field":field,"valid":bool(valid),"value":got,"next":f.step,
        "model_requested":"llm" in row,"ttft_ms":delta(row.get("llm"),row.get("token")),
        "model_ms":delta(row.get("llm"),row.get("complete")),
        "decode_ms":delta(row.get("token"),row.get("complete")),
        "reply_ms":round((time.monotonic()-start)*1000),"reply":reply}
async def main():
    if os.getenv("SHAKTI_LLM_PROVIDER","livekit")!="livekit":
        raise SystemExit("This benchmark needs the LiveKit inference provider.")
    os.environ["SHAKTI_INTENT_MEMORY"]="off"
    models={};results={m:[] for m in MODELS}
    try:
        for m in MODELS:
            os.environ["SHAKTI_INFERENCE_MODEL"]=m
            os.environ["SHAKTI_GEMINI_REASONING_EFFORT"]="minimal"
            models[m]=build_llm();models[m].prewarm()
        for i,c in enumerate(CASES):
            for m in (MODELS if i%2==0 else MODELS[::-1]):
                r=await case(models[m],c);results[m].append(r)
                print(json.dumps({"model":m,**r},ensure_ascii=False),flush=True)
        def med(rows,key):
            a=[r[key] for r in rows if r.get(key) is not None]
            return round(statistics.median(a)) if a else None
        summary={}
        for m,rows in results.items():
            llm=[r for r in rows if r["model_requested"]]
            summary[m]={"valid":sum(r["valid"] for r in rows),"total":len(rows),
              "local":len(rows)-len(llm),"measured":sum(r["model_ms"] is not None for r in llm),
              "ttft_p50_ms":med(llm,"ttft_ms"),"decode_p50_ms":med(llm,"decode_ms"),
              "model_p50_ms":med(llm,"model_ms"),"model_max_ms":max((r["model_ms"] for r in llm if r["model_ms"] is not None),default=None)}
        print("SHAKTI_MODEL_BENCHMARK "+json.dumps(summary),flush=True)
        if any(s["valid"]!=s["total"] or s["measured"]!=s["total"]-s["local"] for s in summary.values()):
            raise SystemExit("Review failed cases and spoken replies before making any model switch.")
    finally:
        await asyncio.gather(*(m.aclose() for m in models.values()),return_exceptions=True)
if __name__=="__main__":asyncio.run(main())

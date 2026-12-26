"""Compare default vs minimal Gemini reasoning with fictional survey turns."""
import asyncio
import json
import os
import statistics
import time
from .provider import build_llm
from .dialogue import turn
from .flow import CallInfo, FeedbackFlow
from .timing import active, delta

# Preserve the currently deployed dialogue, validation and structured schema.
CASES = (
    ("service", "The engineer repaired the pump and everything works perfectly now.", "service", "yes"),
    ("timely", "नहीं, इंजीनियर देर से आए थे और काम बाद में पूरा हुआ।", "timely", "no"),
    ("behaviour", "The engineer was very polite and explained everything clearly.", "behaviour", "yes"),
)

async def run_case(model, case):
    step, utterance, field, expected = case
    flow=FeedbackFlow(CallInfo("Test customer","benchmark"),step=step,language="hi" if step=="timely" else "en")
    row={"step":step}
    token=active.set(row)
    begin=time.monotonic()
    try:
        reply=await asyncio.wait_for(turn(model,flow,utterance,[("assistant",flow.question())]),timeout=15)
    finally:
        active.reset(token)
    return {
        "case":step, "model_requested":"llm" in row,
        "ttft_ms":delta(row.get("llm"),row.get("token")),
        "model_ms":delta(row.get("llm"),row.get("complete")),
        "reply_ms":round((time.monotonic()-begin)*1000),
        "next":flow.step,
        "rating":getattr(flow.answers,field),
        "valid_rating":getattr(flow.answers,field)==expected and flow.step!=step and bool(reply),
        "reply":reply,
    }

async def main():
    if os.getenv("SHAKTI_LLM_PROVIDER","livekit")!="livekit" or os.getenv("SHAKTI_INFERENCE_MODEL")!="google/gemini-3.5-flash":
        raise SystemExit("Benchmark requires SHAKTI_LLM_PROVIDER=livekit and SHAKTI_INFERENCE_MODEL=google/gemini-3.5-flash.")
    modes=("default","minimal")
    models={}
    results={mode:[] for mode in modes}
    try:
        for mode in modes:
            os.environ["SHAKTI_GEMINI_REASONING_EFFORT"]=mode
            models[mode]=build_llm()
            models[mode].prewarm()
        # Alternate the order and repeat each case twice.
        for cycle in range(2):
            for case in CASES:
                for mode in (modes if cycle==0 else modes[::-1]):
                    row=await run_case(models[mode],case)
                    results[mode].append(row)
                    print(json.dumps({"mode":mode,"cycle":cycle+1,**row},ensure_ascii=False),flush=True)
        summaries={}
        for mode,rows in results.items():
            measured=[r for r in rows if r["model_requested"] and r["model_ms"] is not None]
            summaries[mode]={
                "valid":sum(r["valid_rating"] for r in rows),
                "total":len(rows),
                "measured_llm":len(measured),
                "median_model_ms":round(statistics.median(r["model_ms"] for r in measured)) if measured else None,
                "median_ttft_ms":round(statistics.median(r["ttft_ms"] for r in measured if r["ttft_ms"] is not None)) if any(r["ttft_ms"] is not None for r in measured) else None,
            }
        print("SHAKTI_LLM_BENCHMARK",json.dumps(summaries),flush=True)
        if any(s["valid"] != s["total"] or s["measured_llm"] != s["total"] for s in summaries.values()):
            raise SystemExit("At least one case failed or used no measurable LLM reply. Review output before deployment.")
    finally:
        await asyncio.gather(*(m.aclose() for m in models.values()),return_exceptions=True)

if __name__=="__main__":
    asyncio.run(main())

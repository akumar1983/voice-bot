"""Test the configured structured turn with fictional data before switching workers."""
import asyncio,json,os
from .provider import build_llm
from .structured import ask_llm
from .dialogue import SYSTEM
async def main():
    model=build_llm()
    try:
        ctx={"language":"en","reply_language":"en","style":"en","goal":"service","worker":"engineer","ratings":{"service":None,"timely":None,"behaviour":None}}
        raw=await asyncio.wait_for(ask_llm(model,SYSTEM+"\n"+json.dumps(ctx),
            "The engineer did a great job and I am very satisfied.",
            [("assistant","Were you happy with the engineer’s work?")]),20)
        data=json.loads(raw)
        if data.get("intent")!="yes" or data.get("next") not in ("timely","behaviour") or not data.get("reply"):
            raise RuntimeError("Unexpected survey action during preflight")
        print("V3.7 structured turn OK",os.getenv("SHAKTI_LLM_PROVIDER","livekit"))
    finally:
        await model.aclose()
if __name__=="__main__":
    asyncio.run(main())

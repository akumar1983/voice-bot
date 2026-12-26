"""Interactive text test using the configured model and fictional data only."""

import asyncio
import sys
from shakti.language import start_flow
import logging
from agent import build_llm
from shakti.dialogue import turn
from shakti.flow import FeedbackFlow, CallInfo


async def main():
    model = build_llm()
    try:
        flow = start_flow(CallInfo("Prakash", "6512"), sys.argv[1] if len(sys.argv)>1 else "hi")
        history = [("assistant", flow.start())]
        print(history[0][1])
        while not flow.done:
            try:
                user = await asyncio.to_thread(input, "You > ")
            except EOFError:
                break
            if not user.strip():
                break
            line = await turn(model, flow, user, history[-20:])
            history.extend([("user", user), ("assistant", line)])
            print("Suhani >", line)
        print("Outcome", flow.answers.outcome)
    finally:
        await model.aclose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

"""Checks that the Sarvam key works for voice, speech recognition and understanding.

    python -m shakti.check
"""

import asyncio
import logging
import sys

import aiohttp
from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import stt

from .nlu import ask_llm

SENTENCE = "नमस्ते, मैं शक्ति पंप्स से कॉल कर रही हूँ।"


async def main() -> bool:
    from agent import build_llm, build_stt, build_tts

    passed = True

    async def run(name: str, work) -> object:
        nonlocal passed
        try:
            result = await asyncio.wait_for(work, 30)
            print(f"      {name}: OK")
            return result
        except Exception as error:
            passed = False
            print(f"      {name}: FAILED ({type(error).__name__}: {str(error)[:200]})")
            return None

    async with aiohttp.ClientSession(trust_env=True) as http:

        async def speak() -> rtc.AudioFrame:
            async with build_tts(http).synthesize(SENTENCE) as stream:
                return await stream.collect()

        async def listen(audio: rtc.AudioFrame) -> None:
            async with build_stt(http).stream() as stream:
                stream.push_frame(audio)
                silence = bytes(audio.sample_rate * 2 * 2)
                stream.push_frame(rtc.AudioFrame(silence, audio.sample_rate, 1, len(silence) // 2))
                stream.end_input()
                async for event in stream:
                    if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT:
                        return
            raise RuntimeError("nothing was recognised")

        async def think() -> None:
            if not await ask_llm(build_llm(), "Reply with one word.", "Say yes."):
                raise RuntimeError("empty reply")

        audio = await run("Sarvam voice", speak())
        if audio:
            await run("Sarvam speech recognition", listen(audio))
        await run("Configured language model", think())
    return passed


if __name__ == "__main__":
    load_dotenv()
    logging.disable(logging.CRITICAL)  # one clear line per check is enough
    sys.exit(0 if asyncio.run(main()) else 1)

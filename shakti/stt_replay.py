"""Replay only the caller channel of supplied short WAV clips to Gemini STT."""
import argparse,asyncio,json,os,time,wave
from pathlib import Path
from livekit import rtc
from livekit.agents import stt
from agent import build_stt
MODELS=("gemini-transcribe-live-1","gemini-3.5-transcribe-live")

def wav_pcm(path):
    with wave.open(str(path),"rb") as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000):
            raise ValueError("Expected mono 16kHz signed 16-bit WAV")
        return w.readframes(w.getnframes())

async def run_clip(model,path):
    os.environ["SHAKTI_STT_PROVIDER"]="gemini"
    os.environ["SHAKTI_GEMINI_STT_MODEL"]=model
    engine=build_stt()
    finals=[]
    begin=time.monotonic()
    async def events(stream):
        async for e in stream:
            if e.type==stt.SpeechEventType.FINAL_TRANSCRIPT and e.alternatives:
                line=e.alternatives[0].text
                if line:finals.append({"at_ms":round((time.monotonic()-begin)*1000),"text":line})
    try:
        async with engine.stream() as stream:
            task=asyncio.create_task(events(stream))
            try:
                pcm=wav_pcm(path)+b"\x00"*(16000*2*2)
                for i in range(0,len(pcm),640):
                    chunk=pcm[i:i+640].ljust(640,b"\x00")
                    stream.push_frame(rtc.AudioFrame(data=chunk,sample_rate=16000,num_channels=1,samples_per_channel=320))
                    await asyncio.sleep(.02)
                stream.end_input()
                try:await asyncio.wait_for(task,8)
                except asyncio.TimeoutError:pass
            finally:
                if not task.done():task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    finally:
        await engine.aclose()
    return {"model":model,"clip":path.name,"finals":finals,"transcript":" ".join(f["text"] for f in finals)}

async def main(folder):
    clips=sorted(folder.glob("*.wav"))
    if not clips:raise SystemExit("No mono WAV clips found")
    for clip in clips:
        for model in MODELS:
            try:print(json.dumps(await run_clip(model,clip),ensure_ascii=False),flush=True)
            except Exception as exc:print(json.dumps({"model":model,"clip":clip.name,"error":type(exc).__name__},ensure_ascii=False),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    asyncio.run(main(p.parse_args().folder))

import os
import logging
from livekit.agents import inference
from livekit.plugins import openai, sarvam

def build_llm():
    provider=os.getenv("SHAKTI_LLM_PROVIDER","livekit").strip().lower()
    if provider=="livekit":
        key=os.getenv("SHAKTI_CLOUD_KEY","").strip()
        secret=os.getenv("SHAKTI_CLOUD_SECRET","").strip()
        if not key or not secret:
            raise RuntimeError("Set SHAKTI_CLOUD_KEY and SHAKTI_CLOUD_SECRET from your LiveKit Cloud project.")
        if key==os.getenv("LIVEKIT_API_KEY") or secret==os.getenv("LIVEKIT_API_SECRET"):
            raise RuntimeError("Use separate LiveKit Cloud credentials, not your self-hosted room credentials.")
        model=os.getenv("SHAKTI_INFERENCE_MODEL","").strip() or "openai/gpt-5.4-mini"
        # SHAKTI_GEMINI_REASONING_V1: explicit opt-in for this tested model.
        options={}
        if model in ("google/gemini-3.5-flash","google/gemini-3.5-flash-lite"):
            effort=os.getenv("SHAKTI_GEMINI_REASONING_EFFORT","default").strip().lower()
            if effort not in ("default","minimal","low","medium","high"):
                raise ValueError("Invalid SHAKTI_GEMINI_REASONING_EFFORT")
            if effort != "default":
                options["reasoning_effort"]=effort
            logging.getLogger("shakti.provider").info("Shakti Gemini reasoning effort=%s",effort)
        backend=inference.LLM(model=model,api_key=key,api_secret=secret,extra_kwargs=options)
    elif provider=="openai":
        key=os.getenv("OPENAI_API_KEY","").strip()
        if not key:
            raise RuntimeError("Set OPENAI_API_KEY in .env or select SHAKTI_LLM_PROVIDER=sarvam")
        model=os.getenv("OPENAI_MODEL") or "gpt-5.4-mini"
        backend=openai.LLM(model=model,api_key=key,base_url="https://api.openai.com/v1",store=False,extra_body={"store":False},reasoning_effort="none")
    elif provider=="sarvam":
        model=os.getenv("SARVAM_LLM_MODEL") or "sarvam-105b-conversations"
        backend=sarvam.LLM(model=model,temperature=0.1)
    else:
        raise ValueError("SHAKTI_LLM_PROVIDER must be livekit, openai or sarvam")
    logging.getLogger("shakti.provider").info("V3.7 provider=%s model=%s",provider,model)
    return backend

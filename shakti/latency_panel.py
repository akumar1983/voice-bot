"""Local-only timing sidecars, separate from survey/CRM call records."""
from __future__ import annotations
import json
import math
import os
import re
import tempfile
from pathlib import Path
from statistics import mean

METRICS = (
    "gap_ms", "stt_ms", "final_event_ms", "endpoint_ms", "ttft_ms",
    "model_ms", "reply_ms", "tts_first_ms",
)

def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0

def _stats(values):
    values = sorted(values)
    if not values:
        return {"n": 0}
    return {"n": len(values), "mean": round(mean(values)),
            "p50": values[math.ceil(len(values)*.50)-1],
            "p95": values[math.ceil(len(values)*.95)-1],
            "max": values[-1]}

def _dir(base):
    return Path(base) / "latency"

def _path(base, call_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", call_id):
        raise ValueError("invalid call ID")
    return _dir(base) / (call_id + ".json")

def save_latency(base, call_id, timer, started_at, ended_at, provider):
    path = _path(base, call_id)
    rows = []
    for raw in timer.rows:
        row = timer.report(raw)
        clean = {"turn": len(rows)+1, "model_requested": bool(row.get("model_requested"))}
        for key in METRICS:
            if _number(row.get(key)):
                clean[key] = round(row[key])
        # SHAKTI_CALL_DEBUG_EXPORT_V1: bounded state metadata, no extra audio/text.
        trace = {}
        states = {"greeting","service","timely","behaviour","reason","continue_feedback",
                  "extra_charge","amount","referral","referral_name","referral_number",
                  "callback_time","done"}
        for source,target in (("step","step_before"),("step_after","step_after")):
            if raw.get(source) in states:
                trace[target] = raw[source]
        for key in ("restored_previous_snapshot","asking_before","asking_after",
                    "holding_before","holding_after","next_question_guard"):
            if type(raw.get(key)) is bool:
                trace[key]=raw[key]
        for k in ("conversation_mode_before","conversation_mode_after"):
            if raw.get(k) in ("survey","chat","resume"):
                trace[k]=raw[k]
        if raw.get("casual_intent") in ("invite","duration","coffee","capital","frustration","confirm_resume","resume","decline"):
            trace["casual_intent"]=raw["casual_intent"]
        if raw.get("sentiment") in ("positive","negative","mixed","neutral","unknown"):
            trace["sentiment"]=raw["sentiment"]
        if raw.get("emotion") in ("pleased","frustrated","concerned","confused","neutral","uncertain"):
            trace["emotion"]=raw["emotion"]
        if raw.get("affect_source") in ("text_rules","llm_text_evidence"):
            trace["affect_source"]=raw["affect_source"]
        if raw.get("referral_skipped") is True:trace["referral_skipped"]=True
        if raw.get("spoken_source") in ("llm_natural","existing_path","llm_led","led_fallback","llm_preview","preview_stop","preview_error","preview_guard"):
            trace["spoken_source"]=raw["spoken_source"]
        if raw.get("spoken_source") in ("llm_preview","preview_stop","preview_error","preview_guard"):
            for k in ("preview_model_reply","preview_spoken_reply"):
                if isinstance(raw.get(k),str):trace[k]=raw[k][:2000]
            if type(raw.get("preview_end_call")) is bool:trace["preview_end_call"]=raw["preview_end_call"]
            if isinstance(raw.get("preview_guard"),str):trace["preview_guard"]=raw["preview_guard"][:60]
        if raw.get("led_action") in ("answer","context","clarify","resume","callback","end"):
            trace["led_action"]=raw["led_action"]
        if raw.get("led_goal") in states|{"context"}:trace["led_goal"]=raw["led_goal"]
        if isinstance(raw.get("led_guard"),str):trace["led_guard"]=raw["led_guard"][:60]
        if raw.get("led_payment_observed") is True:trace["led_payment_observed"]=True
        if isinstance(raw.get("led_observations"),list):
            trace["led_observations"]=[x for x in raw["led_observations"] if x in ("service","timely","behaviour")]
        if raw.get("reaction_mode") in ("praise","neutral","negative","complaint","serious","delay","payment_review","clarify","repair_apology"):
            trace["reaction_mode"]=raw["reaction_mode"]
        if raw.get("prior_behaviour_reused") is True:
            trace["prior_behaviour_reused"]=True
        if type(raw.get("user_message_count")) is int:
            trace["user_message_count"]=raw["user_message_count"]
        ratings=raw.get("ratings_after")
        if isinstance(ratings,dict):
            trace["ratings_after"]={key:value for key,value in ratings.items()
                if key in ("service","timely","behaviour") and value in ("yes","no","unclear",None)}
        quality_path=raw.get("quality_path")
        if quality_path in ("explicit_stop","concrete_reason","literal_reason_fallback",
                    "reason_clarification","reason_skipped_after_clarification",
                    "charge_affirmation","charge_denial","local_positive_ack","incomplete_fragment","learned_intent","line_presence","local_numeric_amount","payment_denied","payment_confirmation","prior_delay_reason","local_context_answer","timing_prefix_grace","complete_timing_answer","timing_tail_ignored","prior_behaviour_corrected","casual_local","casual_resume_clarify","habitual_payment_clarify","mixed_rating_clarify","frustration_ack"):
            trace["quality_path"]=quality_path
        if raw.get("turn_status") in ("cancelled","error"):
            trace["turn_status"]=raw["turn_status"]
        if isinstance(raw.get("error_type"),str):
            trace["error_type"]=raw["error_type"][:80]
        if trace:
            clean["flow_trace"]=trace
        rows.append(clean)
    stats = {key: _stats([r[key] for r in rows if key in r]) for key in METRICS}
    payload = {"schema_version": 1, "call_id": call_id,
               "started_at": started_at.isoformat(), "ended_at": ended_at.isoformat(),
               "duration_seconds": round(max(0, (ended_at-started_at).total_seconds()), 1),
               "stt_provider": provider if provider in ("gemini", "sarvam") else "unknown",
               "turn_count": len(rows), "measured_responses": stats["gap_ms"]["n"],
               "summary": stats, "turns": rows}
    media=getattr(timer,"receiver_media",[])
    if isinstance(media,list):payload["receiver_media"]=media[:330]
    events=getattr(timer,"input_events",{})
    if isinstance(events,dict):
        payload["input_events"]={step:{kind:value for kind,value in counts.items()
            if kind in ("speaking","partial","final","away") and type(value) is int and value>=0}
            for step,counts in events.items() if isinstance(counts,dict)}
    startup=getattr(timer,"startup",{})
    if isinstance(startup,dict):
        payload["startup"]={k:round(v) for k,v in startup.items()
            if k in ("worker_idle_before_job_ms","job_to_session_constructed_ms",
                     "job_to_participant_ready_ms","job_to_first_agent_speech_ms",
                     "participant_ready_to_first_agent_speech_ms","greeting_variant_selected","farewell_variant_selected") and _number(v)}
    model=getattr(timer,"llm_model",None)
    if isinstance(model,str) and 0<len(model)<=128:
        payload["llm_model"]=model
    stt_model=getattr(timer,"stt_model",None)
    if isinstance(stt_model,str) and 0<len(stt_model)<=128:
        payload["stt_model"]=stt_model
    effort=getattr(timer,"reasoning_requested",None)
    if effort in ("default","minimal","low","medium","high"):
        payload["reasoning_requested"]=effort
    add_breakdown(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pending-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, allow_nan=False)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

# SHAKTI_LATENCY_BREAKDOWN_V1
def add_breakdown(record):
    # Derive per row first, then aggregate; subtracting medians is incorrect.
    rows=record.get("turns",[])
    if not isinstance(rows,list):return
    for row in rows:
        if not isinstance(row,dict):continue
        model,token,reply=(row.get(k) for k in ("model_ms","ttft_ms","reply_ms"))
        if row.get("model_requested") is True:
            if _number(model) and _number(token) and model>=token:
                row["llm_decode_ms"]=round(model-token)
            if _number(reply) and _number(model) and reply>=model:
                row["dialogue_only_ms"]=round(reply-model)
        elif row.get("model_requested") is False and _number(reply):
            row["dialogue_only_ms"]=round(reply)
    summary=record.setdefault("summary",{})
    for key in ("llm_decode_ms","dialogue_only_ms"):
        summary[key]=_stats([r[key] for r in rows if isinstance(r,dict) and _number(r.get(key))])

def get_latency(base, call_id):
    try:
        record = json.loads(_path(base, call_id).read_text(encoding="utf-8"))
        if isinstance(record, dict):
            add_breakdown(record)
            from .call_cost import load as load_cost
            record["cost"]=load_cost(base,call_id)
            from .charge_review import get_flag
            record["management_review"]=get_flag(base,call_id)
            record["browser_e2e"] = _browser_load(base, call_id)
        return record
    except (OSError, ValueError, TypeError):
        return None

def recent_latency(base, limit=50):
    files = []
    for path in _dir(base).glob("*.json"):
        try:
            files.append((path.stat().st_mtime, path))
        except OSError:
            continue
    files.sort(key=lambda item: item[0], reverse=True)
    rows = []
    for _, file in files[:max(50, min(100, limit * 2))]:
        record = get_latency(base, file.stem)
        if not isinstance(record, dict) or record.get("call_id") != file.stem:
            continue
        rows.append({k: record.get(k) for k in ("call_id", "started_at", "duration_seconds", "stt_provider", "measured_responses", "turn_count", "summary", "browser_e2e", "cost")})
    for row in rows:
        report=row.get("browser_e2e")
        if isinstance(report, dict):
            row["browser_e2e"]={"summary":report.get("summary",{})}
    rows.sort(key=lambda r: r.get("started_at") or "", reverse=True)
    return rows[:min(50, max(1, limit))]


# SHAKTI_BROWSER_E2E_V1: client-side timing report, never part of CRM payload.
def _browser_path(base, call_id):
    return _path(base, call_id).parent / "browser" / (call_id + ".json")

def _browser_load(base, call_id):
    try:
        return json.loads(_browser_path(base, call_id).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None

def save_browser_latency(base, call_id, samples, media=None):
    if not isinstance(samples, list) or len(samples) > 200 or any(
        type(ms) is not int or ms < 0 or ms > 15000 for ms in samples
    ):
        raise ValueError("Expected up to 200 integer latency samples between 0 and 15000 ms.")
    if not _path(base, call_id).is_file():
        raise FileNotFoundError("Call latency is not saved yet")
    path = _browser_path(base, call_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload={"samples_ms": samples, "summary": _stats(samples),
             "measurement": "browser_mic_to_decoded_audio_estimate"}
    if media is not None:
        if not isinstance(media,list) or len(media)>330:raise ValueError("Invalid browser media samples")
        # Only allow bounded numeric fields and known states, no device IDs or text.
        clean=[]
        for row in media:
            if not isinstance(row,dict):raise ValueError("Invalid media row")
            item={}
            for k in ("elapsed_ms","packets","bytes","energy","level","peak_db"):
                v=row.get(k)
                if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and abs(v)<=1e15:item[k]=v
            for k in ("muted","enabled","publication_muted","hidden"):
                if type(row.get(k)) is bool:item[k]=row[k]
            for k,values in (("track",("live","ended","missing")),("context",("running","suspended","closed","interrupted","missing"))):
                if row.get(k) in values:item[k]=row[k]
            clean.append(item)
        payload["media"]=clean
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix=".pending-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(payload,f,allow_nan=False)
        try:
            os.link(temp,path)
        except FileExistsError:
            existing=_browser_load(base,call_id)
            if existing != payload:
                raise ValueError("A different browser latency report is already saved.")
        return payload
    finally:
        os.unlink(temp)

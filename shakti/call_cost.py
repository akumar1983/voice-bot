"""Local numeric-only usage accounting. Provider invoices remain authoritative."""
from __future__ import annotations

import json
import logging
import math
import os
import re
import tempfile
from contextvars import ContextVar
from pathlib import Path

log = logging.getLogger("shakti.cost")
current_request = ContextVar("shakti_cost_request", default=None)
# Public pay-as-you-go list prices checked 2026-12-26. Configurable USD conversion.
# https://livekit.com/pricing/inference
# https://ai.google.dev/gemini-api/docs/pricing
# https://docs.sarvam.ai/api/getting-started/pricing
LLM_RATES = {
    "google/gemini-3.5-flash": (1.50, .15, 9.00),
    "google/gemini-3.5-flash-lite": (.30, .03, 2.50),
}
STT_RATES = {"gemini-transcribe-live-1": (.0064, 2.50, 15.00),
             "gemini-3.5-transcribe-live": (.009, 3.50, 21.00)}
TTS_RATES = {"bulbul:v3": 3.00, "bulbul:v4-flash": 2.00}


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else 0


def estimate_tokens(text):
    # Rough multilingual byte heuristic; NEVER label as provider token usage.
    return math.ceil(len(text.encode("utf-8")) / 4)


def model_name(model, fallback):
    name = getattr(model, "model", None)
    return name if isinstance(name, str) and name else fallback


class Meter:
    def __init__(self):
        self.requests = []
        self.stt_seconds = 0.0
        self.stt_input = self.stt_output = 0
        self.stt_events = 0
        self.tts_chars = self.tts_requested = 0
        self.tts_events = 0
        self.errors = {"stt": 0, "llm": 0, "tts": 0}
        self.stt_model = self.llm_model = self.tts_model = None
        self.llm_provider = ""
        self.connected = False
        self.fx = 90.0
        try:
            rate = float(os.getenv("SHAKTI_COST_USD_INR", "90"))
            if math.isfinite(rate) and 0 < rate < 1000:
                self.fx = rate
        except ValueError:
            pass

    def attach(self, session):
        self.stt_model = model_name(session.stt, os.getenv("SHAKTI_GEMINI_STT_MODEL", "gemini-transcribe-live-1"))
        self.llm_model = model_name(session.llm, os.getenv("SHAKTI_INFERENCE_MODEL", ""))
        self.tts_model = model_name(session.tts, "bulbul:v3")
        self.llm_provider = os.getenv("SHAKTI_LLM_PROVIDER", "livekit").lower()
        for kind in ("stt", "llm", "tts"):
            model = getattr(session, kind)
            if model is None:
                continue
            if kind == "llm":
                model._shakti_cost_meter = self
            def on_metrics(metrics, k=kind):
                try:
                    self.record(k, metrics)
                except Exception:
                    log.exception("Could not collect %s usage", k)
            # EventEmitter requires a single positional arg; bind kind with a closure.
            def listener(k):
                def callback(metrics):
                    on_metrics(metrics, k)
                return callback
            def error_listener(k):
                def callback(_error):
                    self.errors[k] += 1
                return callback
            model.on("metrics_collected", listener(kind))
            model.on("error", error_listener(kind))

    def start_request(self, system, user, history, fmt, purpose):
        # Include JSON schema and framing overhead in the heuristic.
        prompt = estimate_tokens(system) + estimate_tokens(user) + 12
        prompt += sum(estimate_tokens(line) + 4 for role, line in history if role in ("user", "assistant") and line)
        if fmt:
            prompt += estimate_tokens(json.dumps(fmt, ensure_ascii=False))
        row = {"purpose": purpose, "estimated_input": prompt, "estimated_output": 0,
               "provider_usage": None, "interrupted_or_error": False}
        self.requests.append(row)
        return row

    @staticmethod
    def capture_usage(row, usage):
        if row is None or usage is None:
            return
        inp = number(getattr(usage, "prompt_tokens", 0))
        out = number(getattr(usage, "completion_tokens", 0))
        cached = min(inp, number(getattr(usage, "prompt_cached_tokens", 0)))
        if inp or out:
            row["provider_usage"] = {"input": int(inp), "cached": int(cached), "output": int(out)}

    def record(self, kind, m):
        if kind == "stt":
            self.stt_events += 1
            self.stt_seconds += number(getattr(m, "audio_duration", 0))
            self.stt_input += int(number(getattr(m, "input_tokens", 0)))
            self.stt_output += int(number(getattr(m, "output_tokens", 0)))
        elif kind == "tts":
            self.tts_events += 1
            self.tts_chars += int(number(getattr(m, "characters_count", 0)))
        else:
            row = current_request.get()
            if row is not None:
                self.capture_usage(row, m)

    def report(self, duration, rows, final):
        rate = LLM_RATES.get(self.llm_model) if self.llm_provider == "livekit" else None
        actual = estimated = cached = output = estimated_output = measured_requests = 0
        for r in self.requests:
            u = r["provider_usage"]
            if u is None:
                estimated += r["estimated_input"]
                estimated_output += r["estimated_output"]
            else:
                measured_requests += 1
                actual += u["input"]
                cached += u["cached"]
                output += u["output"]
        llm_usd = (0.0 if not self.requests else
            ((actual-cached+estimated)*rate[0]+cached*rate[1]+(output+estimated_output)*rate[2])/1e6 if rate else None)
        stt_rate = STT_RATES.get(self.stt_model)
        # SDK normally reports pushed audio duration, not Google token usage.
        # If no STT sample arrived on a connected call, do NOT substitute zero.
        stt_usd = None
        stt_inr = None
        stt_basis = "unavailable"
        if not self.connected and not self.stt_events:
            stt_inr, stt_usd, stt_basis = 0.0, 0.0, "not_connected"
        elif stt_rate and (self.stt_seconds>0 or self.stt_input>0):
            if self.stt_input and self.stt_output and stt_rate[1] is not None:
                stt_usd = (self.stt_input*stt_rate[1]+self.stt_output*stt_rate[2])/1e6
                stt_basis = "reported_tokens"
            else:
                stt_usd = self.stt_seconds / 60 * stt_rate[0]
                stt_basis = "audio_duration_blended_rate"
            stt_inr = stt_usd*self.fx
        elif self.stt_model and self.stt_model.startswith("saaras:") and self.stt_seconds>0:
            stt_inr = self.stt_seconds/60*.49
            stt_basis = "audio_duration"
        tts_rate = TTS_RATES.get(self.tts_model)
        # Captures interrupted text if provider metrics are missing, without double-counting.
        tts_chars = max(self.tts_chars, self.tts_requested)
        tts_inr = (tts_chars*tts_rate/1000 if tts_rate else None) if tts_chars else 0.0
        llm_inr = llm_usd*self.fx if llm_usd is not None else None
        values = (stt_inr, llm_inr, tts_inr)
        total = sum(x for x in values if x is not None)
        partial = any(x is None for x in values) or any(self.errors.values())
        if self.connected and not self.stt_events:
            partial = True
        if any(r["interrupted_or_error"] and r["provider_usage"] is None for r in self.requests):
            partial = True
        rounded = lambda x: round(x, 6) if x is not None else None
        local = sum(1 for r in rows if "ready" in r and "llm" not in r)
        return {
            "schema_version": 1, "final": bool(final), "currency": "INR",
            "price_date": "2026-12-26", "usd_inr_assumed": self.fx,
            "status": "partial" if partial else "estimated",
            "scope": "AI only; excludes PSTN, server, subscription and tax. Invoice can differ.",
            "duration_seconds": round(max(0, duration), 2),
            "total_inr": rounded(total) if not partial else None,
            "known_subtotal_inr": rounded(total),
            "per_minute_inr": rounded(total*60/duration) if duration>0 and not partial else None,
            "local_turns": local,
            "stt": {"model": self.stt_model, "audio_seconds": round(self.stt_seconds, 2),
                    "metrics_events": self.stt_events, "input_tokens": self.stt_input,
                    "output_tokens": self.stt_output, "basis": stt_basis,
                    "cost_usd": rounded(stt_usd), "cost_inr": rounded(stt_inr),
                    "usd_per_audio_minute": stt_rate[0] if stt_rate else None},
            "llm": {"model": self.llm_model, "provider": self.llm_provider,
                    "requests": len(self.requests), "summary_requests": sum(r["purpose"]=="summary" for r in self.requests),
                    "provider_usage_requests": measured_requests,
                    "estimated_requests": len(self.requests)-measured_requests,
                    "reported_input_tokens": actual, "reported_cached_tokens": cached,
                    "reported_output_tokens": output, "estimated_input_tokens": estimated,
                    "estimated_output_tokens": estimated_output,
                    "cost_usd": rounded(llm_usd), "cost_inr": rounded(llm_inr),
                    "usd_per_million_tokens": {"input": rate[0], "cached_input": rate[1], "output": rate[2]} if rate else None},
            "tts": {"model": self.tts_model, "reported_characters": self.tts_chars,
                    "requested_characters": self.tts_requested, "estimated_billable_characters": tts_chars,
                    "metrics_events": self.tts_events, "cost_inr": rounded(tts_inr),
                    "inr_per_thousand_characters": tts_rate},
            "provider_error_events": self.errors.copy(),
            "caveat": "Missing LLM usage uses UTF-8 byte/4 heuristic, excluding unknown hidden tokens; STT duration uses blended pricing; TTS counts use SDK metrics/requested text. Retries may be billed differently."
        }


def path_for(base, call_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", call_id):
        raise ValueError("bad call id")
    return Path(base)/"cost"/(call_id+".json")


def save(base, call_id, report):
    path = path_for(base, call_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pending-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(report, f, allow_nan=False)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def load(base, call_id):
    try:
        data = json.loads(path_for(base, call_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None

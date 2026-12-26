"""The voice bot. Run with: python agent.py dev"""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterable
from datetime import datetime, timezone

import aiohttp
from dotenv import load_dotenv
from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    ModelSettings,
    cli,
    llm,
)
from livekit.plugins import sarvam

from shakti import results, questions, timing, closing, context_guard, casual, call_cost
import time
from shakti.dialogue import turn
from shakti.provider import build_llm
from shakti.language import start_flow
from shakti.flow import CallInfo, FeedbackFlow

from shakti.script import LANGUAGES

load_dotenv()
logger = logging.getLogger("shakti.agent")

AGENT_NAME = "shakti-feedback"
MAX_CALL_SECONDS = 600
SILENCE_PROMPTS = 2

# SHAKTI_PREWARM_POOL_V1
def warm_pool_size():
    count=int(os.getenv("SHAKTI_WARM_POOL","4"))
    if not 0<=count<=32:
        raise ValueError("SHAKTI_WARM_POOL must be between 0 and 32")
    return count

def prewarm_worker(proc):
    # Synchronous process setup: no provider socket, audio or customer data here.
    proc.userdata["warm_ready_mono"]=time.monotonic()
    logger.info("Shakti warm worker ready pid=%s",os.getpid())

server = AgentServer(host="127.0.0.1", shutdown_process_timeout=90,
                     num_idle_processes=warm_pool_size(),setup_fnc=prewarm_worker)


class FeedbackAgent(Agent):
    def __init__(self, flow: FeedbackFlow) -> None:
        # The dialogue node owns the structured prompt.
        super().__init__(instructions="Shakti Pumps feedback call")
        self.flow = flow
        self.timing = timing.Timing()
        self.cost = call_cost.Meter()
        self._before_reply: tuple[str, dict] | None = None
        self._timing_prefix: str | None = None

    async def on_enter(self) -> None:
        self.session.say(self.flow.start(), allow_interruptions=os.getenv("SHAKTI_INTERRUPT_GREETING", "true").lower() == "true")

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterable[str]:
        """Generate a contextual reply and validate the survey transition."""
        # Everything the customer said since the bot last spoke. There can be several
        # messages when the customer pauses and goes on before the bot answers.
        said: list[llm.ChatMessage] = []
        for item in reversed([i for i in chat_ctx.items if i.type == "message"]):
            if item.role != "user":
                break
            said.insert(0, item)
        if not said:
            return
        # If the reply to the first of them was never heard, take that step back, so
        # that no answer is recorded for a question the customer did not hear.
        # SHAKTI_CALL_DEBUG_EXPORT_V1
        restored_previous_snapshot = bool(self._before_reply and self._before_reply[0] == said[0].id)
        if restored_previous_snapshot:
            self.flow.restore(self._before_reply[1])
        else:
            self._before_reply = (said[0].id, self.flow.snapshot())
        if self.flow.done:
            return
        text = " ".join(m.text_content or "" for m in said)
        if self.flow.step=="timely" and not self.flow._asking and not self.flow._holding:
            if context_guard.prefix_kind(text):
                self._timing_prefix=text
            elif self._timing_prefix and context_guard.timing_tail(text):
                text=self._timing_prefix+" "+text
                self._timing_prefix=None
            else:
                self._timing_prefix=None
        else:
            self._timing_prefix=None
        if self.flow.step=="amount" and len(said)>1 and not self.flow._asking:
            from shakti.charge_review import literal_amount
            amounts=[literal_amount(m.text_content or "") for m in said]
            if amounts[0] is not None and all(v==amounts[0] for v in amounts):
                text=said[-1].text_content or text
        earlier = [m for m in chat_ctx.items if m.type == "message"
                   and m.role in ("assistant", "user")][:-len(said)]
        history = [(m.role, (m.text_content or "")[:600]) for m in earlier[-20:]]
        row=self.timing.begin(said[-1])
        row["step"]=self.flow.step
        row["restored_previous_snapshot"]=restored_previous_snapshot
        row["user_message_count"]=len(said)
        row["asking_before"]=bool(self.flow._asking)
        row["conversation_mode_before"]=casual.mode(self.flow)
        row["holding_before"]=bool(self.flow._holding)
        token=timing.active.set(row)
        try:
            reply=await turn(self.session.llm, self.flow, text, history)
            row["step_after"]=self.flow.step
            row["asking_after"]=bool(self.flow._asking)
            row["conversation_mode_after"]=casual.mode(self.flow)
            row["holding_after"]=bool(self.flow._holding)
            row["ratings_after"]={key:getattr(self.flow.answers,key) for key in ("service","timely","behaviour")}
            timing.mark("ready")
        except asyncio.CancelledError:
            row["turn_status"]="cancelled"
            raise
        except Exception as exc:
            row["turn_status"]="error"
            row["error_type"]=type(exc).__name__
            logger.exception("Dialogue turn failed step=%s",row["step"])
            raise
        finally:
            timing.active.reset(token)
        yield reply

    async def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterable[rtc.AudioFrame]:
        # Wait for the first words: only then is the reply's language known.
        chunks = aiter(text)
        first = await anext(chunks, None)
        if first is None:
            return
        row=self.timing.current
        if row and "ready" in row:
            row["tts"]=time.monotonic()
        else:
            row=None
        tts = self.session.tts
        if isinstance(tts, sarvam.TTS):
            tts.update_options(target_language_code=LANGUAGES[self.flow.language])
            logger.info("V3.8 TTS language=%s", LANGUAGES[self.flow.language])

        async def all_chunks() -> AsyncIterable[str]:
            self.cost.tts_requested += len(first)
            yield first
            async for chunk in chunks:
                self.cost.tts_requested += len(chunk)
                yield chunk

        async for frame in Agent.default.tts_node(self, all_chunks(), model_settings):
            if row is not None and "frame" not in row:
                row["frame"]=time.monotonic()
            yield frame


def build_stt(http: aiohttp.ClientSession | None = None):
    provider = os.getenv("SHAKTI_STT_PROVIDER", "gemini").strip().lower()
    if provider == "gemini":
        from livekit.plugins import google
        key = (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
        if not key:
            raise RuntimeError("Set GOOGLE_API_KEY or GEMINI_API_KEY in the bot environment, or select sarvam.")
        model = os.getenv("SHAKTI_GEMINI_STT_MODEL", "gemini-transcribe-live-1").strip()
        if model not in ("gemini-transcribe-live-1", "gemini-3.5-transcribe-live"):
            raise ValueError("Select a supported streaming Gemini transcription model.")
        options = {"mode": "verbatim"} if model == "gemini-transcribe-live-1" else {}
        logger.info("STT provider=gemini model=%s language=auto", model)
        configured=os.getenv("SHAKTI_GEMINI_LANGUAGE_CODES","hi-IN,en-IN,mr-IN").strip()
        codes=[] if configured.lower()=="auto" else [c.strip() for c in configured.split(",") if c.strip()]
        vocabulary=["Shakti Pumps","शक्ति पंप्स","सुहानी","इंजीनियर","पंप की सर्विस",
                    "समस्या का समाधान","व्यवहार","शिकायत","लेट आए थे","देर से आए थे",
                    "समय पर","मैडम","झगड़ा","अलग से पैसे","अतिरिक्त शुल्क"]
        logger.info("Gemini language hints=%s", ",".join(codes) or "auto")
        return google.beta.GeminiSTT(model=model, api_key=key, language=None, vertexai=False,
                                    language_codes=codes, custom_vocabulary=vocabulary, **options)
    if provider != "sarvam":
        raise ValueError("SHAKTI_STT_PROVIDER must be gemini or sarvam")
    logger.info("STT provider=sarvam")
    return sarvam.STTRealtime(
        model="saaras:v4",
        language="auto",
        mode="transcribe",
        stream_type="fast",
        http_session=http,
    )


def build_tts(http: aiohttp.ClientSession | None = None) -> sarvam.TTS:
    # Small adjustments around normal speed for listening comparisons.
    try:
        pace = float(os.getenv("SARVAM_PACE") or "1.0")
        if not 0.8 <= pace <= 1.2:
            raise ValueError
    except ValueError:
        logger.warning("Use SARVAM_PACE between 0.8 and 1.2. Using 1.0.")
        pace = 1.0
    return sarvam.TTS(
        pace=pace,
        model="bulbul:v3",
        speaker=os.getenv("SARVAM_VOICE") or "suhani",
        target_language_code="hi-IN",
        http_session=http,
    )


def build_session() -> AgentSession:
    return AgentSession(
        stt=build_stt(),
        llm=build_llm(),
        tts=build_tts(),
        vad=None,  # Sarvam detects the end of speech
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"min_delay": 0.3},
            # Each reply moves the flow forward, so it must be worked out only once.
            "preemptive_generation": {"enabled": False},
        },
        user_away_timeout=8.0,
    )


def transcript_of(session: AgentSession) -> list[dict]:
    speakers = {"assistant": "bot", "user": "customer"}
    return [
        {"speaker": speakers[item.role], "text": item.text_content}
        for item in session.history.items
        if item.type == "message" and item.role in speakers and item.text_content
    ]


async def dial(ctx: JobContext, phone_number: str) -> str | None:
    """Ring the customer. Returns None once they answer, otherwise what went wrong."""
    request = api.CreateSIPParticipantRequest(
        sip_call_to=phone_number,
        room_name=ctx.room.name,
        participant_identity="customer",
        participant_name="Customer",
        wait_until_answered=True,
    )
    if os.getenv("SIP_ADDRESS"):
        # The phone line's details are in .env (own server).
        request.sip_number = os.environ["SIP_CALLER_NUMBER"]
        request.trunk.CopyFrom(
            api.SIPOutboundConfig(
                hostname=os.environ["SIP_ADDRESS"],
                auth_username=os.getenv("SIP_USERNAME", ""),
                auth_password=os.getenv("SIP_PASSWORD", ""),
                destination_country="in",
            )
        )
    else:
        request.sip_trunk_id = os.environ["SIP_OUTBOUND_TRUNK_ID"]
    try:
        await ctx.api.sip.create_sip_participant(request)
        return None
    except api.SipCallError as error:
        logger.warning("call was not answered: %s", error)
        return {486: "busy", 600: "busy", 603: "rejected"}.get(error.sip_status_code, "no_answer")
    except Exception:
        logger.exception("could not place the call")
        return "call_failed"


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    logger.info("Shakti V3.8 handling call room=%s", ctx.room.name)
    data = json.loads(ctx.job.metadata)
    mode = data.pop("opening_language", "hi")
    info = CallInfo(**{**data, "call_id": data.get("call_id") or ctx.room.name})
    flow = start_flow(info,mode)
    logger.info("V3.8 opening=%s",mode)
    started_at = datetime.now(timezone.utc)
    job_start=time.monotonic()
    session: AgentSession | None = None
    session_start_attempted=False

    agent=FeedbackAgent(flow)
    startup={"greeting_variant_selected":flow._greeting_variant+1,
             "farewell_variant_selected":flow._farewell_variant+1}
    agent.timing.startup=startup
    worker_ready=ctx.proc.userdata.get("warm_ready_mono")
    if isinstance(worker_ready,(int,float)):
        startup["worker_idle_before_job_ms"]=max(0,round((job_start-worker_ready)*1000))
    participant_ready=None
    async def close_unstarted_models():
        # AgentSession.aclose() is a no-op before start in the installed SDK.
        if session is not None and not session_start_attempted:
            models=[m for m in (session.stt,session.llm,session.tts) if m is not None]
            await asyncio.gather(*(m.aclose() for m in models),return_exceptions=True)
    from shakti import llm_preview
    preview_mode=llm_preview.enabled()
    async def save_call() -> None:
        agent.timing.summary()
        ended_at = datetime.now(timezone.utc)
        # SHAKTI_LATENCY_PANEL_V1: Persist only timing metadata; no CRM payload changes.
        try:
            from shakti.latency_panel import save_latency
            stt_module = type(session.stt).__module__ if session is not None else ""
            provider = ("gemini" if ".google." in stt_module else
                        "sarvam" if ".sarvam." in stt_module else "unknown")
            save_latency(results.path_for(info.call_id).parent, info.call_id,
                         agent.timing, started_at, ended_at, provider)
        except Exception:
            logger.exception("Could not save local latency report")
        record = {
            **flow.as_dict(),
            "bot_version": "V3.8",
            "started_at": started_at.isoformat(),
            "duration_seconds": round((ended_at - started_at).total_seconds()),
            "transcript": transcript_of(session) if session is not None and session_start_attempted else [],
        }
        if preview_mode:
            record["conversation_mode"]="llm_preview"
        def save_cost(final):
            try:
                report=agent.cost.report(record["duration_seconds"],agent.timing.rows,final)
                call_cost.save(results.path_for(info.call_id).parent,info.call_id,report)
                if final:
                    logger.info("SHAKTI_CALL_COST %s",json.dumps({"call_id":info.call_id,**report},separators=(",",":")))
            except Exception:
                logger.exception("Could not save cost metrics")
        save_cost(False)
        try:
            await results.finish(record, session.llm if session is not None and session_start_attempted else None)
        finally:
            # Capture the existing post-call summary LLM usage too.
            save_cost(True)

    ctx.add_shutdown_callback(save_call)
    ctx.add_shutdown_callback(close_unstarted_models)
    session=build_session()
    try:
        agent.cost.attach(session)
    except Exception:
        logger.exception("Could not attach cost meter; calls remain enabled")
        agent.cost.errors["llm"] += 1
    startup["job_to_session_constructed_ms"]=round((time.monotonic()-job_start)*1000)
    agent.timing.stt_model=getattr(session.stt,"model",None)
    model=getattr(session.llm,"model",None)
    agent.timing.llm_model=model if isinstance(model,str) else os.getenv("SHAKTI_INFERENCE_MODEL")
    if agent.timing.llm_model in ("google/gemini-3.5-flash","google/gemini-3.5-flash-lite"):
        agent.timing.reasoning_requested=os.getenv("SHAKTI_GEMINI_REASONING_EFFORT","default").strip().lower()
    if session.tts is not None:
        try:
            session.tts.prewarm()
        except Exception:
            logger.warning("Optional TTS prewarm failed; normal synthesis will continue")
    if session.stt is not None:
        try:
            session.stt.prewarm()
        except Exception:
            logger.warning("Optional STT prewarm failed; normal streaming will continue")
    logger.info("Shakti early provider warm-up requested model=%s",agent.timing.llm_model)
    await ctx.connect()

    if preview_mode and info.phone_number:
        # Test path must never dial a production customer or send test results.
        flow.answers.outcome="preview_phone_blocked"
        await ctx.delete_room()
        ctx.shutdown("preview_phone_blocked")
        return
    if info.phone_number:
        problem = await dial(ctx, info.phone_number)
        if problem:
            flow.answers.outcome = problem
            await ctx.delete_room()
            ctx.shutdown(problem)
            return
    customer=await ctx.wait_for_participant()
    participant_ready=time.monotonic()
    agent.cost.connected=True
    startup["job_to_participant_ready_ms"]=round((participant_ready-job_start)*1000)
    ending = False
    silences = 0
    tasks: set[asyncio.Task] = set()

    async def hang_up() -> None:
        await asyncio.sleep(0.5)  # let the last word reach the customer
        await ctx.delete_room()
        ctx.shutdown("call finished")

    def end_call() -> None:
        nonlocal ending
        if not ending:
            ending = True
            tasks.add(asyncio.create_task(hang_up()))

    speech_end = None
    # Counts only; no extra transcript or audio collected.
    agent.timing.input_events={}
    def count_input(kind):
        step=flow.step
        counts=agent.timing.input_events.setdefault(step,{})
        counts[kind]=counts.get(kind,0)+1

    @session.on("user_input_transcribed")
    def on_transcript(event):
        if event.is_final:
            count_input("final")
            agent.timing.final=event.created_at
        else:
            count_input("partial")

    @session.on("agent_state_changed")
    def on_agent_state(event) -> None:
        nonlocal speech_end
        if event.new_state=="speaking":
            if "job_to_first_agent_speech_ms" not in startup:
                first_speech=time.monotonic()
                startup["job_to_first_agent_speech_ms"]=round((first_speech-job_start)*1000)
                if participant_ready is not None:
                    startup["participant_ready_to_first_agent_speech_ms"]=round((first_speech-participant_ready)*1000)
                logger.info("SHAKTI_STARTUP %s",json.dumps(startup,separators=(",",":")))
            agent.timing.speaking(event.created_at)
        if event.new_state == "speaking" and speech_end is not None:
            logger.info("Server speech gap_ms=%.0f", 1000 * (event.created_at - speech_end))
            speech_end = None
        if flow.done and event.old_state == "speaking" and event.new_state != "speaking":
            end_call()

    @session.on("user_state_changed")
    def on_user_state(event) -> None:
        nonlocal silences, speech_end
        if event.old_state == "speaking":
            speech_end = getattr(event, "speech_timestamp", None) or event.created_at
            agent.timing.end=speech_end
        if event.new_state == "speaking":
            count_input("speaking")
            agent.timing.final=agent.timing.end=None
            agent.timing.current=None
            silences = 0
        elif event.new_state == "away" and not ending:
            count_input("away")
            if flow._holding and not flow.done:
                # The existing call duration limit still applies.
                return
            silences += 1
            if flow.done:
                end_call()
            elif silences > SILENCE_PROMPTS:
                close_politely("customer_silent")
            else:
                if preview_mode:
                    session.say(llm_preview.silence(flow.language))
                elif flow._asking and flow._answered:
                    session.say(questions.resume(flow))
                elif flow._asking:
                    session.say(questions.say("wait", flow.language) if silences == 1 else flow.line("are_you_there"))
                else:
                    session.say(f"{flow.line('are_you_there')} {flow.question()}")
                asyncio.get_running_loop().call_soon(session.reset_away_timer)

    @session.on("close")
    def on_close(_event) -> None:
        end_call()  # the customer hung up, or a speech service failed

    def close_politely(outcome):
        if ending or flow.done:
            return
        flow.answers.outcome=outcome
        flow.step="done"
        session.say(llm_preview.BYE[flow.language] if preview_mode else closing.farewell(flow),allow_interruptions=False)

    async def limit_call() -> None:
        await asyncio.sleep(MAX_CALL_SECONDS)
        if not ending and not flow.done and session.agent_state=="listening":
            close_politely("time_limit")
            await asyncio.sleep(12)
        end_call()

    tasks.add(asyncio.create_task(limit_call()))
    from shakti.media_diag import monitor
    agent.timing.receiver_media=[]
    media_task=asyncio.create_task(monitor(customer,agent.timing.receiver_media,job_start,flow))
    async def stop_media():
        media_task.cancel()
        await asyncio.gather(media_task,return_exceptions=True)
    ctx.add_shutdown_callback(stop_media)
    session_start_attempted=True
    await session.start(agent=agent, room=ctx.room)


if __name__ == "__main__":
    cli.run_app(server)

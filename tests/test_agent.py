"""Runs the real agent in text mode, with a stand-in for the language model."""

import json

import pytest
from livekit.agents import AgentSession, llm

from agent import FeedbackAgent, build_session
from shakti.flow import CallInfo, FeedbackFlow
from shakti.script import LINES

MEANINGS = {
    "नाही, उशीर झाला": {"intent": "no", "language": "mr", "reason": "उशीर झाला"},
    "Rohan Kumar 9876543210": {"intent": "provide", "name": "Rohan Kumar", "phone": "9876543210"},
}


class FakeLLM(llm.LLM):
    def chat(self, *, chat_ctx, tools=None, conn_options=None, **kwargs):
        return FakeStream(self, chat_ctx=chat_ctx, tools=[], conn_options=conn_options)


class FakeStream(llm.LLMStream):
    async def _run(self):
        said = self._chat_ctx.items[-1].text_content
        delta = llm.ChoiceDelta(role="assistant", content=json.dumps(MEANINGS.get(said, {})))
        self._event_ch.send_nowait(llm.ChatChunk(id="1", delta=delta))


@pytest.fixture
async def call():
    from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

    class Model(FakeLLM):
        def chat(self, **kwargs):
            kwargs["conn_options"] = DEFAULT_API_CONNECT_OPTIONS
            return super().chat(**kwargs)

    flow = FeedbackFlow(CallInfo("Prakash", "6512"))
    async with AgentSession(llm=Model(), turn_handling={"preemptive_generation": {"enabled": False}}) as session:
        await session.start(FeedbackAgent(flow))
        yield session, flow


async def say(session, text):
    result = await session.run(user_input=text)
    return result.expect[-1].event().item.text_content


async def test_whole_call_through_livekit(call):
    session, flow = call
    assert LINES["thanks_start"]["hi"] in await say(session, "हाँ")
    reply = await say(session, "नाही, उशीर झाला")
    assert reply == f"{LINES['reason_noted']['mr']} {LINES['timely']['mr']}"
    await say(session, "yes")
    await say(session, "yes")
    assert await say(session, "no") == LINES["referral"]["en"]
    assert "Have a great day." in await say(session, "Rohan Kumar 9876543210")
    assert flow.answers.outcome == "completed"
    assert flow.answers.service_reason == "उशीर झाला"


async def test_answer_is_taken_back_when_the_reply_was_not_heard(call):
    session, flow = call
    agent = session.current_agent
    ctx = llm.ChatContext.empty()
    ctx.add_message(role="assistant", content="greeting")
    ctx.add_message(role="user", content="हाँ")
    assert [t async for t in agent.llm_node(ctx, [], None)]
    assert flow.step == "service"
    ctx.add_message(role="user", content="something else")
    assert [t async for t in agent.llm_node(ctx, [], None)]
    assert flow.step == "greeting"


async def test_live_settings_are_accepted_by_the_speech_services(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    session = build_session()
    assert session.options.turn_handling["preemptive_generation"]["enabled"] is False
    for code in ("hi-IN", "en-IN", "mr-IN"):
        session.tts.update_options(target_language_code=code)

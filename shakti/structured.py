"""Wire contract for generated turns only. Summaries and health checks are separate."""

from copy import deepcopy
from .timing import active
from .nlu import INTENTS, ask_llm as completion

STEPS = "greeting service timely behaviour reason continue_feedback extra_charge amount referral referral_name referral_number callback_time done".split()
FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "shakti_turn",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "enum": ["hi", "mr", "en"]},
                "intent": {"type": "string", "enum": sorted(INTENTS | {"invite_question", "pump_question", "resume_survey"})},
                "next": {"type": "string", "enum": STEPS},
                "reply": {"type": "string"},
                "sentiment": {"type":"string","enum":["positive","negative","mixed","neutral","unknown"]},
                "emotion": {"type":"string","enum":["pleased","frustrated","concerned","confused","neutral","uncertain"]},
                "affect_quote": {"type":["string","null"]},
                "answer_kind": {"enum": ["yes","no","provide","none"], "type":"string"},
                "answer_quote": {"type":["string","null"]},
                **{
                    field: {"type": ["string", "null"]}
                    for field in ("reason", "name", "phone", "amount", "callback_time")
                },
            },
            "required": [
                "language",
                "intent",
                "next",
                "reply", "sentiment", "emotion", "affect_quote", "answer_kind", "answer_quote",
                "reason",
                "name",
                "phone",
                "amount",
                "callback_time",
            ],
            "additionalProperties": False,
        },
    },
}


async def ask_llm(model, system, user, history):
    row=active.get()
    fmt=FORMAT
    if row is not None:
        # Only request fields that can be recorded at this stage. Callback is global.
        step=row.get("step")
        remove=set()
        if step not in ("referral","referral_name","referral_number"):
            remove.update(["name","phone"])
        if step not in ("amount","extra_charge"):
            remove.add("amount")
        if step not in ("service","timely","behaviour","reason"):
            remove.add("reason")
        if step in ("greeting","continue_feedback"):
            remove.update(["answer_kind","answer_quote","sentiment","emotion","affect_quote"])
        fmt=deepcopy(FORMAT)
        schema=fmt["json_schema"]["schema"]
        for field in remove:
            del schema["properties"][field]
            schema["required"].remove(field)
        system+="\nOnly return fields in the current schema. Omit fields absent from the schema."
    return await completion(model, system, user, history, response_format=fmt)

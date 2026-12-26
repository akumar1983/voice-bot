"""Web tester. Run with: python server.py, then open http://localhost:8000"""

import json
import os
import re
import secrets
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from livekit import api
from pydantic import BaseModel, Field

load_dotenv()

from shakti import results  # noqa: E402
from shakti.flow import clean_mobile  # noqa: E402

AGENT_NAME = "shakti-feedback"
WEB = Path(__file__).parent / "web"
basic = HTTPBasic(auto_error=False)


def check_password(login: Annotated[HTTPBasicCredentials | None, Depends(basic)]) -> None:
    password = os.getenv("TESTER_PASSWORD")
    if not password:
        return
    if not login or not (
        secrets.compare_digest(login.username.encode(), b"tester")
        and secrets.compare_digest(login.password.encode(), password.encode())
    ):
        raise HTTPException(401, "Wrong password", {"WWW-Authenticate": "Basic"})


app = FastAPI(dependencies=[Depends(check_password)], docs_url=None, redoc_url=None, openapi_url=None)


class CallRequest(BaseModel):
    opening_language: Literal["hi","en","hinglish","mr"] = "hi"
    customer_name: str = Field(min_length=1, max_length=80)
    complaint_number: str = Field(pattern=r"^[A-Za-z0-9-]{1,20}$")
    service_person: Literal["engineer", "freelancer"] = "engineer"


class PhoneCallRequest(CallRequest):
    phone_number: str


def phone_enabled() -> bool:
    return bool(os.getenv("SIP_ADDRESS") or os.getenv("SIP_OUTBOUND_TRUNK_ID"))


def new_call_id() -> str:
    return f"call-{secrets.token_hex(8)}"


@app.get("/")
def page() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/livekit-client.umd.js")
def client_library() -> FileResponse:
    return FileResponse(WEB / "livekit-client.umd.js", media_type="text/javascript")


@app.get("/api/config")
def config() -> dict:
    return {"phone_enabled": phone_enabled()}


@app.post("/api/web-call")
def web_call(request: CallRequest) -> dict:
    """Return a token. The bot joins when the browser enters the room."""
    call_id = new_call_id()
    metadata = json.dumps({**request.model_dump(), "call_id": call_id})
    token = (
        api.AccessToken()
        .with_identity("customer")
        .with_grants(api.VideoGrants(room_join=True, room=call_id))
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=metadata)]
            )
        )
        .to_jwt()
    )
    # On your own server the browser reaches LiveKit at a different address than the bot does.
    url = os.getenv("LIVEKIT_PUBLIC_URL") or os.environ["LIVEKIT_URL"]
    return {"call_id": call_id, "url": url, "token": token}


@app.post("/api/phone-call")
async def phone_call(request: PhoneCallRequest) -> dict:
    if not phone_enabled():
        raise HTTPException(503, "Phone calls are not set up yet. See the README.")
    mobile = clean_mobile(request.phone_number)
    if not mobile:
        raise HTTPException(422, "Enter a ten digit Indian mobile number.")
    call_id = new_call_id()
    metadata = {**request.model_dump(), "phone_number": f"+91{mobile}", "call_id": call_id}
    async with api.LiveKitAPI() as livekit:
        await livekit.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=AGENT_NAME, room=call_id, metadata=json.dumps(metadata)
            )
        )
    return {"call_id": call_id}


@app.get("/api/calls")
def calls() -> list[dict]:
    return results.load_all()[:50]


@app.get("/api/calls/{call_id}")
def call(call_id: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", call_id) or not results.path_for(call_id).exists():
        raise HTTPException(404, "Not saved yet")
    return json.loads(results.path_for(call_id).read_text(encoding="utf-8"))


# SHAKTI_LATENCY_PANEL_V1: Existing FastAPI authentication applies to these routes.
@app.get("/api/management-review")
def management_review():
    from shakti.charge_review import pending
    return pending(results.CALLS_DIR)

@app.get("/api/latency")
def latency_history():
    from shakti.latency_panel import recent_latency
    return recent_latency(results.path_for("_latency_probe").parent)

@app.get("/api/latency/{call_id}")
def latency_detail(call_id: str):
    from shakti.latency_panel import get_latency
    record = get_latency(results.path_for("_latency_probe").parent, call_id)
    if record is None:
        raise HTTPException(404, "No saved latency for this call")
    return record

@app.post("/api/latency/{call_id}/browser")
def browser_latency(call_id: str, payload: dict):
    from shakti.latency_panel import save_browser_latency
    try:
        return save_browser_latency(results.path_for("_latency_probe").parent,
                                    call_id, payload.get("samples_ms"),payload.get("media"))
    except FileNotFoundError:
        raise HTTPException(404, "Call latency is not saved yet")
    except ValueError as exc:
        raise HTTPException(422, str(exc))

# SHAKTI_CALL_RECORDING_V1; existing app-level HTTP Basic authentication applies.
@app.get("/api/recordings/{call_id}/status")
def recording_status(call_id: str):
    from shakti.recordings import recording_info
    return recording_info(results.path_for("_recording_probe").parent,call_id)

@app.get("/api/recordings/{call_id}")
def recording_download(call_id: str, inline: bool=False):
    from shakti.recordings import download_recording
    return download_recording(results.path_for("_recording_probe").parent,call_id,inline)

@app.post("/api/recordings/{call_id}")
async def recording_upload(call_id: str, request: Request):
    from shakti.recordings import save_recording
    try:
        existing=results.path_for(call_id).is_file()
    except ValueError:
        raise HTTPException(404,"Call not found")
    return await save_recording(results.path_for("_recording_probe").parent,call_id,request,existing)

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost") and not os.getenv("TESTER_PASSWORD"):
        raise SystemExit("Set TESTER_PASSWORD before opening the tester to other people.")
    uvicorn.run(app, host=host, port=int(os.getenv("PORT", "8000")))

import json

import httpx
import pytest

from shakti import results
from shakti.flow import CallInfo, FeedbackFlow


@pytest.fixture
def record(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "CALLS_DIR", tmp_path)
    monkeypatch.setenv("CRM_TARGET", "none")
    flow = FeedbackFlow(CallInfo("Prakash", "6512", call_id="call-1"))
    return {**flow.as_dict(), "started_at": "", "duration_seconds": 1,
            "transcript": [{"speaker": "customer", "text": "हाँ"}]}


async def test_call_is_saved_even_when_the_crm_fails(record, monkeypatch):
    monkeypatch.setenv("CRM_TARGET", "salesforce")
    monkeypatch.delenv("SALESFORCE_DOMAIN", raising=False)
    await results.finish(record, None)
    assert results.load_all()[0]["crm_status"] == "failed"


async def test_salesforce_upserts_on_the_call_id(record, monkeypatch):
    monkeypatch.setenv("CRM_TARGET", "salesforce")
    for key in ("DOMAIN", "CLIENT_ID", "CLIENT_SECRET"):
        monkeypatch.setenv(f"SALESFORCE_{key}", "https://sf.test")
    seen = []

    def reply(request):
        seen.append(request)
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "t", "instance_url": "https://sf.test"})
        return httpx.Response(201)

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        assert await results.send_to_crm(record, client) == "sent"
    assert seen[1].method == "PATCH" and seen[1].url.path.endswith("/Call_Id__c/call-1")
    assert json.loads(seen[1].content)["Complaint_Number__c"] == "6512"


async def test_webhook_gets_the_whole_call(record, monkeypatch):
    monkeypatch.setenv("CRM_TARGET", "webhook")
    monkeypatch.setenv("CRM_WEBHOOK_URL", "https://sap.test/calls")
    seen = []
    transport = httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200))
    async with httpx.AsyncClient(transport=transport) as client:
        assert await results.send_to_crm(record, client) == "sent"
    assert json.loads(seen[0].content)["transcript"]


def test_call_id_cannot_leave_the_folder():
    with pytest.raises(ValueError):
        results.path_for("../secret")

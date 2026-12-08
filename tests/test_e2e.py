"""
End-to-end tests against the running Docker stack (real n8n + demo model):

    docker compose up -d
    E2E_BASE_URL=http://localhost:8080 pytest tests/test_e2e.py -v

Skipped when E2E_BASE_URL is not set. GitHub Actions runs them on every push.
"""
import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest

BASE = os.environ.get("E2E_BASE_URL")
ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not BASE, reason="E2E_BASE_URL not set (needs docker compose up)")


def post(path, body):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def chat_url():
    wf = json.loads((ROOT / "workflows" / "website-chatbot.json").read_text())
    trigger = next(n for n in wf["nodes"] if n["type"].endswith("chatTrigger"))
    return f"/webhook/{trigger['webhookId']}/chat"


HIRING = json.loads((ROOT / "samples" / "hiring.json").read_text())
CLAIMS = json.loads((ROOT / "samples" / "claims.json").read_text())


@pytest.mark.parametrize("idx,decision", [(0, "shortlist"), (1, "human_review"), (2, "reject")])
def test_hiring_screener(idx, decision):
    status, r = post("/webhook/hiring-screener", {"job": HIRING["job"], "candidate": HIRING["candidates"][idx]})
    assert status == 200, r
    assert r["decision"] == decision
    assert r["application_id"].startswith("APP-")


def test_hiring_screener_rejects_bad_input():
    status, r = post("/webhook/hiring-screener", {"job": {}, "candidate": {}})
    assert status == 400 and "cv_text" in r["error"]


@pytest.mark.parametrize("sample", CLAIMS, ids=[c["expected_route"] for c in CLAIMS])
def test_claim_analyzer(sample):
    status, r = post("/webhook/claim-analyzer", sample["claim"])
    assert status == 200, r
    assert r["route"] == sample["expected_route"], r["reason"]


def test_chatbot_conversation_with_memory_and_tools():
    sid = "e2e-" + uuid.uuid4().hex[:8]
    send = lambda text: post(chat_url(), {"action": "sendMessage", "sessionId": sid, "chatInput": text})  # noqa: E731
    status, r = send("Does my home insurance cover a burst pipe?")
    assert status == 200 and "burst pipes" in r["output"], r
    status, r = send("What's the status of my claim?")
    assert "claim number" in r["output"].lower(), r
    status, r = send("It's CLM-100231")
    assert "Approved" in r["output"], r
    status, r = send("Can I speak to a real person?")
    assert "HND-" in r["output"], r


def test_chatbot_unknown_question_offers_a_human():
    sid = "e2e-" + uuid.uuid4().hex[:8]
    status, r = post(chat_url(), {"action": "sendMessage", "sessionId": sid, "chatInput": "Do you insure boats?"})
    assert status == 200
    assert "connect you" in r["output"] and "NO_MATCH" not in r["output"] and '"response"' not in r["output"], r

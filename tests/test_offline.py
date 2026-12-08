"""
Offline tests (no n8n, no Docker): the Code-node JavaScript runs through tests/harness.js
and the LLM step through the demo-mode server, exactly as in the workflows.

    python mock-llm/server.py &      # or let the fixture start it
    pytest tests/test_offline.py -q
"""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}/v1"


@pytest.fixture(scope="session", autouse=True)
def mock_llm():
    proc = subprocess.Popen([sys.executable, str(ROOT / "mock-llm" / "server.py")], env={"PORT": str(PORT)})
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield
    proc.terminate()


def harness(*args):
    out = subprocess.run(["node", str(ROOT / "tests" / "harness.js"), *args], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def run(kind, body):
    return json.loads(harness(kind, json.dumps(body), BASE))


# ------------------------------------------------------------------ workflows are importable
@pytest.mark.parametrize("name", ["hiring-screener", "insurance-claim-analyzer", "website-chatbot"])
def test_workflow_json_is_consistent(name):
    wf = json.loads((ROOT / "workflows" / f"{name}.json").read_text())
    names = {n["name"] for n in wf["nodes"]}
    assert len(names) == len(wf["nodes"]), "node names must be unique"
    for src, kinds in wf["connections"].items():
        assert src in names
        for outputs in kinds.values():
            for out in outputs:
                for c in out:
                    assert c["node"] in names, f"{src} -> missing node {c['node']}"
    # every LLM node has a model attached
    llm_nodes = [n["name"] for n in wf["nodes"] if n["type"].endswith(("chainLlm", "agent"))]
    model_targets = [c["node"] for s, k in wf["connections"].items() for o in k.get("ai_languageModel", []) for c in o]
    assert set(llm_nodes) <= set(model_targets)


def test_generated_json_is_up_to_date(tmp_path):
    """workflows/*.json must match workflows/src (run scripts/build_workflows.py)."""
    before = {p.name: p.read_text() for p in (ROOT / "workflows").glob("*.json")}
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_workflows.py")], check=True, capture_output=True)
    after = {p.name: p.read_text() for p in (ROOT / "workflows").glob("*.json")}
    assert before == after


# ------------------------------------------------------------------ hiring
HIRING = json.loads((ROOT / "samples" / "hiring.json").read_text())


@pytest.mark.parametrize("idx,decision", [(0, "shortlist"), (1, "human_review"), (2, "reject")])
def test_hiring_decisions(idx, decision):
    cand = HIRING["candidates"][idx]
    r = run("hiring", {"job": HIRING["job"], "candidate": cand})
    assert r["decision"] == decision
    assert 0 <= r["score"] <= 100
    assert r["candidate"]["name"] == cand["name"]


def test_hiring_rejection_is_never_automatic():
    r = run("hiring", {"job": HIRING["job"], "candidate": HIRING["candidates"][2]})
    assert "sign-off" in r["next_action"]


def test_hiring_validation():
    r = run("hiring", {"job": {"must_have": []}, "candidate": {"cv_text": "short"}})
    assert r["status"] == 400 and "cv_text" in r["error"]


# ------------------------------------------------------------------ claims
CLAIMS = json.loads((ROOT / "samples" / "claims.json").read_text())


@pytest.mark.parametrize("sample", CLAIMS, ids=[c["expected_route"] for c in CLAIMS])
def test_claim_routes(sample):
    r = run("claims", sample["claim"])
    assert r["route"] == sample["expected_route"], r["reason"]


def test_claim_payout_respects_limit_and_deductible():
    r = run("claims", CLAIMS[0]["claim"])  # $1,850 water damage, $500 deductible
    assert r["payout_estimate"] == 1850 - 500
    assert r["coverage_limit"] == 25000


def test_lapsed_policy_pays_nothing():
    r = run("claims", CLAIMS[3]["claim"])
    assert r["payout_estimate"] == 0 and r["route"] == "coverage_review"


def test_claim_validation():
    r = run("claims", {"policy_number": "POL-1001", "claimed_amount": "abc", "incident_date": "yesterday", "description": "x"})
    assert r["status"] == 400


# ------------------------------------------------------------------ chatbot agent loop
def agent_turn(history, user):
    """Minimal OpenAI tool-calling loop, the same contract n8n's AI Agent uses."""
    import urllib.request

    wf = json.loads((ROOT / "workflows" / "website-chatbot.json").read_text())
    agent = next(n for n in wf["nodes"] if n["name"] == "AI Agent")
    tools = [n for n in wf["nodes"] if n["type"].endswith("toolCode")]
    files = {"search_knowledge_base": "search_kb", "check_claim_status": "claim_status", "create_handoff_ticket": "handoff"}
    spec = [{"type": "function", "function": {"name": t["name"], "description": t["parameters"]["description"],
                                              "parameters": {"type": "object", "properties": {"input": {"type": "string"}}}}}
            for t in tools]
    msgs = [{"role": "system", "content": agent["parameters"]["options"]["systemMessage"]}] + history + [{"role": "user", "content": user}]
    used = []
    for _ in range(4):
        req = urllib.request.Request(BASE + "/chat/completions", json.dumps({"model": "x", "messages": msgs, "tools": spec}).encode(),
                                     {"Content-Type": "application/json"})
        msg = json.loads(urllib.request.urlopen(req).read())["choices"][0]["message"]
        msgs.append(msg)
        if not msg.get("tool_calls"):
            return msg["content"], used
        for tc in msg["tool_calls"]:
            name = tc["function"]["name"]
            used.append(name)
            result = harness("tool", files[name], json.loads(tc["function"]["arguments"])["input"])
            # same envelope n8n's AI Agent sends back to the model
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps([{"response": result}])})
    raise AssertionError("agent did not finish")


def test_chatbot_conversation():
    history = []
    expected_tools = [[], ["search_knowledge_base"], [], ["check_claim_status"], ["create_handoff_ticket"]]
    convo = json.loads((ROOT / "samples" / "chat.json").read_text())["conversation"]
    replies = []
    for text, tools in zip(convo, expected_tools):
        reply, used = agent_turn(history, text)
        assert used == tools, (text, used)
        history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        replies.append(reply)
    assert "burst pipes" in replies[1]
    assert "claim number" in replies[2].lower()
    assert "Approved" in replies[3]
    assert "HND-" in replies[4]


def test_chatbot_unknown_question_offers_human():
    reply, used = agent_turn([], "Do you insure boats?")
    assert used == ["search_knowledge_base"] and "connect you" in reply
    assert "NO_MATCH" not in reply and '"response"' not in reply

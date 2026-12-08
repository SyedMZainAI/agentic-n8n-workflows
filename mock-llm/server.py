"""
Demo-mode LLM: a tiny OpenAI-compatible server (/v1/chat/completions) so the n8n
workflows run end-to-end with no API key.

It is NOT a language model. It recognises the three workflows by a marker in their
system prompt and produces deterministic, rule-based answers in exactly the format
the real model is asked for (structured JSON, or tool calls for the chatbot agent).
Point the n8n "OpenAI" credential at https://api.openai.com/v1 with a real key to use
a real model instead — the workflows don't change.

    python mock-llm/server.py            # listens on :8000
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8000))


# ----------------------------------------------------------------------------- helpers
def text_of(msg) -> str:
    c = msg.get("content")
    if isinstance(c, list):
        return " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c or ""


def section(text: str, name: str) -> str:
    """Return the body of a '## name' markdown section."""
    m = re.search(rf"^##\s*{re.escape(name)}\s*$(.*?)(?=^##\s|\Z)", text, re.S | re.M | re.I)
    return m.group(1).strip() if m else ""


def field(text: str, name: str) -> str:
    m = re.search(rf"^{re.escape(name)}\s*:\s*(.+)$", text, re.M | re.I)
    return m.group(1).strip() if m else ""


def split_list(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,\n]", s) if x.strip()]


SYNONYMS = {
    "python": ["python", "pandas", "django", "fastapi", "flask"],
    "sql": ["sql", "postgres", "mysql", "bigquery", "snowflake"],
    "machine learning": ["machine learning", "ml ", "scikit", "xgboost", "model training"],
    "docker": ["docker", "container"],
    "kubernetes": ["kubernetes", "k8s"],
    "aws": ["aws", "amazon web services", "ec2", "s3", "lambda"],
    "javascript": ["javascript", "typescript", "node.js", "react"],
    "react": ["react", "next.js"],
    "communication": ["presented", "stakeholder", "communication", "mentored", "workshops"],
    "leadership": ["led ", "lead ", "managed a team", "head of", "mentored"],
    "n8n": ["n8n"],
    "llm": ["llm", "gpt", "openai", "langchain", "rag", "prompt"],
}


def evidence(cv: str, skill: str) -> str | None:
    low = cv.lower()
    for term in SYNONYMS.get(skill.lower(), [skill.lower()]):
        i = low.find(term)
        if i >= 0:
            start = low.rfind("\n", 0, i) + 1
            end = low.find("\n", i)
            return cv[start:end if end > 0 else None].strip(" -•\t")[:140]
    return None


def years_from_cv(cv: str) -> float:
    explicit = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\+?\s*years?", cv, re.I)]
    now = time.gmtime().tm_year
    spans = 0.0
    for a, b in re.findall(r"((?:19|20)\d{2})\s*[–\-—to]+\s*((?:19|20)\d{2}|present|now|current)", cv, re.I):
        end = now if not b[0].isdigit() else int(b)
        spans += max(0, end - int(a))
    return round(max([spans] + explicit), 1)


# ----------------------------------------------------------------------------- hiring
def hiring(prompt: str) -> dict:
    job = section(prompt, "Job")
    cv = section(prompt, "Candidate CV") or prompt
    must = split_list(field(job, "Must-have skills"))
    nice = split_list(field(job, "Nice-to-have skills"))
    name = field(prompt, "Candidate name") or (cv.strip().splitlines() or ["Unknown"])[0].strip("# ")
    matches, missing = [], []
    for s in must:
        ev = evidence(cv, s)
        (matches.append({"skill": s, "evidence": ev}) if ev else missing.append(s))
    nice_hit = [s for s in nice if evidence(cv, s)]
    years = years_from_cv(cv)
    min_years = float(re.sub(r"[^\d.]", "", field(job, "Minimum years of experience") or "0") or 0)
    concerns = []
    if years < min_years:
        concerns.append(f"{years:g} years of relevant experience vs {min_years:g} required")
    if re.search(r"gap|career break", cv, re.I):
        concerns.append("Career gap mentioned - confirm in interview")
    gaps = re.findall(r"(20\d{2})\s*[–\-—]+\s*(20\d{2})", cv)
    if len(gaps) >= 4 and all(int(b) - int(a) <= 1 for a, b in gaps):
        concerns.append("Several short tenures (1 year or less)")
    strengths = [f"{m['skill']}: {m['evidence']}" for m in matches[:3]]
    cover = len(matches) / max(1, len(must))
    fit = round(45 * cover + 25 * min(1, years / max(1, min_years or 1)) + 15 * (len(nice_hit) / max(1, len(nice))) + 15 * (not concerns))
    summary = (f"{name} covers {len(matches)}/{len(must)} must-have skills"
               + (f" (missing: {', '.join(missing)})" if missing else "")
               + f" with ~{years:g} years of experience.")
    return {
        "candidate_name": name,
        "years_experience": years,
        "must_have_matches": matches,
        "missing_must_haves": missing,
        "nice_to_have_matches": nice_hit,
        "strengths": strengths,
        "concerns": concerns,
        "fit_score": int(min(100, fit)),
        "summary": summary,
    }


# ----------------------------------------------------------------------------- claims
FRAUD_SIGNALS = [
    (r"\bcash\b", "Paid in cash / cash-only purchases claimed"),
    (r"no receipts?|lost the receipts?|don'?t have (the )?receipts?", "No receipts for high-value items"),
    (r"just (bought|purchased)|bought (it )?(last|this) week|days? before", "Items purchased shortly before the loss"),
    (r"no witness|nobody saw|no one saw", "No witnesses"),
    (r"can'?t remember|not sure (when|what)|don'?t recall", "Claimant unsure of key details"),
    (r"friend('s)? (garage|repaired|fixed)|my cousin('s)? (garage|shop)", "Repairs by an acquaintance's business"),
    (r"(policy|cover(age)?) (just )?started|new policy", "Loss soon after policy start"),
    (r"urgent|need the money (fast|now|quickly)|asap", "Pressure for fast payment"),
]


def claims(prompt: str) -> dict:
    desc = section(prompt, "Claim description") or prompt
    low = desc.lower()
    kinds = [("water_damage", r"water|leak|flood|pipe|burst"), ("theft", r"stolen|theft|burglar|broke in"),
             ("fire", r"fire|smoke|burn"), ("auto_collision", r"car|vehicle|collision|crash|rear-ended|bumper"),
             ("storm", r"storm|hail|wind|roof")]
    ctype = next((k for k, rx in kinds if re.search(rx, low)), "other")
    items = []
    for m in re.finditer(r"([A-Za-z][A-Za-z \-']{2,40}?)\s*(?:\(|-|:|—|costing|worth|valued at)?\s*\$\s?([\d,]+(?:\.\d\d)?)", desc):
        label = m.group(1).strip()
        while re.match(r"^(and|a|an|the|my|our|plus|also)\s+", label, re.I):
            label = re.sub(r"^\w+\s+", "", label)
        items.append({"item": label[:40], "amount": float(m.group(2).replace(",", ""))})
    fraud = [label for rx, label in FRAUD_SIGNALS if re.search(rx, low)]
    issues = []
    date_field = field(prompt, "Incident date")
    dates_in_text = re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", desc)
    if date_field and dates_in_text and date_field not in dates_in_text:
        issues.append(f"Description mentions {dates_in_text[0]} but the form says {date_field}")
    claimed = float(re.sub(r"[^\d.]", "", field(prompt, "Claimed amount") or "0") or 0)
    item_total = sum(i["amount"] for i in items)
    if items and claimed and abs(item_total - claimed) > 0.1 * claimed:
        issues.append(f"Itemised total ${item_total:,.0f} differs from claimed amount ${claimed:,.0f}")
    missing = []
    if ctype in ("theft",) and "police" not in low:
        missing.append("Police report number")
    if ctype == "auto_collision" and not re.search(r"other driver|third party|insurer|plate", low):
        missing.append("Other party's details")
    if not re.search(r"photo|picture|image", low):
        missing.append("Photos of the damage")
    sev = "high" if claimed >= 15000 else "medium" if claimed >= 3000 else "low"
    first = re.split(r"(?<=[.!?])\s", desc.strip())[0]
    qs = [f"Can you provide: {m.lower()}?" for m in missing] + (["Can you share purchase records for the listed items?"] if fraud else [])
    return {
        "claim_type": ctype,
        "incident_summary": first[:220],
        "claimed_items": items,
        "consistency_issues": issues,
        "fraud_indicators": fraud,
        "severity": sev,
        "missing_information": missing,
        "questions_for_claimant": qs[:4],
    }


# ----------------------------------------------------------------------------- chatbot (tool calling)
def unwrap_tool_result(text: str) -> str:
    """n8n returns tool output as JSON like [{"response": "..."}]; take the text out."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return text
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        for key in ("response", "output", "text", "result"):
            if isinstance(data.get(key), str):
                return data[key]
    return text if not isinstance(data, str) else data


def tool_param(tools, name):
    for t in tools or []:
        f = t.get("function", {})
        if f.get("name") == name:
            props = (f.get("parameters") or {}).get("properties") or {}
            return next(iter(props), "input")
    return "input"


TOOL_KEYS = {"search_knowledge_base": ("knowledge", "faq", "search"), "check_claim_status": ("status",),
             "create_handoff_ticket": ("handoff", "human", "ticket")}


def resolve_tools(tools) -> dict:
    """Map our logical tool names to whatever names the workflow gave them."""
    found = {}
    for t in tools or []:
        f = t.get("function", {})
        text = (f.get("name", "") + " " + f.get("description", "")).lower()
        for logical, keys in TOOL_KEYS.items():
            if logical not in found and any(k in text for k in keys):
                found[logical] = f.get("name")
                break
    return found


def chatbot(messages, tools) -> dict:
    names = resolve_tools(tools)
    tool_names = list(names)
    last = messages[-1]
    users = [text_of(m) for m in messages if m.get("role") == "user"]
    user = users[-1] if users else ""

    if last.get("role") == "tool":
        result = unwrap_tool_result(text_of(last))
        actual = next((tc["function"]["name"] for m in reversed(messages) if m.get("role") == "assistant"
                       for tc in (m.get("tool_calls") or []) if tc.get("id") == last.get("tool_call_id")), "")
        name = next((k for k, v in names.items() if v == actual), actual)
        if name == "check_claim_status":
            return {"content": result.split(" (last updated")[0] + ". Anything else I can help with?"}
        if name == "create_handoff_ticket":
            t = re.search(r"HND-\d+", result)
            return {"content": f"I've created ticket {t.group(0) if t else ''} for our team. Someone will contact you "
                               "within 1 business day (Mon-Fri 9:00-18:00)."}
        if result.startswith("NO_MATCH"):
            return {"content": "I'm sorry, I don't have information about that. Would you like me to connect you with "
                               "someone from our team?"}
        return {"content": result.split("\n")[0] + "\n\nIs there anything else you'd like to know?"}

    low = user.lower()
    claim_id = re.search(r"\bCLM-\d{4,}\b", user, re.I)
    if claim_id and "check_claim_status" in tool_names:
        return call("check_claim_status", tools, claim_id.group(0).upper())
    if re.search(r"status of my claim|claim status|where is my claim|my claim", low):
        return {"content": "Sure, I can check that. What's your claim number? It looks like CLM-123456."}
    if re.search(r"human|real person|agent|speak to|talk to|call me|complain|complaint|cancel my policy", low) and "create_handoff_ticket" in tool_names:
        history = " | ".join(users[-3:])
        return call("create_handoff_ticket", tools, history)
    if re.fullmatch(r"\s*(hi|hello|hey|salam|good (morning|afternoon|evening))[!. ]*", low):
        return {"content": "Hi! I'm the Cedarline virtual assistant. I can answer questions about cover, "
                           "check a claim's status, or connect you with our team. How can I help?"}
    if "search_knowledge_base" in tool_names:
        return call("search_knowledge_base", tools, user)
    return {"content": "Could you tell me a bit more about what you need?"}


def call(logical, tools, value):
    name = resolve_tools(tools).get(logical, logical)
    return {"tool_calls": [{"id": "call_" + uuid.uuid4().hex[:12], "type": "function",
                            "function": {"name": name, "arguments": json.dumps({tool_param(tools, name): value})}}]}


# ----------------------------------------------------------------------------- dispatch
def respond(body: dict) -> dict:
    messages = body.get("messages") or []
    system = " ".join(text_of(m) for m in messages if m.get("role") == "system")
    prompt = "\n".join(text_of(m) for m in messages if m.get("role") in ("user", "human"))
    if "HIRING_SCREENER" in system or "HIRING_SCREENER" in prompt:
        return {"content": json.dumps({"output": hiring(prompt)})}
    if "CLAIMS_ANALYZER" in system or "CLAIMS_ANALYZER" in prompt:
        return {"content": json.dumps({"output": claims(prompt)})}
    return chatbot(messages, body.get("tools"))


def completion(body, msg):
    finish = "tool_calls" if msg.get("tool_calls") else "stop"
    message = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        message["tool_calls"] = msg["tool_calls"]
    return {
        "id": "chatcmpl-" + uuid.uuid4().hex[:16], "object": "chat.completion", "created": int(time.time()),
        "model": body.get("model", "demo-model"),
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def stream_chunks(body, msg):
    base = {"id": "chatcmpl-" + uuid.uuid4().hex[:16], "object": "chat.completion.chunk",
            "created": int(time.time()), "model": body.get("model", "demo-model")}
    delta = {"role": "assistant"}
    if msg.get("tool_calls"):
        delta["tool_calls"] = [dict(tc, index=i) for i, tc in enumerate(msg["tool_calls"])]
    else:
        delta["content"] = msg.get("content", "")
    yield dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": None}])
    yield dict(base, choices=[{"index": 0, "delta": {}, "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop"}])


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [{"id": "demo-model", "object": "model", "owned_by": "demo"}]})
        if self.path in ("/", "/health"):
            return self._json(200, {"status": "ok", "mode": "demo"})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._json(404, {"error": {"message": f"{self.path} not supported in demo mode"}})
        if os.environ.get("MOCK_LLM_LOG"):
            print("request tools:", [t.get("function", {}).get("name") for t in body.get("tools") or []], flush=True)
        try:
            msg = respond(body)
        except Exception as exc:  # never crash the workflow because of the mock
            msg = {"content": json.dumps({"output": {}}) if "output" in str(body)[:0] else f"(demo model error: {exc})"}
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk in stream_chunks(body, msg):
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self._json(200, completion(body, msg))

    def log_message(self, fmt, *args):
        if os.environ.get("MOCK_LLM_LOG"):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    print(f"demo LLM listening on :{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

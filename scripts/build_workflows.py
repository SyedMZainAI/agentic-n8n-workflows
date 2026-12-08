"""
Builds the importable n8n workflow JSON files in workflows/ from the readable sources in
workflows/src/ (the JavaScript of every Code node / Code tool lives in its own .js file).

    python scripts/build_workflows.py

Re-run after editing a .js file. The generated JSON is committed, so users can import
the workflows without running this script.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "workflows" / "src"
OUT = ROOT / "workflows"

CRED = {"openAiApi": {"id": "cedarDemoOpenAi1", "name": "OpenAI"}}
MODEL = {"__rl": True, "mode": "list", "value": "gpt-6.1-terra"}


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "agentic-n8n-workflows/" + seed))


def js(path: str) -> str:
    return (SRC / path).read_text()


def node(name, type_, version, pos, params=None, **extra):
    n = {"parameters": params or {}, "id": uid(name + type_), "name": name, "type": type_,
         "typeVersion": version, "position": list(pos)}
    n.update(extra)
    return n


def sticky(name, pos, w, h, content, color=7):
    return node(name, "n8n-nodes-base.stickyNote", 1, pos,
                {"content": content, "height": h, "width": w, "color": color})


def webhook(name, path, pos):
    return node(name, "n8n-nodes-base.webhook", 2.1, pos,
                {"httpMethod": "POST", "path": path, "responseMode": "responseNode",
                 "options": {"allowedOrigins": "*"}}, webhookId=uid("webhook-" + path))


def code(name, src, pos):
    return node(name, "n8n-nodes-base.code", 2, pos, {"jsCode": js(src)})


def is_valid(name, pos):
    return node(name, "n8n-nodes-base.if", 2.2, pos, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{"id": uid(name + "c"), "leftValue": "={{ $json.valid }}", "rightValue": "",
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {}})


def respond(name, pos, code_=200, body="={{ $json }}"):
    return node(name, "n8n-nodes-base.respondToWebhook", 1.5, pos,
                {"respondWith": "json", "responseBody": body, "options": {"responseCode": code_}})


def model(name, pos):
    return node(name, "@n8n/n8n-nodes-langchain.lmChatOpenAi", 1.2, pos,
                {"model": MODEL, "options": {"temperature": 0}}, credentials=CRED)


def parser(name, pos, example: dict):
    return node(name, "@n8n/n8n-nodes-langchain.outputParserStructured", 1.3, pos,
                {"jsonSchemaExample": json.dumps(example, indent=2)})


def chain(name, pos, system: str):
    return node(name, "@n8n/n8n-nodes-langchain.chainLlm", 1.9, pos, {
        "promptType": "define", "text": "={{ $json.prompt }}", "hasOutputParser": True,
        "messages": {"messageValues": [{"message": system}]}})


def router(name, pos, field, routes):
    values = []
    for key, label in routes:
        values.append({
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
                "conditions": [{"id": uid(name + key), "leftValue": "={{ $json." + field + " }}", "rightValue": key,
                                "operator": {"type": "string", "operation": "equals"}}],
                "combinator": "and"},
            "renameOutput": True, "outputKey": label})
    return node(name, "n8n-nodes-base.switch", 3.2, pos, {"rules": {"values": values}, "options": {}})


def slack(name, pos, channel, text):
    return node(name, "n8n-nodes-base.slack", 2.3, pos, {
        "select": "channel", "channelId": {"__rl": True, "value": channel, "mode": "name"},
        "text": text, "otherOptions": {}}, disabled=True)


def gmail(name, pos, to, subject, message):
    return node(name, "n8n-nodes-base.gmail", 2.1, pos, {
        "sendTo": to, "subject": subject, "emailType": "text", "message": message, "options": {}}, disabled=True)


def http(name, pos, url):
    return node(name, "n8n-nodes-base.httpRequest", 4.2, pos, {
        "method": "POST", "url": url, "sendBody": True, "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify($json) }}", "options": {}}, disabled=True)


def link(conns, a, b, out=0, kind="main", inp=0):
    lst = conns.setdefault(a, {}).setdefault(kind, [])
    while len(lst) <= out:
        lst.append([])
    lst[out].append({"node": b, "type": kind, "index": inp})


def workflow(wid, name, nodes, conns, description):
    return {"id": wid, "name": name, "active": False, "nodes": nodes, "connections": conns,
            "settings": {"executionOrder": "v1", "saveManualExecutions": True},
            "pinData": {}, "meta": {"templateCredsSetupCompleted": True, "description": description}}


# ============================================================================ 1. hiring
def hiring():
    sys_prompt = (
        "HIRING_SCREENER\n"
        "You are an experienced technical recruiter screening a CV against a job's requirements.\n"
        "Rules:\n"
        "- Only count a skill as matched if the CV contains concrete evidence (a role, project or tool use). Quote that evidence briefly.\n"
        "- Estimate years of relevant professional experience from the CV's dates.\n"
        "- Ignore name, gender, age, nationality, photo, marital status and any other protected characteristic.\n"
        "- fit_score (0-100) is your overall judgement of fit for this role.\n"
        "- Be concise and factual. Do not invent experience that is not in the CV.")
    example = {
        "candidate_name": "Jane Doe", "years_experience": 4,
        "must_have_matches": [{"skill": "Python", "evidence": "Built ETL pipelines in Python at Acme (2021-2024)"}],
        "missing_must_haves": ["Kubernetes"], "nice_to_have_matches": ["AWS"],
        "strengths": ["Strong data engineering background"], "concerns": ["No production Kubernetes experience"],
        "fit_score": 72, "summary": "One-sentence summary of the candidate's fit.",
    }
    N = [
        sticky("Note: intake", (-80, -420), 680, 780,
               "## 1. Intake\nApplications arrive from the careers page / ATS as JSON.\nInvalid requests get a **400** with the reason.", 7),
        sticky("Note: AI", (620, -420), 400, 780,
               "## 2. AI screening\nThe model reads the CV and extracts **evidence** per must-have skill.\nOutput is forced into a fixed JSON schema.\nProtected characteristics are ignored.", 5),
        sticky("Note: decide", (1040, -420), 820, 780,
               "## 3. Decide & route\nScoring rules live in **code**, not in the prompt: auditable and identical for every candidate.\n\n* **Shortlist** → interview invite\n* **Human review** → recruiter queue\n* **Reject** → queued for recruiter sign-off, never sent automatically\n\n_Gmail / Slack steps are disabled until you add your own credentials._", 4),
        webhook("Webhook: new application", "hiring-screener", (0, 0)),
        code("Normalize application", "hiring/normalize.js", (220, 0)),
        is_valid("Valid request?", (440, 0)),
        respond("Respond 400", (440, 220), 400, "={{ { error: $json.error } }}"),
        chain("AI: screen CV", (700, 0), sys_prompt),
        model("OpenAI Chat Model", (680, 220)),
        parser("Screening schema", (880, 220), example),
        code("Score & decide", "hiring/decide.js", (1100, 0)),
        respond("Respond with result", (1340, -160)),
        router("Route by decision", (1340, 100), "decision",
               [("shortlist", "Shortlist"), ("human_review", "Human review"), ("reject", "Reject")]),
        gmail("Send interview invite", (1640, -100), "={{ $json.candidate.email }}",
              "=Interview invitation: {{ $json.job_title }}",
              "=Hi {{ $json.candidate.name }},\n\nThanks for applying for {{ $json.job_title }}. We'd love to schedule a 30-minute interview. Please pick a time here: https://cal.example/recruiting\n\nBest regards,\nThe Recruiting Team"),
        slack("Notify recruiter", (1640, 100), "#recruiting-review",
              "=:mag: *{{ $json.candidate.name }}* for *{{ $json.job_title }}* needs review (score {{ $json.score }}).\n{{ $json.reason }}\n{{ $json.summary }}"),
        slack("Queue rejection for sign-off", (1640, 300), "#recruiting-review",
              "=:x: Suggested rejection: *{{ $json.candidate.name }}* for *{{ $json.job_title }}* (score {{ $json.score }}). {{ $json.reason }}. Approve before any email is sent."),
    ]
    C = {}
    link(C, "Webhook: new application", "Normalize application")
    link(C, "Normalize application", "Valid request?")
    link(C, "Valid request?", "AI: screen CV", 0)
    link(C, "Valid request?", "Respond 400", 1)
    link(C, "OpenAI Chat Model", "AI: screen CV", kind="ai_languageModel")
    link(C, "Screening schema", "AI: screen CV", kind="ai_outputParser")
    link(C, "AI: screen CV", "Score & decide")
    link(C, "Score & decide", "Respond with result")
    link(C, "Score & decide", "Route by decision")
    link(C, "Route by decision", "Send interview invite", 0)
    link(C, "Route by decision", "Notify recruiter", 1)
    link(C, "Route by decision", "Queue rejection for sign-off", 2)
    return workflow("HiringScreener01", "AI Hiring Screener", N, C,
                    "Screens CVs against a job's must-have skills with an LLM, scores them with auditable rules and routes to shortlist / human review / reject.")


# ============================================================================ 2. claims
def claims():
    sys_prompt = (
        "CLAIMS_ANALYZER\n"
        "You are an insurance claims analyst. Read the claim and extract facts; do not decide payment.\n"
        "- claim_type: one of water_damage, theft, fire, storm, auto_collision, other.\n"
        "- List each claimed item with its amount if amounts are given.\n"
        "- consistency_issues: contradictions inside the claim (dates, amounts, sequence of events).\n"
        "- fraud_indicators: only concrete red flags present in the text (e.g. no receipts for expensive items, items bought days before the loss, pressure for fast payment). Never infer fraud from the claimant's name, nationality or writing style.\n"
        "- missing_information and questions_for_claimant: what an adjuster would need next.")
    example = {
        "claim_type": "water_damage", "incident_summary": "A burst pipe under the kitchen sink flooded the kitchen.",
        "claimed_items": [{"item": "Laminate flooring", "amount": 2400}],
        "consistency_issues": [], "fraud_indicators": [], "severity": "medium",
        "missing_information": ["Plumber's report"], "questions_for_claimant": ["Can you share the plumber's invoice?"],
    }
    N = [
        sticky("Note: intake", (-80, -480), 680, 840,
               "## 1. Intake + policy rules\nDeterministic checks first: policy found and active on the incident date, early loss after policy start, claim frequency, late reporting.", 7),
        sticky("Note: AI", (620, -480), 400, 840,
               "## 2. AI analysis\nThe model reads the free-text description: claim type, itemised amounts, contradictions, red flags, missing documents and follow-up questions.", 5),
        sticky("Note: triage", (1040, -480), 820, 1100,
               "## 3. Triage\nRisk score = policy-rule weights + AI red flags. Payout estimate = min(claim, cover limit) − deductible.\n\n* **Fast track** → approve & pay (low risk, ≤ $5k, complete)\n* **Adjuster review** → claims team\n* **SIU referral** → fraud investigators\n* **Coverage review** → humans confirm before any denial\n\n_Integration steps are disabled until you add credentials._", 4),
        webhook("Webhook: new claim", "claim-analyzer", (0, 0)),
        code("Validate & check policy", "claims/validate.js", (220, 0)),
        is_valid("Valid claim?", (440, 0)),
        respond("Respond 400", (440, 220), 400, "={{ { error: $json.error } }}"),
        chain("AI: analyze claim", (700, 0), sys_prompt),
        model("OpenAI Chat Model", (680, 220)),
        parser("Claim schema", (880, 220), example),
        code("Risk, payout & route", "claims/triage.js", (1100, 0)),
        respond("Respond with assessment", (1340, -160)),
        router("Route claim", (1340, 120), "route", [("fast_track", "Fast track"), ("adjuster_review", "Adjuster"),
                                                     ("siu_referral", "SIU referral"), ("coverage_review", "Coverage review")]),
        http("Approve & schedule payment", (1640, -140), "https://claims.example.com/api/payments"),
        slack("Assign adjuster", (1640, 60), "#claims-adjusters",
              "=:clipboard: {{ $json.claim_ref }} ({{ $json.claim_type }}, ${{ $json.claimed_amount }}) needs an adjuster. {{ $json.reason }}"),
        gmail("Refer to SIU", (1640, 260), "siu@insurer.example", "=SIU referral {{ $json.claim_ref }} (risk {{ $json.risk_score }})",
              "=Claim {{ $json.claim_ref }} on policy {{ $json.policy_number }} scored {{ $json.risk_score }}/100.\nFlags: {{ $json.fraud_indicators.join('; ') }}\nReason: {{ $json.reason }}"),
        slack("Coverage review", (1640, 460), "#claims-coverage",
              "=:warning: {{ $json.claim_ref }}: {{ $json.reason }}. Please confirm before any denial letter."),
    ]
    C = {}
    link(C, "Webhook: new claim", "Validate & check policy")
    link(C, "Validate & check policy", "Valid claim?")
    link(C, "Valid claim?", "AI: analyze claim", 0)
    link(C, "Valid claim?", "Respond 400", 1)
    link(C, "OpenAI Chat Model", "AI: analyze claim", kind="ai_languageModel")
    link(C, "Claim schema", "AI: analyze claim", kind="ai_outputParser")
    link(C, "AI: analyze claim", "Risk, payout & route")
    link(C, "Risk, payout & route", "Respond with assessment")
    link(C, "Risk, payout & route", "Route claim")
    for i, n in enumerate(["Approve & schedule payment", "Assign adjuster", "Refer to SIU", "Coverage review"]):
        link(C, "Route claim", n, i)
    return workflow("ClaimAnalyzer001", "AI Insurance Claim Analyzer", N, C,
                    "Combines policy rules with LLM reading of the claim to score fraud risk, estimate payout and route to fast-track / adjuster / SIU / coverage review.")


# ============================================================================ 3. chatbot
CHAT_WEBHOOK_ID = uid("chatbot-trigger")


def chatbot():
    system = (
        "You are the virtual assistant of Cedarline Insurance (a fictional company), chatting on its website.\n"
        "- Answer questions ONLY with information returned by the search_knowledge_base tool. Never make up prices, cover or policy terms.\n"
        "- For a claim's status, use check_claim_status with the claim number (format CLM-123456). Ask for it if you don't have it.\n"
        "- If the customer asks for a person, wants to complain or cancel, or the knowledge base has no answer, use create_handoff_ticket and give them the ticket number.\n"
        "- Never ask for passwords or full card numbers.\n"
        "- Keep answers short and friendly (2-4 sentences).")
    tools = [
        ("search_knowledge_base", "search_knowledge_base",
         "Search Cedarline's help centre / FAQ. Input: the customer's question in plain words.", "chatbot/search_kb.js", (760, 260)),
        ("check_claim_status", "check_claim_status",
         "Look up the status of an insurance claim. Input: the claim number, e.g. CLM-100231.", "chatbot/claim_status.js", (920, 260)),
        ("create_handoff_ticket", "create_handoff_ticket",
         "Create a ticket so a human agent contacts the customer. Input: a one-line summary of what the customer needs.", "chatbot/handoff.js", (1080, 260)),
    ]
    N = [
        sticky("Note: chatbot", (180, -220), 1040, 640,
               "## Website chatbot (AI agent)\nEmbedded on the website via the n8n chat widget.\n\n* **Memory**: remembers the last 10 messages of each visitor session\n* **Tools**: FAQ search, claim-status lookup, human handoff\n* Answers only from tool results, so it can't make up policy terms", 6),
        node("When chat message received", "@n8n/n8n-nodes-langchain.chatTrigger", 1.1, (240, 0),
             {"public": True, "mode": "webhook",
              "options": {"allowedOrigins": "*", "responseMode": "lastNode"}}, webhookId=CHAT_WEBHOOK_ID),
        node("AI Agent", "@n8n/n8n-nodes-langchain.agent", 3.1, (560, 0),
             {"promptType": "auto", "options": {"systemMessage": system, "maxIterations": 6, "enableStreaming": False}}),
        model("OpenAI Chat Model", (440, 260)),
        node("Conversation memory", "@n8n/n8n-nodes-langchain.memoryBufferWindow", 1.3, (600, 260),
             {"contextWindowLength": 10}),
    ]
    C = {}
    link(C, "When chat message received", "AI Agent")
    link(C, "OpenAI Chat Model", "AI Agent", kind="ai_languageModel")
    link(C, "Conversation memory", "AI Agent", kind="ai_memory")
    for title, _tname, desc, src, pos in tools:
        N.append(node(title, "@n8n/n8n-nodes-langchain.toolCode", 1.3, pos,
                      # n8n >= 1.2 of the Code tool names the tool after the node title
                      {"description": desc, "language": "javaScript", "jsCode": js(src)}))
        link(C, title, "AI Agent", kind="ai_tool")
    return workflow("WebsiteChatbot01", "AI Website Chatbot", N, C,
                    "Customer-service AI agent with memory and tools (FAQ search, claim status, human handoff), embeddable on any website.")


def main():
    for fname, wf in (("hiring-screener.json", hiring()), ("insurance-claim-analyzer.json", claims()),
                      ("website-chatbot.json", chatbot())):
        (OUT / fname).write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n")
        print("wrote", OUT / fname, f"({len(wf['nodes'])} nodes)")
    (ROOT / "portal" / "config.js").write_text(
        "// generated by scripts/build_workflows.py\n"
        f"window.N8N_CHAT_WEBHOOK = '/webhook/{CHAT_WEBHOOK_ID}/chat';\n")


if __name__ == "__main__":
    main()

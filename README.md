# Agentic n8n Workflows

Production-style n8n automations that replace manual review: a **hiring screener**, an **insurance claim analyzer**
and a **website chatbot** (AI agent with memory and tools).

![n8n](https://img.shields.io/badge/n8n-3.x-EA4B71?logo=n8n&logoColor=white)
![AI Agents](https://img.shields.io/badge/AI%20Agents-LangChain-1C3C3C)
![OpenAI compatible](https://img.shields.io/badge/LLM-OpenAI%20compatible-412991)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)
![tests](https://github.com/SyedMZainAI/agentic-n8n-workflows/actions/workflows/e2e.yml/badge.svg)

> **About this repository:** the original versions of these automations were built for and run in **production on
> real data** (job applications, insurance claims and live website chats). Those workflows, integrations and data
> are confidential, so they are not published here.
>
> This repo is a **public demo re-implementation** of the same designs, written so anyone can import and run them.
> All candidates, policies, claims and the company "Cedarline Insurance" are **fictional**.

![Demo](docs/demo.gif)

▶️ [Full demo video (MP4)](docs/demo.mp4) · all screenshots below come from a **real n8n run** in GitHub Actions

## The workflows

### 1. AI Hiring Screener: `workflows/hiring-screener.json`

![Hiring screener in n8n](docs/canvas-hiring.png)

**Webhook → validate → LLM extracts evidence → rule-based score → route**

- The LLM reads the CV and returns, for every must-have skill, **the evidence it found** (or marks it missing),
  plus years of experience, strengths and concerns, forced into a fixed JSON schema.
- Scoring and thresholds stay in a **Code node, not in the prompt**, so every candidate is judged by the same
  auditable rule: 50% must-have coverage + 30% AI fit + 20% experience.
- **Shortlist** → interview invite · **Human review** → recruiter Slack queue · **Reject** → queued for recruiter
  sign-off. Rejections are **never sent automatically**.
- The prompt tells the model to ignore name, gender, age, nationality and other protected characteristics.

### 2. AI Insurance Claim Analyzer: `workflows/insurance-claim-analyzer.json`

![Claim analyzer in n8n](docs/canvas-claims.png)

<details><summary>A successful execution (green = the path the claim took)</summary>

![Claim execution](docs/execution-claims.png)
</details>

**Webhook → policy rules → LLM reads the claim → risk + payout → route**

- **Deterministic checks first:** policy exists and was active on the incident date, loss soon after policy
  start, claim frequency in the last 12 months, late reporting.
- **The LLM reads the free-text description:** claim type, itemised amounts, contradictions, concrete fraud
  indicators, missing documents and follow-up questions for the claimant.
- **Risk score** = rule weights + AI red flags. **Payout estimate** = min(claim, cover limit) − deductible.
- **Fast track** (low risk, ≤ $5k, complete) → payment API · **Adjuster review** · **SIU referral** (fraud team) ·
  **Coverage review** (humans confirm before any denial letter).

### 3. AI Website Chatbot: `workflows/website-chatbot.json`

![Website chatbot in n8n](docs/canvas-chatbot.png)

**Chat trigger → AI Agent + memory + 3 tools**

- `search_knowledge_base`: the agent may only answer from the FAQ, so it can't make up prices or policy terms.
- `check_claim_status`: looks up a claim number, and asks for one if the customer didn't give it.
- `create_handoff_ticket`: hands over to a human for complaints, cancellations, or anything the FAQ can't answer.
- Window memory keeps each visitor's last 10 messages. It works with n8n's embeddable chat widget or any front end
  (the demo portal uses the chat webhook directly).

### Demo portal

| Hiring screener | Claim analyzer | Chatbot |
|---|---|---|
| ![](docs/portal-hiring.png) | ![](docs/portal-claims.png) | ![](docs/portal-chatbot.png) |

## Run it (one command)

```bash
git clone https://github.com/SyedMZainAI/agentic-n8n-workflows.git
cd agentic-n8n-workflows
docker compose up -d
```

| URL | What |
|---|---|
| <http://localhost:8080> | Demo portal: hiring form, claim form, chat widget |
| <http://localhost:5678> | n8n editor: create the owner account, then open the 3 workflows and their executions |

A one-shot `setup` container imports the credential and the three workflows and **publishes** them, so the webhooks
are live as soon as n8n starts.

### Demo mode vs a real model

With no API key, the workflows talk to `mock-llm/`, a small **OpenAI-compatible demo model** (rule-based and
deterministic) so everything works offline and in CI. **It is not an AI model.** It only returns answers in the
same formats the real model is asked for: JSON matching the schemas, and tool calls for the agent.

To use a real model:

```bash
cp .env.example .env          # set OPENAI_API_KEY=sk-...
docker compose down -v && docker compose up -d
```

Any OpenAI-compatible endpoint works (set `OPENAI_BASE_URL`). The model is set in each **OpenAI Chat Model**
node (default `gpt-6.1-terra`).

### Import into your own n8n instead

1. In n8n: **Workflows → Import from file** → pick a file from `workflows/`.
2. Create an **OpenAI** credential and select it in the *OpenAI Chat Model* node.
3. Gmail / Slack / HTTP steps ship **disabled**. Connect your accounts and enable them.
4. **Publish** the workflow.

## API

```bash
curl -X POST http://localhost:8080/webhook/hiring-screener -H 'Content-Type: application/json' -d '{
  "job": {"title": "AI Automation Engineer", "must_have": ["Python","n8n","LLM","SQL"], "min_years": 3},
  "candidate": {"name": "Sara Malik", "email": "sara@example.com", "cv_text": "…plain-text CV…"}}'

curl -X POST http://localhost:8080/webhook/claim-analyzer -H 'Content-Type: application/json' -d '{
  "policy_number": "POL-1001", "incident_date": "2026-11-28", "claimed_amount": 1850,
  "description": "A pipe under the kitchen sink burst overnight…"}'
```

The chatbot is available at `/webhook/<chat-trigger-id>/chat` (see `portal/config.js`), with body
`{"action": "sendMessage", "sessionId": "...", "chatInput": "..."}`. Invalid requests get HTTP **400** with a reason.

## Tests

| Suite | What it covers | Runs |
|---|---|---|
| `tests/test_offline.py` | Workflow JSON consistency; Code-node logic run through `tests/harness.js` with the demo model; the agent's tool-calling loop over a scripted conversation | every push, no Docker needed |
| `tests/test_e2e.py` | The **real n8n** stack in Docker: all sample candidates and claims through the webhooks, plus a multi-turn chat that uses memory and all three tools | every push ([e2e workflow](.github/workflows/e2e.yml)) |

```bash
pytest tests/test_offline.py -q                                   # needs Python + Node
docker compose up -d && E2E_BASE_URL=http://localhost:8080 pytest tests/test_e2e.py -v
```

The screenshots and video above are recorded by the same GitHub workflow from a real n8n run.

## Project structure

```
├── workflows/
│   ├── hiring-screener.json            importable n8n workflows (generated)
│   ├── insurance-claim-analyzer.json
│   ├── website-chatbot.json
│   └── src/                            JavaScript of every Code node / Code tool, readable and testable
├── scripts/
│   ├── build_workflows.py              src/ → workflow JSON (layout, prompts, schemas, routing)
│   ├── setup.sh                        imports credential + workflows and publishes them
│   └── capture.py                      records README screenshots / video
├── mock-llm/server.py                  OpenAI-compatible demo model
├── portal/                             demo web page + nginx proxy for the webhooks
├── samples/                            fictional candidates, claims, chat script
├── tests/                              offline + end-to-end tests
└── docker-compose.yml
```

## Design notes

- **LLM for reading, code for deciding.** The model extracts facts and evidence. Thresholds, weights and routing
  are plain code, so outcomes are consistent, explainable and easy to change.
- **Humans stay in the loop** for every negative outcome (rejection, denial, fraud referral).
- **Structured outputs everywhere.** Each LLM call is bound to a JSON schema, so downstream nodes never parse
  free text.
- **Fails safely.** Input validation returns 400s, and integrations are isolated in their own branches, so a Slack
  outage can't block the API response.

## License

MIT

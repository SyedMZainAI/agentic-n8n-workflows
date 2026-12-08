#!/bin/sh
# One-shot setup (runs before n8n starts, see docker-compose.yml):
#   1. creates the "OpenAI" credential: real OpenAI if OPENAI_API_KEY is set, else demo mode
#   2. imports the three workflows
#   3. publishes (activates) them so their webhooks / chat endpoint are live
set -e

if [ -n "$OPENAI_API_KEY" ]; then
  KEY="$OPENAI_API_KEY"; URL="${OPENAI_BASE_URL:-https://api.openai.com/v1}"; MODE="OpenAI"
else
  KEY="demo-mode"; URL="http://mock-llm:8000/v1"; MODE="demo mode (no API key)"
fi
cat > /tmp/credentials.json <<JSON
[{"id":"cedarDemoOpenAi1","name":"OpenAI","type":"openAiApi","data":{"apiKey":"$KEY","url":"$URL"}}]
JSON
echo "LLM: $MODE -> $URL"

n8n import:credentials --input=/tmp/credentials.json
rm -f /tmp/credentials.json
n8n import:workflow --separate --input=/workflows
for id in HiringScreener01 ClaimAnalyzer001 WebsiteChatbot01; do
  n8n publish:workflow --id="$id"
done
echo "setup complete"

// Offline harness: runs the workflows' Code-node JavaScript exactly as n8n would see it
// (same $json / $() / query variables), with the LLM step served by any OpenAI-compatible
// endpoint (the demo-mode server by default). Lets the logic be tested without n8n.
//
//   node tests/harness.js hiring  '<json body>'  [http://localhost:8000/v1]
//   node tests/harness.js claims  '<json body>'
//   node tests/harness.js tool search_kb 'does home cover burst pipes'
const fs = require('fs');
const path = require('path');
const SRC = path.join(__dirname, '..', 'workflows', 'src');
const WF = path.join(__dirname, '..', 'workflows');

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
async function runCode(file, $json, nodes = {}) {
  const fn = new AsyncFunction('$json', '$', fs.readFileSync(path.join(SRC, file), 'utf8'));
  const $ = (name) => ({ item: { json: nodes[name] } });
  const out = await fn($json, $);
  return out[0].json;
}
async function runTool(file, query) {
  const fn = new AsyncFunction('query', fs.readFileSync(path.join(SRC, file), 'utf8'));
  return fn(query);
}
function systemPrompt(wfFile, nodeName) {
  const wf = JSON.parse(fs.readFileSync(path.join(WF, wfFile), 'utf8'));
  const n = wf.nodes.find((x) => x.name === nodeName);
  return n.parameters.messages.messageValues[0].message;
}
async function llm(base, system, prompt) {
  const r = await fetch(base + '/chat/completions', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model: 'demo', messages: [{ role: 'system', content: system }, { role: 'user', content: prompt }] }),
  });
  const j = await r.json();
  return JSON.parse(j.choices[0].message.content);
}

(async () => {
  const [kind, arg, base = 'http://localhost:8000/v1'] = process.argv.slice(2);
  if (kind === 'tool') {
    console.log(await runTool(`chatbot/${arg}.js`, process.argv[4] ?? ''));
    return;
  }
  const body = JSON.parse(arg);
  if (kind === 'hiring') {
    const norm = await runCode('hiring/normalize.js', { body });
    if (!norm.valid) return console.log(JSON.stringify({ status: 400, error: norm.error }));
    const ai = await llm(base, systemPrompt('hiring-screener.json', 'AI: screen CV'), norm.prompt);
    console.log(JSON.stringify(await runCode('hiring/decide.js', ai, { 'Normalize application': norm })));
  } else if (kind === 'claims') {
    const v = await runCode('claims/validate.js', { body });
    if (!v.valid) return console.log(JSON.stringify({ status: 400, error: v.error }));
    const ai = await llm(base, systemPrompt('insurance-claim-analyzer.json', 'AI: analyze claim'), v.prompt);
    console.log(JSON.stringify(await runCode('claims/triage.js', ai, { 'Validate & check policy': v })));
  }
})().catch((e) => { console.error(e); process.exit(1); });

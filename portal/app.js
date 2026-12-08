// Demo portal: each tab posts to a live n8n webhook (proxied by nginx at /webhook/...)
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (n) => '$' + Number(n || 0).toLocaleString('en-US', { maximumFractionDigits: 0 });

// ---------------------------------------------------------------- tabs
document.querySelectorAll('.tab').forEach((t) =>
  t.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach((x) => x.classList.toggle('active', x === t));
    document.querySelectorAll('.panel').forEach((p) => p.classList.toggle('active', p.id === 'tab-' + t.dataset.tab));
  }),
);

async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const text = await r.text();
  let data;
  try { data = JSON.parse(text); } catch { data = { error: text || `HTTP ${r.status}` }; }
  if (!r.ok) throw new Error(data.error || data.message || `HTTP ${r.status}`);
  return data;
}
const loading = (el, msg) => (el.innerHTML = `<div class="loading"><div class="spinner"></div>${esc(msg)}</div>`);
const raw = (d) => `<details class="raw"><summary>Raw workflow response (JSON)</summary><pre>${esc(JSON.stringify(d, null, 2))}</pre></details>`;

// ---------------------------------------------------------------- hiring
let HIRING;
fetch('samples/hiring.json').then((r) => r.json()).then((h) => {
  HIRING = h;
  $('#jobTitle').value = h.job.title;
  $('#mustHave').value = h.job.must_have.join(', ');
  $('#niceToHave').value = h.job.nice_to_have.join(', ');
  $('#minYears').value = h.job.min_years;
  h.candidates.forEach((c, i) => {
    const b = document.createElement('button');
    b.className = 'chip';
    b.textContent = `${c.name} (${c.label})`;
    b.dataset.idx = i;
    b.onclick = () => {
      document.querySelectorAll('#candSamples .chip').forEach((x) => x.classList.toggle('active', x === b));
      $('#candName').value = c.name;
      $('#cvText').value = c.cv_text;
      $('#candName').dataset.email = c.email;
    };
    $('#candSamples').append(b);
  });
  $('#candSamples .chip').click();
});

$('#screenBtn').onclick = async () => {
  const out = $('#hiringResult');
  const btn = $('#screenBtn');
  btn.disabled = true;
  loading(out, 'n8n workflow running: AI is reading the CV…');
  try {
    const d = await post('/webhook/hiring-screener', {
      job: { title: $('#jobTitle').value, must_have: $('#mustHave').value, nice_to_have: $('#niceToHave').value, min_years: Number($('#minYears').value) },
      candidate: { name: $('#candName').value, email: $('#candName').dataset.email || '', cv_text: $('#cvText').value },
    });
    const tone = { shortlist: 'good', human_review: 'warn', reject: 'bad' }[d.decision];
    const label = { shortlist: 'Shortlist', human_review: 'Human review', reject: 'Reject (needs sign-off)' }[d.decision];
    out.innerHTML = `
      <div class="verdict ${tone}"><div class="big">${d.score}</div>
        <div><div class="label">${label}</div><div class="why">${esc(d.reason)}</div></div></div>
      <p class="next">Next action: <b>${esc(d.next_action)}</b></p>
      <div class="kv">
        <div><span>Must-haves</span><b>${d.breakdown.must_have_coverage_pct}%</b></div>
        <div><span>AI fit</span><b>${d.breakdown.ai_fit_score}</b></div>
        <div><span>Experience</span><b>${d.breakdown.years_experience} yrs</b></div>
        <div><span>Required</span><b>${d.breakdown.years_required} yrs</b></div>
      </div>
      <h3>Must-have skills</h3>
      <div class="tagrow">${d.matched_skills.map((m) => `<span class="tag ok" title="${esc(m.evidence)}">✓ ${esc(m.skill)}</span>`).join('')}
        ${d.missing_skills.map((s) => `<span class="tag no">✗ ${esc(s)}</span>`).join('')}</div>
      ${d.matched_skills.length ? `<h3>Evidence from the CV</h3><ul class="list evidence">${d.matched_skills.map((m) => `<li><b>${esc(m.skill)}</b>: ${esc(m.evidence)}</li>`).join('')}</ul>` : ''}
      ${d.concerns.length ? `<h3>Concerns</h3><ul class="list">${d.concerns.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
      <h3>Summary</h3><p>${esc(d.summary)}</p>
      ${raw(d)}`;
  } catch (e) {
    out.innerHTML = `<div class="err">Workflow error: ${esc(e.message)}</div>`;
  }
  btn.disabled = false;
};

// ---------------------------------------------------------------- claims
fetch('samples/claims.json').then((r) => r.json()).then((list) => {
  list.forEach((s, i) => {
    const b = document.createElement('button');
    b.className = 'chip';
    b.textContent = s.label;
    b.onclick = () => {
      document.querySelectorAll('#claimSamples .chip').forEach((x) => x.classList.toggle('active', x === b));
      const c = s.claim;
      $('#policyNo').value = c.policy_number;
      $('#claimant').value = c.claimant_name;
      $('#incidentDate').value = c.incident_date;
      $('#reportedDate').value = c.reported_date;
      $('#amount').value = c.claimed_amount;
      $('#claimDesc').value = c.description;
    };
    $('#claimSamples').append(b);
  });
  $('#claimSamples .chip').click();
});

$('#claimBtn').onclick = async () => {
  const out = $('#claimResult');
  const btn = $('#claimBtn');
  btn.disabled = true;
  loading(out, 'n8n workflow running: checking policy rules and reading the claim…');
  try {
    const d = await post('/webhook/claim-analyzer', {
      policy_number: $('#policyNo').value, claimant_name: $('#claimant').value,
      incident_date: $('#incidentDate').value, reported_date: $('#reportedDate').value,
      claimed_amount: Number($('#amount').value), description: $('#claimDesc').value,
    });
    const tone = { fast_track: 'good', adjuster_review: 'warn', siu_referral: 'bad', coverage_review: 'bad' }[d.route];
    const label = { fast_track: 'Fast track', adjuster_review: 'Adjuster review', siu_referral: 'SIU referral', coverage_review: 'Coverage review' }[d.route];
    const riskColor = d.risk_score >= 50 ? 'var(--bad)' : d.risk_score >= 20 ? 'var(--warn)' : 'var(--good)';
    const flags = [...d.rule_flags.map((f) => f.detail), ...d.fraud_indicators, ...d.consistency_issues];
    out.innerHTML = `
      <div class="verdict ${tone}"><div class="big">${d.risk_score}</div>
        <div><div class="label">${label}</div><div class="why">${esc(d.reason)}</div></div></div>
      <div class="meter" title="risk score"><i style="width:${d.risk_score}%;background:${riskColor}"></i></div>
      <p class="next">Next action: <b>${esc(d.next_action)}</b></p>
      <div class="kv">
        <div><span>Type</span><b style="font-size:14px">${esc(d.claim_type.replace('_', ' '))}</b></div>
        <div><span>Claimed</span><b>${money(d.claimed_amount)}</b></div>
        <div><span>Cover limit</span><b>${money(d.coverage_limit)}</b></div>
        <div><span>Payout est.</span><b>${money(d.payout_estimate)}</b></div>
      </div>
      <p class="evidence">${esc(d.incident_summary)}</p>
      ${d.claimed_items.length ? `<h3>Claimed items</h3><ul class="list">${d.claimed_items.map((i) => `<li>${esc(i.item)}: ${money(i.amount)}</li>`).join('')}</ul>` : ''}
      <h3>Risk signals</h3>
      ${flags.length ? `<div class="tagrow">${flags.map((f) => `<span class="tag flag">⚑ ${esc(f)}</span>`).join('')}</div>` : '<p class="evidence">None found.</p>'}
      ${d.missing_information.length ? `<h3>Missing information</h3><ul class="list">${d.missing_information.map((m) => `<li>${esc(m)}</li>`).join('')}</ul>` : ''}
      ${d.questions_for_claimant.length ? `<h3>Questions for the claimant</h3><ul class="list">${d.questions_for_claimant.map((q) => `<li>${esc(q)}</li>`).join('')}</ul>` : ''}
      ${raw(d)}`;
  } catch (e) {
    out.innerHTML = `<div class="err">Workflow error: ${esc(e.message)}</div>`;
  }
  btn.disabled = false;
};

// ---------------------------------------------------------------- chat
const sessionId = 'web-' + Math.random().toString(36).slice(2, 10);
function bubble(text, who, extra = '') {
  const el = document.createElement('div');
  el.className = `msg ${who} ${extra}`;
  el.textContent = text;
  $('#chatBody').append(el);
  $('#chatBody').scrollTop = 1e9;
  return el;
}
async function send(text) {
  if (!text.trim()) return;
  bubble(text, 'me');
  $('#chatText').value = '';
  const typing = bubble('Assistant is typing…', 'bot', 'typing');
  try {
    const d = await post(window.N8N_CHAT_WEBHOOK, { action: 'sendMessage', sessionId, chatInput: text });
    typing.remove();
    bubble(d.output ?? d.text ?? JSON.stringify(d), 'bot');
  } catch (e) {
    typing.remove();
    bubble('Sorry, the chat workflow is not reachable: ' + e.message, 'bot');
  }
}
$('#chatForm').onsubmit = (e) => { e.preventDefault(); send($('#chatText').value); };
bubble("Hi! I'm Cedarline's virtual assistant. Ask me about cover, claims, or talk to a person.", 'bot');
['Does home insurance cover a burst pipe?', "What's the status of claim CLM-100231?", 'Do you insure boats?', 'I want to speak to a person'].forEach((q) => {
  const b = document.createElement('button');
  b.className = 'chip';
  b.textContent = q;
  b.onclick = () => send(q);
  $('#chips').append(b);
});

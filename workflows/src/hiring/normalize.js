// Validate the application and build the screening prompt.
// Accepts { job: {title, must_have, nice_to_have, min_years}, candidate: {name, email, cv_text} }
const body = $json.body ?? $json;
const job = body.job ?? {};
const cand = body.candidate ?? {};
const list = (v) =>
  Array.isArray(v) ? v.map(String).map((s) => s.trim()).filter(Boolean)
  : String(v ?? '').split(/[,;\n]/).map((s) => s.trim()).filter(Boolean);

const mustHave = list(job.must_have);
const niceToHave = list(job.nice_to_have);
const cv = String(cand.cv_text ?? '').trim();

const errors = [];
if (cv.length < 40) errors.push('candidate.cv_text is required (plain-text CV, at least 40 characters)');
if (!mustHave.length) errors.push('job.must_have needs at least one skill');
if (errors.length) return [{ json: { valid: false, error: errors.join('; ') } }];

const prompt = [
  '## Job',
  `Title: ${job.title || 'Untitled role'}`,
  `Must-have skills: ${mustHave.join('; ')}`,
  `Nice-to-have skills: ${niceToHave.join('; ')}`,
  `Minimum years of experience: ${Number(job.min_years || 0)}`,
  '',
  `Candidate name: ${cand.name || 'Unknown'}`,
  '',
  '## Candidate CV',
  cv.slice(0, 12000),
].join('\n');

return [{
  json: {
    valid: true,
    application_id: 'APP-' + Date.now().toString(36).toUpperCase(),
    received_at: new Date().toISOString(),
    job: { title: job.title || 'Untitled role', must_have: mustHave, nice_to_have: niceToHave, min_years: Number(job.min_years || 0) },
    candidate: { name: cand.name || 'Unknown', email: cand.email || '' },
    prompt,
  },
}];

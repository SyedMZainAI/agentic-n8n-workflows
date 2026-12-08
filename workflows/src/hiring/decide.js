// Deterministic scoring on top of the AI's evidence extraction.
// The AI reads the CV; the hiring rules (weights, thresholds) stay in code so they are
// auditable and the same for every candidate. Rejections are never sent automatically.
const app = $('Normalize application').item.json;
const ai = $json.output ?? {};
const must = app.job.must_have;

const matched = (ai.must_have_matches ?? []).map((m) => m.skill);
const missing = Array.isArray(ai.missing_must_haves)
  ? ai.missing_must_haves
  : must.filter((s) => !matched.includes(s));
const coverage = must.length ? (must.length - missing.length) / must.length : 0;
const years = Number(ai.years_experience ?? 0);
const yearsScore = app.job.min_years ? Math.min(1, years / app.job.min_years) : 1;
const fit = Math.max(0, Math.min(100, Number(ai.fit_score ?? 0)));

const score = Math.round(50 * coverage + 30 * (fit / 100) + 20 * yearsScore);

let decision, reason;
if (missing.length === 0 && score >= 75) {
  decision = 'shortlist';
  reason = 'Every must-have skill is evidenced in the CV';
} else if (coverage < 0.5 && score < 50) {
  decision = 'reject';
  reason = `Missing ${missing.length} of ${must.length} must-have skills`;
} else {
  decision = 'human_review';
  reason = missing.length
    ? `Partial match - missing: ${missing.join(', ')}`
    : 'Skills match but overall score is below the shortlist threshold';
}

const nextAction = {
  shortlist: 'Send interview invite',
  human_review: 'Queued for recruiter review',
  reject: 'Rejection queued for recruiter sign-off (never sent automatically)',
}[decision];

return [{
  json: {
    application_id: app.application_id,
    candidate: app.candidate,
    job_title: app.job.title,
    decision,
    score,
    reason,
    next_action: nextAction,
    breakdown: {
      must_have_coverage_pct: Math.round(coverage * 100),
      ai_fit_score: fit,
      years_experience: years,
      years_required: app.job.min_years,
    },
    matched_skills: ai.must_have_matches ?? [],
    missing_skills: missing,
    nice_to_have: ai.nice_to_have_matches ?? [],
    strengths: ai.strengths ?? [],
    concerns: ai.concerns ?? [],
    summary: ai.summary ?? '',
    screened_at: new Date().toISOString(),
  },
}];

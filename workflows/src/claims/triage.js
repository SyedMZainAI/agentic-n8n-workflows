// Combine policy rules + AI findings into a risk score, payout estimate and route.
const c = $('Validate & check policy').item.json;
const ai = $json.output ?? {};
const policy = c.policy;

const type = ai.claim_type ?? 'other';
const limit = policy?.coverage?.[type] ?? 0;
const inactive = c.rule_flags.some((f) => f.code === 'POLICY_INACTIVE' || f.code === 'POLICY_NOT_FOUND');
const covered = !inactive && limit > 0;

const ruleRisk = c.rule_flags.reduce((s, f) => s + f.weight, 0);
const aiRisk = 15 * (ai.fraud_indicators ?? []).length + 10 * (ai.consistency_issues ?? []).length;
const risk = Math.min(100, ruleRisk + aiRisk);

const deductible = policy?.deductible ?? 0;
const payout = covered ? Math.max(0, Math.min(c.claimed_amount, limit) - deductible) : 0;
const missing = ai.missing_information ?? [];

let route, reason;
if (!covered) {
  route = 'coverage_review';
  reason = inactive ? 'Policy not active on the incident date' : `"${type}" is not covered by this ${policy?.product ?? ''} policy`;
} else if (risk >= 50) {
  route = 'siu_referral';
  reason = `High risk score (${risk}): ${[...c.rule_flags.map((f) => f.detail), ...(ai.fraud_indicators ?? [])].slice(0, 3).join('; ')}`;
} else if (risk < 20 && c.claimed_amount <= 5000 && missing.length === 0) {
  route = 'fast_track';
  reason = 'Low risk, small amount, complete information';
} else {
  route = 'adjuster_review';
  reason = missing.length ? `Needs: ${missing.join(', ')}` : `Amount or risk (${risk}) above fast-track limits`;
}

const nextAction = {
  fast_track: 'Approve and schedule payment',
  adjuster_review: 'Assign to a claims adjuster',
  siu_referral: 'Refer to the Special Investigations Unit',
  coverage_review: 'Coverage team to confirm before any denial letter',
}[route];

return [{
  json: {
    claim_ref: c.claim_ref,
    policy_number: c.policy_number,
    claimant_name: c.claimant_name,
    route,
    reason,
    next_action: nextAction,
    risk_score: risk,
    claim_type: type,
    severity: ai.severity ?? 'unknown',
    claimed_amount: c.claimed_amount,
    coverage_limit: limit,
    deductible,
    payout_estimate: payout,
    incident_summary: ai.incident_summary ?? '',
    claimed_items: ai.claimed_items ?? [],
    rule_flags: c.rule_flags,
    fraud_indicators: ai.fraud_indicators ?? [],
    consistency_issues: ai.consistency_issues ?? [],
    missing_information: missing,
    questions_for_claimant: ai.questions_for_claimant ?? [],
    analyzed_at: new Date().toISOString(),
  },
}];

// Validate the claim and run the deterministic policy rules.
// In production this lookup is a call to the policy admin system; here it is a fictional
// in-memory policy table so the demo runs anywhere.
const POLICIES = {
  'POL-1001': { holder: 'Ayesha Khan', product: 'Home', status: 'active', start: '2025-03-01', end: '2027-02-28', deductible: 500,
    coverage: { water_damage: 25000, theft: 10000, fire: 150000, storm: 40000 }, prior_claims: ['2026-02-11'] },
  'POL-2002': { holder: 'Daniel Ortiz', product: 'Auto', status: 'active', start: '2026-11-20', end: '2027-11-19', deductible: 750,
    coverage: { auto_collision: 30000, theft: 20000, fire: 20000, storm: 8000 }, prior_claims: [] },
  'POL-3003': { holder: 'Mei Lin', product: 'Home', status: 'lapsed', start: '2024-06-01', end: '2025-05-31', deductible: 500,
    coverage: { water_damage: 20000, theft: 8000, fire: 120000, storm: 30000 }, prior_claims: ['2024-12-02', '2025-03-18'] },
  'POL-4004': { holder: 'Omar Siddiqui', product: 'Home', status: 'active', start: '2023-01-15', end: '2027-01-14', deductible: 1000,
    coverage: { water_damage: 30000, theft: 15000, fire: 200000 }, prior_claims: ['2026-01-04', '2026-06-21', '2026-09-30'] },
};

const b = $json.body ?? $json;
const errors = [];
const policyNo = String(b.policy_number ?? '').trim().toUpperCase();
const amount = Number(String(b.claimed_amount ?? '').replace(/[^\d.]/g, ''));
const incident = String(b.incident_date ?? '').slice(0, 10);
const reported = String(b.reported_date ?? new Date().toISOString()).slice(0, 10);
const description = String(b.description ?? '').trim();
if (!policyNo) errors.push('policy_number is required');
if (!amount) errors.push('claimed_amount must be a number > 0');
if (!/^\d{4}-\d{2}-\d{2}$/.test(incident)) errors.push('incident_date must be YYYY-MM-DD');
if (description.length < 30) errors.push('description must be at least 30 characters');
if (errors.length) return [{ json: { valid: false, error: errors.join('; ') } }];

const policy = POLICIES[policyNo] ?? null;
const days = (a, z) => Math.round((new Date(z) - new Date(a)) / 86400000);
const flags = [];
if (!policy) flags.push({ code: 'POLICY_NOT_FOUND', weight: 40, detail: `No policy ${policyNo}` });
else {
  if (policy.status !== 'active' || incident < policy.start || incident > policy.end)
    flags.push({ code: 'POLICY_INACTIVE', weight: 0, detail: `Policy ${policy.status}, valid ${policy.start} to ${policy.end}` });
  if (days(policy.start, incident) >= 0 && days(policy.start, incident) <= 30)
    flags.push({ code: 'EARLY_LOSS', weight: 20, detail: `Loss ${days(policy.start, incident)} days after policy start` });
  const recent = policy.prior_claims.filter((d) => days(d, incident) <= 365 && days(d, incident) >= 0);
  if (recent.length >= 2) flags.push({ code: 'FREQUENT_CLAIMS', weight: 15, detail: `${recent.length} claims in the previous 12 months` });
}
const lag = days(incident, reported);
if (lag > 30) flags.push({ code: 'LATE_REPORT', weight: 10, detail: `Reported ${lag} days after the incident` });
if (lag < 0) flags.push({ code: 'DATE_ERROR', weight: 10, detail: 'Reported before the incident date' });

const prompt = [
  '## Claim',
  `Policy: ${policyNo} (${policy?.product ?? 'unknown product'})`,
  `Claimant: ${b.claimant_name ?? policy?.holder ?? 'Unknown'}`,
  `Incident date: ${incident}`,
  `Reported date: ${reported}`,
  `Claimed amount: $${amount.toFixed(2)}`,
  '',
  '## Claim description',
  description.slice(0, 8000),
].join('\n');

return [{
  json: {
    valid: true,
    claim_ref: 'CLM-' + String(Date.now()).slice(-6),
    policy_number: policyNo,
    policy,
    claimant_name: b.claimant_name ?? policy?.holder ?? 'Unknown',
    incident_date: incident,
    reported_date: reported,
    claimed_amount: amount,
    rule_flags: flags,
    prompt,
  },
}];

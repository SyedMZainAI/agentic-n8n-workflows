// Tool: check_claim_status  (input: a claim number like CLM-100231)
// Fictional claims table; in production this calls the claims system API.
const CLAIMS = {
  'CLM-100231': { status: 'Approved', detail: 'Payment of $1,240.00 is scheduled for 12 December.', updated: '2026-12-06' },
  'CLM-100245': { status: 'With adjuster', detail: 'An adjuster has been assigned and will contact you within 2 business days.', updated: '2026-12-05' },
  'CLM-100262': { status: 'Waiting for documents', detail: 'We still need photos of the damage and the repair estimate.', updated: '2026-12-04' },
};
const id = (String(query).toUpperCase().match(/CLM-\d{4,}/) ?? [])[0];
if (!id) return 'Ask the customer for their claim number (format CLM-123456).';
const c = CLAIMS[id];
if (!c) return `No claim found with number ${id}. Ask the customer to double-check it.`;
return `Claim ${id}: ${c.status}. ${c.detail} (last updated ${c.updated})`;

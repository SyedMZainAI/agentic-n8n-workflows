// Tool: search_knowledge_base  (input: the customer's question)
// A small keyword-ranked FAQ for the fictional "Cedarline Insurance". In production this
// is a vector store / help-centre search; the agent only sees the returned text.
const KB = [
  { q: 'opening hours contact phone email support', a: 'Our support team is available Monday to Friday, 9:00-18:00, and Saturday 10:00-14:00. Phone: 0800 555 0199 (demo number). Email: help@cedarline.example.' },
  { q: 'how to file make submit a claim start claim', a: 'You can file a claim 24/7 from the website (Claims > New claim) or by phone. Have your policy number, the incident date, photos of the damage and any receipts ready. Most claims get a first response within 2 business days.' },
  { q: 'documents needed photos receipts police report evidence', a: 'For most claims we need photos of the damage, receipts or proof of ownership for items over $500, and a police report number for theft or vandalism.' },
  { q: 'home insurance cover covered water leak burst pipe flood storm fire theft', a: 'Home cover includes fire, theft, storm and sudden water damage such as burst pipes. Gradual leaks, wear and tear, and flooding from rivers are not covered unless you added the Flood extension.' },
  { q: 'car auto motor insurance collision accident windscreen roadside', a: 'Auto cover includes collisions, theft, fire and storm damage. Windscreen repair has no excess. Roadside assistance is included on the Plus plan.' },
  { q: 'price cost premium quote how much monthly expensive cheap', a: 'Home cover starts from $18/month and Auto from $34/month, depending on your details. I can pass you to our sales team for an exact quote.' },
  { q: 'cancel cancellation refund cooling off', a: 'You can cancel within 14 days for a full refund (cooling-off period). After that, we refund unused premium minus a $25 admin fee.' },
  { q: 'excess deductible what is', a: 'The excess (deductible) is the part of each claim you pay yourself. It is shown on your policy schedule; standard Home excess is $500 and Auto is $750.' },
  { q: 'how long payment paid payout time claim take', a: 'Simple claims under $5,000 are often approved within 48 hours. Larger claims are assigned to an adjuster and usually settled within 10 business days after we have all documents.' },
  { q: 'change address update details add driver', a: 'You can update your address, contact details or add a driver from My Account > Policy details. Some changes may adjust your premium.' },
];
const STOP = new Set(['you', 'your', 'the', 'and', 'for', 'what', 'does', 'how', 'can', 'are', 'with', 'this',
  'that', 'have', 'from', 'about', 'my', 'is', 'do', 'any', 'there', 'please', 'want', 'need', 'know', 'tell', 'insurance', 'insure', 'insured', 'policy', 'get']);
const words = (String(query).toLowerCase().match(/[a-z]{3,}/g) ?? []).filter((w) => !STOP.has(w));
// whole-word match on a 5-letter stem, so "pipes" finds "pipe" but "you" never matches "payout"
const stem = (w) => w.slice(0, 5);
const scored = KB.map((e) => {
  const keys = e.q.split(' ').map(stem);
  return { e, s: words.filter((w) => keys.includes(stem(w))).length };
})
  .filter((x) => x.s > 0)
  .sort((a, b) => b.s - a.s)
  .slice(0, 2);
if (!scored.length) return 'NO_MATCH: The knowledge base has no answer for this. Offer to connect the customer with a person.';
return scored.map((x) => x.e.a).join('\n');

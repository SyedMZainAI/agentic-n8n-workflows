// Tool: create_handoff_ticket  (input: short summary of what the customer needs)
// Creates a ticket for a human agent. In production this posts to the helpdesk
// (e.g. Zendesk / HubSpot / Slack); here it returns a ticket number.
const ticket = 'HND-' + Math.floor(10000 + Math.random() * 90000);
const summary = String(query).slice(0, 300);
return `Ticket ${ticket} created for our support team with this summary: "${summary}". ` +
  'A person from the team will contact the customer within 1 business day (Mon-Fri 9:00-18:00). ' +
  'Tell the customer the ticket number.';

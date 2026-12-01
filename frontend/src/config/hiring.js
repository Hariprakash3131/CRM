// M7 choices as the API defines them (apps/hiring/models.py, common/statuses.py).
export const HR_DECISIONS = [
  { value: 'selected', label: 'Select' },
  { value: 'on_hold', label: 'Put on hold' },
  { value: 'rejected', label: 'Reject' },
]
export const HR_REASON_MIN = 10 // the API asks for at least 10 characters

export const RECOMMENDATION = {
  strong_hire: { label: 'Strong hire', tone: 'green' },
  hire: { label: 'Hire', tone: 'green' },
  borderline: { label: 'Borderline', tone: 'amber' },
  no_hire: { label: 'No hire', tone: 'red' },
}

export const OFFER_STATUSES = [
  { value: '', label: 'Any status' },
  { value: 'draft', label: 'Draft' },
  { value: 'pending_approval', label: 'Pending approval' },
  { value: 'approved', label: 'Approved' },
  { value: 'sent', label: 'Sent' },
  { value: 'accepted', label: 'Accepted' },
  { value: 'declined', label: 'Declined' },
  { value: 'expired', label: 'Expired' },
  { value: 'withdrawn', label: 'Withdrawn' },
]

// status -> [action, permission]; the server owns the state machine and checks again
export const OFFER_ACTIONS = {
  draft: [['save', 'offers.update'], ['submit', 'offers.update']],
  pending_approval: [['approve', 'offers.approve']],
  approved: [['send', 'offers.update']],
  sent: [['withdraw', 'offers.update']],
  declined: [['next_best', 'offers.read']],
  expired: [['next_best', 'offers.read']],
}

export const CLIENT_DECISIONS = [
  { value: 'approved', label: 'Approve for interview' },
  { value: 'rejected', label: 'Reject' },
  { value: 'comment', label: 'Comment only' },
]

export const JOINING_STATUSES = [
  { value: 'pending', label: 'Pending' },
  { value: 'confirmed', label: 'Joining date confirmed' },
  { value: 'joined', label: 'Joined' },
  { value: 'not_joined', label: 'Not joined' },
]

export const DOC_TYPES = { 'application/pdf': '.pdf', 'image/jpeg': '.jpg', 'image/png': '.png' }
export const docType = (file) => {
  const name = file.name.toLowerCase()
  if (name.endsWith('.pdf')) return 'application/pdf'
  if (name.endsWith('.png')) return 'image/png'
  if (name.endsWith('.jpg') || name.endsWith('.jpeg')) return 'image/jpeg'
  return null
}

export const inr = (v) => (v == null || v === '' ? '–' : `₹${Number(v).toLocaleString('en-IN')}`)
export const lakh = (v) => (v == null || v === '' ? '–' : `₹${(Number(v) / 100000).toFixed(2)} L`)
export const date = (v) => (v ? new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '–')

// Preview of an offer letter: the same {{ variables }} the server's PDF uses (Django template
// syntax). Only for the screen; the PDF is made by the server when the offer is sent.
export function renderLetter(body, ctx) {
  return sanitize(fill(body, ctx))
}

// Templates are written by staff, but the preview still must not run anything.
function sanitize(html) {
  return html
    .replace(/<\s*(script|style|iframe|object|embed|link|meta)\b[\s\S]*?(<\s*\/\s*\1\s*>|$)/gi, '')
    .replace(/\son\w+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, '')
    .replace(/(href|src)\s*=\s*("|')\s*javascript:[^"']*\2/gi, '$1="#"')
}

function fill(body, ctx) {
  const rows = (ctx.breakup || []).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('')
  return (body || '')
    .replace(/\{%\s*if breakup\s*%\}([\s\S]*?)\{%\s*endif\s*%\}/g, (_, inner) => (rows ? inner : ''))
    .replace(/\{%\s*for row in breakup\s*%\}[\s\S]*?\{%\s*endfor\s*%\}/g, rows)
    .replace(/\{\{\s*(\w+)\s*\}\}/g, (_, k) => esc(ctx[k] ?? ''))
}
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])

// Same text as DEFAULT_LETTER in apps/hiring/services/offers.py (used when no template is chosen).
export const DEFAULT_LETTER = `<h1>Offer of employment</h1>
<p class="muted">{{ company }} · {{ today }}</p>
<p>Dear {{ name }},</p>
<p>We are pleased to offer you the position of <b>{{ designation }}</b> at {{ company }},
based in {{ location }}, with a joining date of {{ joining_date }}.</p>
<h2>Compensation</h2>
<p>Annual CTC: <b>₹ {{ ctc }}</b></p>
{% if breakup %}<table><tr><th>Component</th><th>₹ per year</th></tr>
{% for row in breakup %}<tr><td>{{ row.0 }}</td><td>{{ row.1 }}</td></tr>{% endfor %}
</table>{% endif %}
<h2>Terms</h2>
<p>Probation: {{ probation }} months. {{ terms }}</p>
<p>This offer is valid until {{ valid_until }}. Accept it in the candidate portal with the
one-time code sent to your email.</p>
`

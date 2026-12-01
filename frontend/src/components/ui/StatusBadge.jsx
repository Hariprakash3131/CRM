import Badge from './Badge.jsx'

// Status names exactly as the API returns them (brief §5); only the colour is chosen here.
const TONE = {
  // jobs
  draft: 'gray', pending_approval: 'amber', open: 'green', on_hold: 'amber', closed: 'gray',
  // applications (candidate status)
  applied: 'blue', profile_complete: 'blue', screened: 'blue', shortlisted: 'green',
  aptitude_invited: 'blue', aptitude_passed: 'green', round1_scheduled: 'blue',
  round1_passed: 'green', round2_passed: 'green', client_approved: 'green', hr_interview: 'blue',
  selected: 'green', offer_sent: 'blue', offer_accepted: 'green', joined: 'green',
  not_qualified: 'red', rejected: 'red', withdrawn: 'gray', offer_declined: 'red',
  no_show: 'red', under_integrity_review: 'amber',
  // bulk upload / generic
  queued: 'amber', processing: 'amber', done: 'green', created: 'green', linked: 'blue',
  already_applied: 'gray', failed: 'red', parsed: 'green', pending: 'amber', parsing: 'amber', needs_ocr: 'amber',
  // cv flags
  dismissed: 'gray',
  // interviews
  pending_slot: 'amber', scheduled: 'blue', rescheduled: 'blue', in_progress: 'amber', completed: 'green', cancelled: 'gray',
  // round 2 / tests
  not_started: 'gray', submitted: 'green', expired: 'gray',
  // offers, documents, joining, client feedback
  approved: 'green', sent: 'blue', accepted: 'green', declined: 'red', uploaded: 'blue', verified: 'green',
  confirmed: 'blue', not_joined: 'red', converted: 'green', new: 'blue', comment: 'gray',
}

export function statusLabel(status) {
  return (status || '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

export default function StatusBadge({ status }) {
  return <Badge tone={TONE[status] || 'gray'}>{statusLabel(status)}</Badge>
}

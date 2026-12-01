// Dashboard settings. Colours: the validated reference palette (dataviz skill), light mode —
// slots 1–3 pass all-pairs CVD and normal-vision checks on white; orange and aqua sit below 3:1
// contrast, so every chart ships visible labels or a table view (the "relief rule").
export const SERIES = ['#257de0', '#f47230', '#00b894']
export const AXIS = { stroke: '#cbd5e1', tick: { fill: '#64748b', fontSize: 12 } }
export const GRID = '#eef2f7'

// Reports that can be downloaded (apps/analytics/services/export.py REPORTS)
export const EXPORTABLE = ['overview', 'funnel', 'sources', 'recruiters']

export const STAGE_LABEL = {
  applied: 'Applied', profile_complete: 'Profile complete', screened: 'Screened', shortlisted: 'Shortlisted',
  aptitude_invited: 'Aptitude invited', aptitude_passed: 'Aptitude passed', round1_scheduled: 'Round 1 booked',
  round1_passed: 'Round 1 passed', round2_passed: 'Round 2 passed', client_approved: 'Client approved',
  hr_interview: 'HR interview', selected: 'Selected', offer_sent: 'Offer sent', offer_accepted: 'Offer accepted', joined: 'Joined',
}

export const REPORT_PAGES = [
  { name: 'sources', title: 'Source quality' },
  { name: 'recruiters', title: 'Recruiter performance' },
  { name: 'clients', title: 'Client reports' },
  { name: 'time-to-hire', title: 'Time and cost per hire' },
  { name: 'forecast', title: 'Time-to-fill forecast' },
  { name: 'drop-off-risk', title: 'Drop-off risk' },
  { name: 'integrity', title: 'Integrity reviews waiting' },
]

export const pct = (v) => (v == null ? '–' : `${Math.round(Number(v) * 10) / 10}%`)
export const num = (v) => (v == null ? '–' : Number(v).toLocaleString('en-IN'))
export const rupees = (v) => (v == null ? '–' : `₹${Number(v).toLocaleString('en-IN')}`)
export const days = (v) => (v == null ? '–' : `${Math.round(Number(v) * 10) / 10} days`)

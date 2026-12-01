// Staff sidebar. `anyOf` = permissions from /auth/me; an item shows if the user has one of them.
// Later modules add their items here (jobs, candidates, interviews, …).
export const STAFF_NAV = [
  { to: '/app', label: 'Home', icon: 'bi-house', end: true },
  { to: '/app/notifications', label: 'Notifications', icon: 'bi-bell' },
  {
    section: 'Insights',
    items: [
      { to: '/app/dashboard', label: 'Dashboard', icon: 'bi-speedometer2', anyOf: ['reports.read'], end: true },
      { to: '/app/dashboard/me', label: 'My dashboard', icon: 'bi-person-badge', anyOf: ['reports.read'] },
      { to: '/app/reports', label: 'Reports', icon: 'bi-bar-chart', anyOf: ['reports.read'] },
    ],
  },
  {
    section: 'Hiring',
    items: [
      { to: '/app/jobs', label: 'Jobs', icon: 'bi-briefcase', anyOf: ['jobs.read'] },
      { to: '/app/jobs/approvals', label: 'Job approvals', icon: 'bi-check2-square', anyOf: ['jobs.approve'] },
      { to: '/app/candidates', label: 'Candidates', icon: 'bi-people', anyOf: ['candidates.read'] },
      { to: '/app/chat/handovers', label: 'Chat handovers', icon: 'bi-chat-square-text', anyOf: ['candidates.update'] },
      { to: '/app/talent-pool', label: 'Talent pool', icon: 'bi-collection', anyOf: ['candidates.read'] },
      { to: '/app/interviews', label: 'Interviews', icon: 'bi-calendar-week', anyOf: ['interviews.read'] },
      { to: '/app/offers', label: 'Offers', icon: 'bi-file-earmark-text', anyOf: ['offers.read'] },
      { to: '/app/onboarding', label: 'Onboarding', icon: 'bi-person-check', anyOf: ['onboarding.read'] },
      { to: '/app/cv-flags', label: 'CV checks', icon: 'bi-shield-exclamation', anyOf: ['screening.override'] },
    ],
  },
  {
    section: 'Aptitude',
    items: [
      { to: '/app/aptitude/tests', label: 'Tests', icon: 'bi-ui-checks', anyOf: ['aptitude.read'] },
      { to: '/app/aptitude/questions', label: 'Question bank', icon: 'bi-patch-question', anyOf: ['aptitude.read'] },
      { to: '/app/assessments', label: 'Round 2 assessments', icon: 'bi-code-square', anyOf: ['aptitude.read'] },
      { to: '/app/round2', label: 'Round 2 results', icon: 'bi-clipboard-check', anyOf: ['interviews.read'] },
      { to: '/app/aptitude/attempts', label: 'Attempts', icon: 'bi-clipboard-data', anyOf: ['proctoring.read'] },
      { to: '/app/proctoring/review', label: 'Proctoring review', icon: 'bi-camera-video', anyOf: ['proctoring.review'] },
    ],
  },
  {
    section: 'Settings',
    items: [
      { to: '/app/settings/users', label: 'Users', icon: 'bi-people', anyOf: ['settings.read'] },
      { to: '/app/settings/roles', label: 'Roles & permissions', icon: 'bi-shield-lock', anyOf: ['settings.update'] },
      { to: '/app/settings/company', label: 'Company settings', icon: 'bi-sliders', anyOf: ['settings.read'] },
      { to: '/app/settings/templates', label: 'Message templates', icon: 'bi-envelope', anyOf: ['messages.read'] },
      { to: '/app/settings/integrations', label: 'Integrations', icon: 'bi-plug', anyOf: ['settings.update'] },
      { to: '/app/settings/subscription', label: 'Subscription', icon: 'bi-credit-card', anyOf: ['settings.update'] },
      { to: '/app/audit', label: 'Audit log', icon: 'bi-journal-text', anyOf: ['audit.read'] },
    ],
  },
]

export function visibleNav(nav, can) {
  const ok = (item) => !item.anyOf || item.anyOf.some((code) => can(code))
  return nav
    .map((entry) =>
      entry.section ? { ...entry, items: entry.items.filter(ok) } : ok(entry) ? entry : null,
    )
    .filter((entry) => entry && (!entry.section || entry.items.length))
}

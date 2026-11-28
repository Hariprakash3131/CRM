# 04 — Frontend Collection: every page, route, role and API

> **Status: DRAFT v0.1 (28-11-2026)** — written from the project brief v1.0 §4, §5, §7 and
> `docs/01_BUILD_GUIDE.md` Part D. Module teams: correct your rows in a PR.

## Rules for every page
- React function components, one per file; Tailwind only; Bootstrap Icons for icons.
- API calls only in `src/api/<module>.js` through `src/api/client.js` (JWT header, refresh, error format).
- Every page: loading, empty and error state; works at **375 px** and desktop; smoke test.
- Role guard: the route declares the permission it needs (`module.action`); the guard reads
  `/auth/me`. Wrong portal or missing permission → redirect (staff → `/app`, client → `/client`,
  candidate → `/portal`, none → login). Buttons are hidden with `can('offers.approve')`; the backend
  still enforces.
- No business rules in components (cutoffs, strikes, pass marks come from the API).

## Route areas

| Area | Prefix | Login | Layout |
|---|---|---|---|
| Public career site | `/careers/:company` | none | `PublicLayout` |
| Staff app | `/app` | email + password | `AppLayout` (sidebar, top bar, notifications bell) |
| Client portal | `/client` | email OTP | `PortalLayout` |
| Candidate portal | `/portal` | email OTP | `PortalLayout` |

## Shared components (`src/components/`)

| Component | Owner | Used by |
|---|---|---|
| AppLayout, PortalLayout, PublicLayout, Sidebar, TopBar, NotificationsBell | M1 | all |
| RequirePermission / RequirePortal (route guards), `useAuth`, `can()` | M1 | all |
| DataTable (sort, filter, pagination, row actions, mobile cards) | M3 | all lists |
| FormInput, Select, TextArea, TagInput, DatePicker, FileUpload (SAS) | M2 / M5 | forms |
| Modal, ConfirmDialog, ReasonDialog (required reason) | M1 | overrides, decisions |
| StatusBadge, ScoreRing, EvidenceList, Timeline | M3 | candidate views |
| Timer, MediaPermissionCheck (camera/mic/screen) | M4 | tests, interviews |
| Calendar, SlotPicker | M5 | scheduling |
| EmptyState, ErrorState, Spinner, Toast | M1 | all |

## Pages

### M1 Platform

| Page | Route | Roles (permission) | APIs |
|---|---|---|---|
| Staff login | `/login` | public | POST `/auth/login` |
| Client login (OTP) | `/client/login` | public | POST `/auth/otp/request`, `/auth/otp/verify` |
| Candidate login (OTP) | `/portal/login` | public | same as above |
| Users | `/app/settings/users` | Admin (`settings.read`) | `/users`, `/users/{id}/roles`, `/teams` |
| Roles & permissions | `/app/settings/roles` | Admin (`settings.update`) | `/roles`, `/roles/{id}/permissions`, `/permissions` |
| Company settings | `/app/settings/company` | Admin, HR Manager (read) | `/company`, `/company/settings` |
| Message templates | `/app/settings/templates` | Admin, HR Manager (`messages.*`) | `/message-templates`, `/message-logs` |
| Integrations | `/app/settings/integrations` | Admin | `/integrations` |
| Audit log | `/app/audit` | Admin, HR Manager (`audit.read`) | `/audit-logs` |
| Subscription | `/app/settings/subscription` | Admin | `/subscription` |
| Notifications | bell + `/app/notifications` | all logged-in | `/notifications` |

### M2 Jobs

| Page | Route | Roles | APIs |
|---|---|---|---|
| Job list | `/app/jobs` | `jobs.read` | GET `/jobs` |
| Create / edit job | `/app/jobs/new`, `/app/jobs/:id/edit` | `jobs.create/update` | `/jobs`, `/jobs/{id}/rounds` |
| Job approval | `/app/jobs/approvals` | `jobs.approve` | `/jobs?status=pending_approval`, `/jobs/{id}/approve|reject` |
| Job detail (staff) | `/app/jobs/:id` | `jobs.read` | `/jobs/{id}`, `/applications?job=` |
| Bulk CV upload | `/app/jobs/:id/bulk-upload` | `candidates.create` | `/files/upload-url`, `/applications/bulk-upload` |
| Career page | `/careers/:company` | public | `/public/{company}/jobs` |
| Public job detail | `/careers/:company/jobs/:slug` | public | `/public/{company}/jobs/{slug}` |
| Application form | `/careers/:company/jobs/:slug/apply` | public | `/public/{company}/jobs/{slug}/apply` |

### M3 Candidates & AI screening

| Page | Route | Roles | APIs | Dev |
|---|---|---|---|---|
| Candidate database | `/app/candidates` | `candidates.read` | `/candidates` | FE-A |
| Candidate profile + timeline | `/app/candidates/:id` | `candidates.read` | `/candidates/{id}`, `/timeline`, `/screening` | FE-A |
| AI match card (component) | in profile | `screening.read` | `/candidates/{id}/screening` | FE-A |
| Talent pool | `/app/talent-pool` | `candidates.read` | `/talent-pool` | FE-A |
| Shortlist board (drag stages) | `/app/jobs/:id/board` | `candidates.update` | `/applications?job=`, `/candidates/{id}/status` | FE-B |
| Candidate comparison | `/app/candidates/compare` | `candidates.read` | `/candidates/compare` | FE-B |
| Blind mode (toggle + masked views) | in lists/profile | `screening.read` | API returns masked fields | FE-B |
| Override with reason | modal on match card | `screening.override` | `/screening-results/{id}/override` | FE-B |
| Fake CV review | `/app/cv-flags` | `screening.override` | `/cv-flags`, `/cv-flags/{id}/review` | FE-B |

### M4 Aptitude & proctoring

| Page | Route | Roles | APIs |
|---|---|---|---|
| Question bank | `/app/aptitude/questions` | `aptitude.read` | `/questions`, `/questions/import` |
| Test builder | `/app/aptitude/tests/:id?` | `aptitude.create/update` | `/tests` |
| Test precheck (camera/mic/screen, ID, consent) | `/portal/tests/:token` | candidate | `/portal/tests/{token}`, `/precheck`, `/consent` |
| Test page (timer, warnings, freeze) | `/portal/tests/:token/run` | candidate | `/start`, `/answers`, `/violations`, `/clip-url`, `/submit` |
| Test report + violation timeline + clips | `/app/aptitude/attempts/:id` | `proctoring.read` | `/attempts/{id}/report` |
| Review queue / review screen | `/app/proctoring/review` | `proctoring.review` | `/proctoring/review-queue`, `/attempts/{id}/review` |

### M5 Scheduling & AI interview

| Page | Route | Roles | APIs |
|---|---|---|---|
| Interview calendar | `/app/interviews` | `interviews.read` | `/interviews` |
| Interviewer availability | `/app/interviews/availability` | `interviews.update` | `/availability` |
| Slot picker (candidate) | `/portal/interviews/:id/slots` | candidate | `/portal/slots`, `/book`, `/reschedule` |
| AI interview room (voice/video, captions) | `/portal/ai-interview/:id` | candidate | `/portal/ai-interview/{id}/*`, `/speech/token` |
| Scorecard + recording + transcript | `/app/interviews/:id/scorecard` | `interviews.read` + `recordings.read` | `/interviews/{id}/scorecard`, `/recordings/{id}` |

### M6 Round 2

| Page | Route | Roles | APIs | Dev |
|---|---|---|---|---|
| Assessment library | `/app/assessments` | `aptitude.read` | `/assessments`, `/coding-problems` | FE-A |
| Coding instructions | `/portal/round2/:id` | candidate | `/portal/round2/{id}/start` | FE-A |
| Code editor (Monaco, run/submit) | `/portal/round2/:id/code/:problem` | candidate | `/portal/submissions/run|submit`, `/events` | FE-A |
| Debugging task | `/portal/round2/:id/debug/:task` | candidate | same | FE-B |
| Real-time problem | `/portal/round2/:id/problem/:task` | candidate | same | FE-B |
| Project task submission | `/portal/round2/:id/project/:task` | candidate | `/files/upload-url`, submit | FE-B |
| Round 2 report + plagiarism | `/app/round2/:id/report` | `interviews.read` | `/round2/{id}/report`, `/submissions/{id}/plagiarism` | FE-B |

### M7 Client portal, HR, offer, onboarding

| Page | Route | Roles | APIs |
|---|---|---|---|
| Client dashboard / job requests | `/client`, `/client/job-requests` | client | `/client/jobs`, `/job-requests` |
| Shared candidates + approve/comment | `/client/candidates` | client | `/client/candidates`, `/decision` |
| Client offers & joinings | `/client/offers` | client | `/client/offers` |
| HR interview (full history + Hire Confidence) | `/app/hr-interview/:applicationId` | `interviews.approve` | `/candidates/{id}/timeline`, `/hire-confidence`, `/hr-feedback` |
| Offer editor + preview | `/app/offers/:id` | `offers.create/approve` | `/offer-templates`, `/offers`, `/approve`, `/send` |
| Candidate offer accept (OTP) | `/portal/offers/:id` | candidate | `/portal/offers`, `/accept`, `/decline` |
| Onboarding checklist (HR) | `/app/onboarding/:applicationId` | `onboarding.read` | `/onboarding/{id}/documents`, `/verify` |
| Onboarding upload (candidate) | `/portal/onboarding` | candidate | `/portal/onboarding/documents` |

### Chatbot

| Page | Route | Roles | APIs |
|---|---|---|---|
| Chat widget | on `/careers/*` and `/portal/*` | public / candidate | `/chat/sessions`, `/messages`, `/language` |
| Handover queue | `/app/chat/handovers` | `candidates.update` | `/chat/handovers` |

### Dashboards & reports

| Page | Route | Roles | APIs | Dev |
|---|---|---|---|---|
| Management dashboard | `/app/dashboard` | `reports.read` (all) | `/reports/overview`, `/funnel` | Dashboards |
| Recruiter dashboard | `/app/dashboard/me` | `reports.read` (own) | `/reports/overview?recruiter=me` | Dashboards |
| Live funnel | `/app/dashboard/funnel` | `reports.read` | `/reports/funnel` | Dashboards |
| Reports (filters + export) | `/app/reports/:name` | `reports.read`, `reports.export` | `/reports/{name}`, `/export` | Reports |
| Recruiter performance / client reports | `/app/reports/recruiters`, `/app/reports/clients` | `reports.read` | `/reports/recruiters` | Reports |

### Candidate portal home

| Page | Route | APIs |
|---|---|---|
| My applications & status | `/portal` | `/portal/applications` |
| My profile | `/portal/profile` | `/portal/profile` |
| My data (download / delete) | `/portal/privacy` | `/portal/data-export`, `/portal/data-deletion` |

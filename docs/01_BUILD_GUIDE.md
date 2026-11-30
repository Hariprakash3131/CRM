# 01 — Build Guide: Recruitment & Staffing CRM

> **Status: DRAFT v0.1 (28-11-2026)** — written from the project brief v1.0 (`docs/brief.docx`, kept
> local, not in Git) and `CLAUDE.md`. The brief wins wherever this guide disagrees. Module owners:
> review your Part C tables and Part D endpoints and correct them in a PR.

Contents: **Part A** architecture · **Part B** build order (Step 0–12) · **Part C** database tables ·
**Part D** API endpoints.

---

## Part A — Architecture

### A1. System overview

```
 Browser (React SPA, Tailwind)            WhatsApp Cloud API      Job portals (feed/email)
   │  staff app  /app/*                         │ webhook                  │
   │  client portal /client/*                   ▼                          ▼
   │  candidate portal /portal/*      ┌───────────────────────────────────────────┐
   │  career page /careers/*  ──────► │ Django + DRF  (/api/v1, Swagger /api/docs) │
   │                                  │  apps: platform jobs candidates ai_engine  │
   │  WebRTC + MediaPipe (proctoring) │        chatbot aptitude interviews         │
   │  Monaco (code editor)            │        assessments hiring analytics        │
   │                                  └──────┬───────────────┬──────────────┬──────┘
   │  direct upload (SAS URL)                │ ORM (crm_app) │ Celery tasks │ HTTP
   ▼                                         ▼               ▼              ▼
 Azure Blob Storage                 MySQL 8 (crm)      Redis (broker,   Azure OpenAI · Speech ·
 (CVs, clips, recordings, docs)     vw_* views →       cache, perms)    Doc Intelligence · Judge0 ·
                                    crm_report                          Graph · Google · MSG91 · SMTP
```

- **One Django project** (`backend/config`) with one app per module in `backend/apps/`, shared code in
  `backend/common/`.
- **One React app** (`frontend/`) serving four areas by route prefix, each with its own login and guard.
- **Celery worker** runs slow work (CV parsing, AI scoring, messages, PDFs, retention). **Celery beat**
  runs schedules (reminders, offer expiry, retention, daily summary).
- **Judge0** (self-hosted) runs candidate code in a sandbox. It has its own internal Postgres/Redis;
  CRM data never goes there.

### A2. Multi-tenancy

- The tenant is a **company** (`companies`). Every other table has `company_id` (FK, NOT NULL, indexed
  first in every composite index).
- Models inherit `common.models.CompanyScopedModel`; its manager has `.for_company(company)`.
- ViewSets inherit `common.viewsets.BaseCompanyViewSet`, which filters every queryset by
  `request.company` and sets `company_id` on create. A request can never pick another company's id.
- `request.company` comes from the JWT claim `company_id`. Super Admin (support team) may act in
  another company only by sending `X-Company-Id`; every such request is audit-logged.
- Public endpoints (career page, job feed, webhooks) resolve the company from the URL slug / webhook
  config, never from user input in the body.

### A3. Users, portals and tokens

| user_type | Who | Login | Route prefix (API) | Route prefix (UI) |
|---|---|---|---|---|
| `staff` | Super Admin, Admin, HR Manager, Recruiter, Interviewer, Management | email + password | `/api/v1/...` (staff) | `/app/*` |
| `client` | agency client users | email OTP | `/api/v1/client/...` | `/client/*` |
| `candidate` | candidates | email OTP | `/api/v1/portal/...` | `/portal/*` |

- JWT (simplejwt) access 30 min / refresh 7 days, rotating, blacklist on logout.
- Claims: `user_id`, `company_id`, `user_type`, `role_ids`, `perm_version`.
- Permission classes `IsStaffUser`, `IsClientUser`, `IsCandidateUser` reject other token types
  (403 `wrong_portal`). Staff views use `HasModulePermission`.

### A4. Permissions (brief 4A)

- Tables: `roles`, `permissions` (module, action), `role_permissions` (role, permission, scope),
  `user_roles`.
- Actions: `create, read, update, delete, approve, override, export` (+ module-specific such as
  `review`, `take`, `attend`, `reschedule`, `accept`, `upload`, `feedback`).
- Scopes: `all` (whole company) · `team` (records owned by the user's team) · `own` (records the user
  owns/created) · `assigned` (records assigned to the user, e.g. interviewer, shared with client).
- A view declares `module = "jobs"`; `HasModulePermission` maps HTTP method → action (GET=read,
  POST=create, PUT/PATCH=update, DELETE=delete; extra actions declare their own), looks up the
  user's best scope for (module, action) and the queryset is narrowed with
  `scope_queryset(qs, user, scope)` implemented per model (`owner_field`, `team_field`,
  `assigned_field`).
- The resolved permission map is cached in Redis per user: key `perm:{user_id}:{perm_version}`.
  Changing a role or user role bumps `perm_version` → the next request reloads it (no stale cache).
- Never check role *names* in code. Seeds create the system roles and matrix; Admin edits them.

### A5. Conventions

- REST, JSON, snake_case. Base `/api/v1`. Pagination `{count, next, previous, results}` (page size 25,
  max 100). Errors: `{ "code": "validation_error", "message": "…", "fields": {"email": ["…"]} }`.
- Statuses are enums exactly as in brief §5. All status changes go through
  `candidates.services.change_status(...)` / `jobs.services.change_job_status(...)`, which write
  `status_history` and `timeline_events`.
- Money: integer rupees (CTC per year). Phones: E.164 `+91XXXXXXXXXX`. Times: UTC in DB, shown in
  Asia/Kolkata.
- Sensitive fields (phone, email, ID documents, bank, salary) use `EncryptedField` (AES via
  `cryptography` Fernet; key `FIELD_ENCRYPTION_KEY`). Look-ups use `email_hash` / `phone_hash`
  (HMAC-SHA256 of the normalised value with `FIELD_HASH_KEY`).
- Files: browser → Azure Blob with a 10-minute SAS URL from `POST /files/upload-url`; DB stores the
  blob path only. Downloads also via short-lived SAS URLs and are audit-logged for recordings/clips.
- Long work → Celery; the endpoint returns `202 {task_id, status}` and the client polls the resource.
- Audit: `AuditMixin` + `audit.log(...)` for every recording/clip view, override, decision, export,
  deletion, role change, login as another company.
- AI: only `apps/ai_engine/service.py` calls Azure OpenAI; every call writes `ai_results`.

### A6. Environments

| Env | Where | DB user for app | Migrations |
|---|---|---|---|
| dev | docker compose on laptop | crm_app | `migrate` one-shot service (crm_migrate) |
| CI | GitHub Actions MySQL service | crm_app / crm_migrate for tests | in CI |
| staging | Azure (deploy from `develop`) | crm_app | GitHub Actions `deploy.yml`, crm_migrate |
| prod | Azure (deploy from `main`) | crm_app | GitHub Actions `deploy.yml`, crm_migrate |

MySQL users (brief 4A): `crm_app`, `crm_migrate`, `crm_report`, `crm_backup`, `crm_admin` —
see `infra/mysql-init.sql`.

---

## Part B — Build order

Each step = one phase prompt (P0–P14 in the master prompt). A step is done when its tests pass and
Swagger shows its endpoints.

| Step | Phase | Module | Delivers | Week |
|---|---|---|---|---|
| 0 | P0 | Foundation | repo, docker compose, settings split, health, Swagger, CI, MySQL users | 1 · D1 |
| 1 | P1 | M1 Platform | tenancy, users, roles/permissions, JWT staff + OTP portals, messaging, audit | 1 · D1–2 |
| 2 | P2 | All | every table + migrations, reporting views, `seed_demo` | 1 · D2 |
| 3 | P3 | AI engine | `ai_engine.service` (parse, match, questions, score, chat, hire confidence), fake mode | 1 · D3–5 |
| 4 | P4 | M2 Jobs | jobs + approval, career page API, applications, duplicates, job feed, email ingest | 1 · D3–5 |
| 5 | P5 | M3 Screening | CV pipeline, match %, cutoffs, fake-CV flags, blind mode, override, talent pool | 1 · D3–5 |
| 6 | P6 | Chatbot | slot-filling bot, languages, WhatsApp webhook, handover | 2 |
| 7 | P7 | M4 Aptitude | question bank, papers, 3-strike proctoring, integrity, review, pass rule | 2 |
| 8 | P8 | M5 Interviews | slots, calendar sync, reminders, AI interview, scorecard, reschedule/no-show | 2 |
| 9 | P9 | M6 Round 2 | assessments, Judge0, test-case scoring, plagiarism, report | 2 |
| 10 | P10 | M7 Client + HR | client portal, sharing, HR feedback guard, Hire Confidence | 3 |
| 11 | P10 | M7 Offer + onboarding | offers (approve, send, remind, expire, OTP accept), documents, joining | 3 |
| 12 | P11–P12 | Analytics, privacy | dashboards/exports, retention, data export/deletion, security, performance | 3 |

### Step 0 — Foundation (done in P0)
`docker compose up` starts MySQL 8.4, Redis, Judge0, api, worker, beat; `/api/v1/health/`;
`/api/docs/`; CI (lint, tests, schema, privilege check); `infra/mysql-init.sql`.

### Step 1 — Platform (M1)
1. `common/`: `CompanyScopedModel`, `TimeStampedModel`, `EncryptedField`, `hashing.hmac_hash`,
   `BaseCompanyViewSet`, `HasModulePermission`, portal permission classes, `AuditMixin`,
   exception handler (error format), pagination, `request.company` middleware.
2. `apps/platform` models (Part C · M1) and the custom `User` (`AUTH_USER_MODEL`).
3. Auth: staff login/refresh/logout/me; portal OTP request/verify; JWT claims; portal separation.
4. `seed_roles` management command: 8 system roles + matrix (Part C · M1 seed table).
5. Messaging: `platform.messaging.send_email/send_sms/send_whatsapp` Celery tasks rendering
   `message_templates`, writing `message_logs`; provider interface with `console` (dev) and real
   providers (SMTP, MSG91, WhatsApp Cloud).
6. Endpoints Part D · M1. Tests: tenant isolation, scopes, portal separation, OTP expiry/reuse,
   role change takes effect.

### Step 2 — All tables + seed
Models and migrations for every table in Part C; `vw_*` reporting views in a migration that grants
`SELECT` on each view to `crm_report`; `seed_demo` (2 fictional companies, every role, 3 jobs,
30 candidates with sample CVs, question bank, a test, an assessment with test cases, an agency client).

### Step 3 — AI engine
`service.py` functions: `parse_resume`, `match_job`, `generate_questions`, `score_answer`,
`chat_reply`, `hire_confidence`, `embed`. Versioned prompts in `apps/ai_engine/prompts/<name>/vN.md`.
JSON-schema validation; retry once when invalid or reason/evidence missing; `ai_results` row per call;
`ai_usage_daily` per company; fairness filter; `AI_FAKE_MODE=true` returns deterministic outputs.

### Step 4 — Jobs (M2)
Job state machine Draft → Pending approval → Open → On hold → Closed(filled/cancelled); approval by
HR Manager or client; job_rounds with pass marks; public career API; application (multipart CV);
bulk upload; duplicate check by `email_hash`/`phone_hash`; sources; XML/JSON job feed; application
email ingest (IMAP/Graph poll in Celery); hiring_costs.

### Step 5 — Screening (M3)
Pipeline: file → text (pdfplumber / python-docx / Document Intelligence) → `parse_resume` → profile
tables → `match_job` with job weights (default 40/25/15/10/10) → `screening_results` → cutoff
(≥60 Shortlisted, 40–59 Recruiter review, <40 Not qualified) → auto message. Fake-CV checks into
`cv_flags`. Override with reason + audit. Blind serializers. Compare. Talent pool.

### Step 6 — Chatbot
Sessions/messages, slot-filling flow, language switch (en/ta/hi), status check, slot booking, saves to
candidate profile, low-confidence handover, WhatsApp webhook (GET verify, POST with
`X-Hub-Signature-256` check). Same bot core for web widget and WhatsApp.

### Step 7 — Aptitude + proctoring (M4)
Question bank (+CSV import), tests, random paper by difficulty, randomised order, timer, auto marking,
precheck + consent, violations with server-side 3-strike machine, integrity score, clip upload,
review queue (Valid/Malpractice + reason), pass rule (>50% and review cleared) → Aptitude passed →
Round 1 scheduling task.

### Step 8 — Scheduling + AI interview (M5)
Availability, slots, candidate pick, Graph/Google sync, reminders (beat), reschedule once, no-show
rule, AI interview (8–12 questions, 20–30 min, follow-ups), scorecard 35/25/20/10/10 (Pass ≥60%),
recording after consent, transcript, Azure Speech token endpoint.

### Step 9 — Round 2 (M6)
Assessment library by role, coding problems with visible/hidden test cases, Judge0 client, run vs
submit, weighted scoring, other task types, AI evaluation, integrity events, plagiarism
(normalised token similarity), report, Pass ≥60%.

### Step 10–11 — Client portal, HR, offer, onboarding (M7)
Clients, client users, job requests → jobs, client job approval, share candidates, client
approve/reject/comment, HR feedback guard, Teams/Meet link, Hire Confidence (AI + WeasyPrint PDF),
offer templates, offer flow draft → approved → sent → day-5 reminder → day-7 expired / accepted (OTP,
time, IP) / declined (reason → next best), onboarding documents verify/reject + re-upload, joining.

### Step 12 — Analytics, privacy, security
Dashboard endpoints on `vw_*` only, filters, Excel/PDF export, forecast, daily summary email;
consent gates, retention job, data export/deletion, encryption verification, rate limits, OTP
lockout, security headers, N+1 audit, pagination everywhere.

---

## Part C — Database tables

Every table except `companies` has `company_id BIGINT NOT NULL` (FK → companies) and
`created_at`, `updated_at`. 🔒 = encrypted field; `#` = HMAC hash column for look-ups.
Indexes start with `company_id`.

### M1 Platform (`apps/platform`)

| Table | Main columns | Notes |
|---|---|---|
| companies | id, name, slug (unique), legal_name, logo_path, timezone, is_active, is_platform (support company) | tenant root (no company_id) |
| teams | id, company_id, name, lead_user_id | enables scope `team` |
| users | id, company_id, user_type (staff/client/candidate), full_name, email 🔒, email_hash #, phone 🔒, phone_hash #, password (staff only), team_id, is_active, is_platform_admin, perm_version, last_login, client_id (client users, M7), candidate_id (candidate users, M3) | unique (company_id, user_type, email_hash) |
| roles | id, company_id, name, description, is_system, user_type | 7 brief roles + Super Admin; is_system roles cannot be deleted |
| permissions | id, company_id, module, action, description | catalogue seeded per company by `seed_roles`; unique (company_id, module, action) |
| role_permissions | id, company_id, role_id, permission_id, scope (all/team/own/assigned) | unique (role_id, permission_id) |
| user_roles | id, company_id, user_id, role_id, assigned_by_id | unique (user_id, role_id) |
| company_settings | id, company_id, key, value_json, updated_by_id | e.g. screening.weights, screening.cutoffs, proctoring.third_strike_action, retention.days, offer.validity_days, blind_mode |
| message_templates | id, company_id, code, channel (email/sms/whatsapp), language (en/ta/hi), subject, body, is_active, provider_template_id | unique (company_id, code, channel, language) |
| message_logs | id, company_id, template_id, channel, to_address 🔒, to_hash #, to_masked, subject, body 🔒, status (queued/sent/failed/delivered), provider, provider_message_id, error, attempts, related_type, related_id, sent_at | body is encrypted (may hold OTP codes); only the log id goes through Celery |
| notifications | id, company_id, user_id, kind, title, body, link, is_read, read_at | bell |
| audit_logs | id, company_id, actor_id, actor_type, action, object_type, object_id, reason, changes_json, ip, user_agent, created_at | append-only (no update/delete in app) |
| consents | id, company_id, user_id, kind (data_use/recording/proctoring), version, granted, context_type, context_id, ip, user_agent, created_at, withdrawn_at | DPDP Act |
| otp_codes | id, company_id, user_id, purpose (login/offer_accept), code_hash, expires_at, attempts, max_attempts, used_at, ip | 6 digits, 10 min, 5 attempts, single use |
| subscriptions | id, company_id, plan, seats, status, marketplace_subscription_id, starts_at, ends_at | Azure Marketplace webhook |
| integrations | id, company_id, kind (smtp/msg91/whatsapp/outlook/google/teams/azure_openai), config 🔒 (JSON), is_enabled, last_checked_at, status | secrets encrypted |

**Seed — system roles (`seed_roles`)**: Super Admin, Admin, HR Manager, Recruiter, Interviewer,
Management, Client, Candidate (`is_system=True`, created for every company).

**Seed — permission matrix (brief 4A)** — module codes and scopes:

| Module (code) | Admin | HR Manager | Recruiter | Interviewer | Management | Client | Candidate |
|---|---|---|---|---|---|---|---|
| Jobs (`jobs`) | CRUD all | CRUD + approve all | C, R/U own | R assigned | R all | R own, approve own | R (open jobs) all |
| Candidates (`candidates`) | CRUD all | CRUD all | C, R/U own | R assigned | R all | R assigned (shortlisted & shared) | R/U own |
| AI screening (`screening`) | R all | R + override all | R + override own | R assigned | R all | R assigned (summary) | R own (status) |
| Aptitude & question bank (`aptitude`) | CRUD all | CRUD all | C/R/U all | R all | – | – | take own |
| Proctoring reports & clips (`proctoring`) | R all | R + review all | R + review own | – | – | – | – |
| Interviews (`interviews`) | CRUD all | CRUD + approve all | C/R/U own | R/U assigned | R all | R + feedback assigned | attend + reschedule own |
| Recordings & transcripts (`recordings`) | R all | R all | R own | R assigned | – | R assigned (if company setting allows) | – |
| Offers (`offers`) | CRUD + approve all | CRUD + approve all | C (draft) own | – | R all | R own | accept/reject own |
| Onboarding documents (`onboarding`) | CRUD all | CRUD + approve(verify) all | R own | – | – | – | upload/R own |
| Dashboards & reports (`reports`) | R + export all | R + export all | R own | R own | R + export all | R own | – |
| Users, roles, settings (`settings`) | CRUD all | R all | – | – | – | – | – |
| Audit log (`audit`) | R + export all | R all | – | – | – | – | – |
| Messages & templates (`messages`) | CRUD all | CRUD all | R all | – | – | – | – |

Super Admin: every permission, scope `all`. "Recruiter: own" = jobs they own and candidates of those
jobs. Interviewer "assigned" = interviews assigned to them and those candidates. Client "assigned" =
own client's jobs and candidates shared with the client.

### M2 Jobs (`apps/jobs`)
jobs (id, company_id, client_id, title, slug, description, skills_json, min_exp_months, max_exp_months,
qualification, salary_min, salary_max, location, work_mode, openings, status, close_reason,
screening_weights_json, cutoffs_json, owner_id, team_id, approved_by_id, approved_at, published_at,
blind_mode) · job_rounds (job_id, round_type, order, pass_mark, config_json) · job_approvals
(job_id, approver_id, decision, comment) · sources (code, name, kind) · applications (job_id,
candidate_id, source_id, status, applied_at, duplicate_of_id, referral_by) · application_emails
(message_id, from_hash, subject, received_at, processed, application_id) · job_feeds (kind, token) ·
hiring_costs (job_id, source_id, amount, note, spent_on).

### M3 Candidates (`apps/candidates`)
candidates (id, company_id, full_name, email 🔒, email_hash #, phone 🔒, phone_hash #, gender,
date_of_birth, photo_path, location, total_exp_months, current_ctc 🔒, expected_ctc 🔒,
notice_days, status, owner_id, blind_until_shortlisted) · candidate_files (cv_path, mime, text_hash,
parsed_at, parse_status) · candidate_skills · candidate_experience · candidate_education ·
candidate_projects · screening_results (application_id, ai_result_id, score, breakdown_json,
matched_skills_json, missing_skills_json, experience_gap_months, evidence_json, decision,
overridden_by_id, override_reason) · cv_flags (kind, detail_json, status, reviewed_by_id) ·
status_history (candidate_id, application_id, from_status, to_status, actor_id, reason) ·
timeline_events (candidate_id, kind, title, payload_json, actor_id) · talent_pool (candidate_id,
tags_json, added_by_id) · data_requests (candidate_id, kind export/delete, status, file_path).

### AI engine (`apps/ai_engine`)
ai_results (company_id, function, object_type, object_id, score, reason, evidence_json, output_json,
model, prompt_version, input_tokens, output_tokens, cost_inr, latency_ms, status, error) ·
ai_usage_daily (company_id, date, function, calls, tokens, cost_inr) · skill_embeddings (skill_norm,
model, vector_json).

### Chatbot (`apps/chatbot`)
chat_sessions (channel web/whatsapp, candidate_id, wa_id_hash, language, state, slots_json,
handed_over_to_id) · chat_messages (session_id, direction, text, ai_result_id, confidence) ·
whatsapp_events (raw_json, signature_ok).

### M4 Aptitude (`apps/aptitude`)
question_bank (topic, difficulty, kind, text, options_json, answer_json, marks) · tests (name,
job_id, duration_min, counts_by_difficulty_json, pass_percent, validity_hours) · test_invites
(test_id, application_id, token_hash, expires_at) · test_attempts (invite_id, status, started_at,
submitted_at, strikes, frozen, integrity_score, score, percent, review_status, reviewed_by_id,
review_reason) · attempt_questions (attempt_id, question_id, order) · answers (attempt_id,
question_id, answer_json, is_correct, time_ms) · violations (attempt_id, kind, points, occurred_at,
clip_path, strike_no) · precheck_results (attempt_id, camera, mic, screen, id_match_score).

### M5 Interviews (`apps/interviews`)
interviewer_availability · interview_slots · interviews (application_id, round, kind ai/human,
status, slot_id, interviewer_id, meeting_link, reschedule_count, no_show_count) · ai_interview_questions
· ai_interview_answers · recordings (interview_id, path, consent_id, duration_s, delete_after) ·
transcripts · scorecards (interview_id, technical, problem_solving, practical, communication,
confidence, total, result, ai_result_id) · calendar_events.

### M6 Assessments (`apps/assessments`)
assessments (role, kind, title, duration_min, pass_percent) · coding_problems · test_cases
(problem_id, input, expected_output, is_hidden, weight) · assessment_attempts · submissions
(language_id, code, status, passed, total, score, judge0_tokens_json) · code_integrity_events ·
plagiarism_matches (submission_id, other_submission_id, similarity) · round2_reports.

### M7 Hiring (`apps/hiring`)
clients · client_users · job_requests · candidate_shares (application_id, client_id, shared_by_id) ·
client_feedback (decision, comment) · hr_feedback (decision, reason, notes) · hire_confidence_reports
(ai_result_id, pdf_path) · offer_templates · offers (status draft/approved/sent/accepted/declined/
expired, ctc 🔒, breakup_json 🔒, joining_date, valid_until, accepted_at, accepted_ip, decline_reason)
· onboarding_documents (kind, path, status, reject_reason, verified_by_id) · joinings (status,
joined_on).

### Privacy & security (P12)
**portal**: GET `/portal/data-requests` · POST `/portal/data-export` (zip emailed when ready) ·
GET `/portal/data-requests/{id}/download` (audited) · POST `/portal/data-deletion` ·
**staff**: GET `/data-requests` · POST `/data-requests/{id}/decide` `{approve, reason}`
(candidates.delete; refusal needs a reason).
Notes: deletion anonymises the person (identity, contact, files, recordings, clips, ID photos,
chat text, interview transcripts, message bodies, profile rows) and keeps anonymous scores.
Retention (beat 02:30): recordings, proctoring clips / screenshots and ID photos older than
`retention.recording_days` are deleted and audit logged; scores and reports stay; exports are
kept 7 days. Every API is rate limited (per user 600/min, per IP 60/min, auth endpoints 10/min);
a staff email is locked for 15 min after 10 wrong passwords; OTP codes lock after 5 attempts.
Security headers on every API response (CSP none, no framing, nosniff, no-store,
Permissions-Policy, COOP). Every list endpoint is paginated; indexes start with company_id except
the beat indexes that scan all companies.

### Analytics (`apps/analytics`) — reporting views (no PII, no individual salary)
vw_job_funnel · vw_applications_daily · vw_screening_stats · vw_aptitude_stats · vw_interview_stats ·
vw_offer_stats · vw_time_to_hire · vw_cost_per_hire · vw_source_quality · vw_recruiter_performance ·
vw_integrity_pending. `SELECT` on each granted to `crm_report` only.

---

## Part D — API endpoints (`/api/v1`)

Auth column: **P** public · **S** staff JWT · **C** client JWT · **K** candidate JWT. Permission =
`module.action` checked by `HasModulePermission`.

### M1 Platform

| Method & path | Auth | Permission | Purpose |
|---|---|---|---|
| POST `/auth/login` | P | – | staff email + password (+ optional company slug) → access, refresh |
| POST `/auth/refresh` | P | – | rotate refresh token |
| POST `/auth/logout` | S/C/K | – | blacklist refresh token |
| GET `/auth/me` | S/C/K | – | user, company, user_type, roles, permission map (for hiding buttons) |
| POST `/auth/otp/request` | P | – | portal login: `{company, email, user_type}` → sends email OTP (always 202) |
| POST `/auth/otp/verify` | P | – | `{company, email, user_type, code}` → access, refresh |
| POST `/auth/password/change` | S | – | change own password |
| GET/PATCH `/company` | S | settings.read / settings.update | current company profile |
| GET/PUT `/company/settings` | S | settings.read / settings.update | key/value settings |
| CRUD `/users` | S | settings.* | staff/client users of the company; `POST /users/{id}/deactivate` |
| GET/PUT `/users/{id}/roles` | S | settings.update | assign roles (bumps perm_version) |
| CRUD `/teams` | S | settings.* | teams |
| CRUD `/roles` | S | settings.* | roles (system roles: no delete) |
| GET/PUT `/roles/{id}/permissions` | S | settings.update | matrix rows `{permission_id, scope}` |
| GET `/permissions` | S | settings.read | permission catalogue |
| CRUD `/message-templates` | S | messages.* | templates; `POST /message-templates/{id}/preview` |
| GET `/message-logs` | S | messages.read | sent messages (masked) |
| POST `/messages/send` | S | messages.create | send a template to a user/candidate (async) |
| GET `/notifications` · POST `/notifications/{id}/read` · POST `/notifications/read-all` | S/C/K | – (own) | bell |
| GET `/audit-logs` | S | audit.read | filter by actor, action, object, date |
| GET/POST `/portal/consents` · GET `/consents` | K / S | own / candidates.read | candidate records own consent / staff view |
| GET/PUT `/subscription` | S | settings.read / settings.update | plan, seats |
| POST `/marketplace/webhook` | P (signed) | – | Azure Marketplace events |
| CRUD `/integrations` · POST `/integrations/{id}/test` | S | settings.* | integration configs (secrets write-only) |

### M2 Jobs
CRUD `/jobs` · POST `/jobs/{id}/submit` · POST `/jobs/{id}/approve` · POST `/jobs/{id}/reject` ·
POST `/jobs/{id}/hold` · POST `/jobs/{id}/reopen` · POST `/jobs/{id}/close` ·
GET/PUT `/jobs/{id}/rounds` (PUT replaces the list) · CRUD `/sources` (read: jobs.read; write:
settings.*) · GET `/applications` · POST `/applications/bulk-upload` (202; poll
GET `/bulk-uploads/{id}`) · CRUD `/job-feeds` (settings.*) · CRUD `/hiring-costs` ·
**public**: GET `/public/{company}/jobs` · GET `/public/{company}/jobs/{slug}` ·
POST `/public/{company}/jobs/{slug}/apply` · GET `/public/{company}/feed.xml|feed.json`
(`?feed=<token>` from `/job-feeds` tags apply links with the portal's source).

Notes (P4): the candidate status lives on `applications.status` (one candidate can apply to many
jobs), not on `candidates`. Approve = publish (status Open). Clients approve their own agency
jobs through the same `/jobs/{id}/approve|reject` (client JWT, scope assigned). Applying twice
for the same job answers 409 `already_applied`; a match on email/phone for another job links to
the existing candidate and sets `applications.duplicate_match`.

### M3 Candidates
CRUD `/candidates` · GET `/candidates/{id}/timeline` · GET `/candidates/{id}/screening` ·
POST `/screening-results/{id}/override` · GET `/candidates/compare?ids=` · POST `/candidates/{id}/status`
· GET/POST `/cv-flags` · POST `/cv-flags/{id}/review` · CRUD `/talent-pool` · POST `/files/upload-url` ·
**portal**: GET/PATCH `/portal/profile` · GET `/portal/applications` · POST `/portal/data-export` ·
POST `/portal/data-deletion`.

Notes (P5): `POST /candidates/{id}/status` takes `{application, status, reason}` for the manual
side statuses rejected / on_hold / withdrawn (reason always required, audit logged);
`POST /candidates/{id}/rescreen` `{application}` queues screening again (screening.override).
Screening runs in Celery right after an application is saved; scanned CVs use Azure Document
Intelligence when configured, otherwise the file is marked `needs_ocr` and the recruiter is
notified. Blind mode hides name, email, phone, photo, gender, date of birth and college until
the candidate has been Shortlisted for any job. Recruiter review (40–59) sends no message.

### AI engine
GET `/ai/results/{id}` · GET `/ai/usage` (settings.read) — functions are internal (no public endpoint
to call the model).

### Chatbot
POST `/chat/sessions` · POST `/chat/sessions/{id}/messages` · POST `/chat/sessions/{id}/language` ·
GET/POST `/webhooks/whatsapp` · GET `/chat/handovers` · POST `/chat/handovers/{id}/take`.
Also GET `/chat/sessions/{id}/messages?after=` (widget polls for recruiter replies) and
POST `/chat/handovers/{id}/reply|release`. Web sessions return a `token` that the widget sends as
`X-Chat-Token`. Notes (P6): consent first, then name / email / phone are asked by bot code (the
fairness filter strips contact details before any AI prompt); the eight profile slots go through
`ai_engine.chat_reply`; a CV completes the application via the shared `submit_application`
(source `chatbot` or `whatsapp`), which queues screening. Status check and slot booking only for
verified identities (WhatsApp number, or a signed-in candidate on the web). WhatsApp POSTs need a
valid `X-Hub-Signature-256` (app secret); the company is found from `phone_number_id`.

### M4 Aptitude
CRUD `/questions` · POST `/questions/import` · CRUD `/tests` · POST `/tests/{id}/invite` ·
**portal**: GET `/portal/tests/{token}` · POST `/portal/tests/{token}/precheck` ·
POST `/portal/tests/{token}/consent` · POST `/portal/tests/{token}/start` ·
POST `/portal/attempts/{id}/answers` · POST `/portal/attempts/{id}/violations` ·
POST `/portal/attempts/{id}/clip-url` · POST `/portal/attempts/{id}/submit` ·
**staff**: GET `/attempts/{id}/report` · GET `/proctoring/review-queue` · POST `/attempts/{id}/review`.
Also GET `/portal/attempts/{id}` (resume), GET `/attempts` and GET `/attempts/{id}/evidence?violation=&kind=`
(short-lived clip link, audit logged). Portal attempt calls send the invite token as `X-Test-Token`.
Notes (P7): the attempt row is created with the invite; `clip-url` also serves the ID photo
(`kind=id_photo`) before the precheck. Start is refused until camera, microphone, full-screen share,
full screen, ID photo + face match (browser score ≥ 0.60, photo kept for the reviewer) and both
consents (proctoring, recording) are recorded. Strikes: 1 warning, 2 final warning, 3 freeze (or
terminate when `proctoring.third_strike_action` = terminate); integrity = max(0, 100 − points).
Any violation → review pending and status Under integrity review; nobody is rejected before the
review, and Malpractice is refused when the only violations are eye movement. Pass = percent above
the test's pass mark (50 → 50% fails) and review cleared → Aptitude passed → Round 1 interview
(pending slot) + email. Valid review on a frozen test can resume the time left. Beat auto-submits
overdue attempts every minute. Uploads: Azure Blob SAS when `AZURE_STORAGE_*` is set, otherwise
signed local `/files/local/<token>` URLs (dev).

### M5 Interviews
CRUD `/availability` · GET `/interviews` · POST `/interviews` · POST `/interviews/{id}/reschedule` ·
POST `/interviews/{id}/no-show` · GET `/interviews/{id}/scorecard` · GET `/recordings/{id}` (audited) ·
**portal**: GET `/portal/slots` · POST `/portal/interviews/{id}/book` · POST `/portal/interviews/{id}/reschedule`
· POST `/portal/ai-interview/{id}/start` · POST `/portal/ai-interview/{id}/answer` ·
POST `/portal/ai-interview/{id}/finish` · GET `/speech/token`.
Also: GET/DELETE `/slots`, POST `/slots/generate`, GET `/portal/interviews`, GET `/portal/ai-interview/{id}`
(state + current question), POST `/portal/ai-interview/{id}/recording-url` and `/recording`.
Notes (P8): portal calls use the candidate JWT (email OTP login). Booking moves Aptitude passed →
Round 1 scheduled and sends the invitation (email + WhatsApp); a calendar event is created in the
company calendar (Outlook Graph or Google, from integrations; none configured = no sync) and moved
on reschedule. The candidate may reschedule `interviews.reschedule_limit` times (1); staff moves
need a reason, are audited and do not use it. No-show: 1st miss → back to waiting for a slot +
reminder; 2nd → interview No-show and application No-show (AI interviews detected by beat).
Reminders 24 h and 1 h before. AI interview: join 10 min before to 15 min after; questions from
`ai.generate_questions` (job + CV); each answer scored by `ai.score_answer`; a weak answer (< 60)
gets one follow-up right after it (max 3); scorecard = average per dimension over the main
questions (unanswered = 0, a follow-up can lift its question) × weights 35/25/20/10/10; Pass ≥ 60
→ Round 1 passed; Fail notifies the recruiter (a person rejects). Recording upload only with the
candidate's recording consent; the transcript (all Q/A) is linked to the recording; every
`/recordings/{id}` view is audit logged.

### M6 Assessments
CRUD `/assessments` · CRUD `/coding-problems` (+ test cases) · **portal**: POST `/portal/round2/{id}/start`
· POST `/portal/submissions/run` · POST `/portal/submissions/submit` · POST `/portal/round2/{id}/events`
· **staff**: GET `/round2/{id}/report` · GET `/submissions/{id}/plagiarism`.
Also: GET `/assessments/languages`, POST `/round2/assign`, GET `/round2`, POST `/round2/{id}/review`,
GET `/portal/round2`, GET `/portal/round2/{id}`, POST `/portal/round2/{id}/finish`,
POST `/portal/round2/{id}/upload-url` (project files), GET `/portal/submissions/{id}` (poll).
Notes (P9): portal calls use the candidate JWT. Run = visible cases (+ optional custom stdin), not
scored; Submit = all cases incl. hidden, score = passed case weight / total weight × task max; the
last Submit per task counts; hidden inputs/outputs never leave the server. Real-time and project
tasks are scored by `ai.score_answer` against the task rubric. Round 2 % = Σ(task score / max ×
task weight) / Σ weights; Pass ≥ assessment pass mark (60). The AI-written evaluation comes from
`ai.evaluate_round2`. Flags: plagiarism (normalised-token 5-gram Jaccard ≥ PLAGIARISM_FLAG_AT, other
candidates' final code, same task), ≥ 3 pastes, ≥ 5 tab switches, runner errors. Pass without
flags → Round 2 passed; otherwise a recruiter decides (pass / fail + reason, audited). Judge0
problems never score 0: the submission is marked error and the candidate submits again.
Judge0 on Docker Desktop (cgroup v2) runs with per-process limits (JUDGE0_CGROUPS=false):
Python, C, C++, SQL; JVM / Node languages need cgroups (JUDGE0_CGROUPS=true on a cgroup v1 host).

### M7 Hiring
CRUD `/clients` · CRUD `/clients/{id}/users` · GET/POST `/job-requests` · POST `/job-requests/{id}/convert`
· POST `/applications/{id}/share` · POST `/hr-feedback` · GET `/candidates/{id}/hire-confidence` ·
CRUD `/offer-templates` · CRUD `/offers` · POST `/offers/{id}/approve` · POST `/offers/{id}/send` ·
GET `/onboarding/{application_id}/documents` · POST `/onboarding/documents/{id}/verify` ·
POST `/joinings/{id}` · **client**: GET `/client/jobs` · POST `/client/jobs/{id}/approve` ·
GET `/client/candidates` · POST `/client/candidates/{id}/decision` · GET `/client/offers` ·
**portal**: GET `/portal/offers` · POST `/portal/offers/{id}/accept` (OTP) ·
POST `/portal/offers/{id}/decline` · POST `/portal/onboarding/documents`.
Also: POST `/job-requests/{id}/convert`, GET/POST `/client/job-requests`, GET `/client/candidates/{share_id}`,
POST `/interviews/{id}/meeting-link` (Teams / Meet), POST `/offers/{id}/submit|withdraw`,
GET `/offers/{id}/next-best`, GET `/offers/{id}/pdf`, GET `/onboarding/documents/{id}/file` (audited),
GET/POST `/joinings/{id}`, POST `/portal/offers/{id}/code` (email OTP), GET `/portal/offers/{id}`,
POST `/portal/onboarding/documents/{id}/upload-url`.
Notes (P10): clients see only candidates shared with them (no contact details, no salary;
blind mode respected) and decide approve / reject (comment) / comment; approval moves Round 2
passed → Client approved. Booking an HR interview moves the application to HR interview.
`change_status` refuses Selected — and Rejected / On hold at the HR stage — unless the latest HR
feedback has that decision and a reason (≥ 10 characters). Hire Confidence = `ai.hire_confidence`
over the round results, saved with a WeasyPrint PDF. Offers: draft → submit → approve
(offers.approve) → send (PDF, valid `offer.validity_days` or the template's) → reminder from day
`offer.reminder_day` → expired after the validity (application On hold + next-best) / accepted
with the email OTP (time + IP saved; checklist of 8 documents + joining record) / declined with a
reason (next-best). Joined needs every document verified; Not joined needs a reason (application
Withdrawn + next-best).

### Analytics
GET `/reports/overview` · `/reports/funnel` · `/reports/time-to-hire` · `/reports/cost-per-hire` ·
`/reports/sources` · `/reports/recruiters` · `/reports/integrity` · `/reports/forecast` ·
GET `/reports/{name}/export?file=xlsx|pdf` (name: overview, funnel, sources, recruiters; `file` not
`format`, which DRF reserves) · GET `/reports/drop-off-risk` — filters: `date_from, date_to, job,
recruiter, client, source`.
Notes (P11): every number comes from the `vw_*` views through the `reporting` connection
(MySQL `crm_report`: SELECT on views only — tests run as crm_report too). Dates are IST. Scope
from `reports.read`: all; own → the recruiter's applications; assigned → the client's jobs.
Exports are audit logged; Excel is written with the standard library (no extra package), PDF with
WeasyPrint. Forecast: median past days-to-hire (≥ 3 hires) added to each open job's publish
date. Drop-off risk: days in the current stage ÷ the expected days for that stage (≥ 2 high,
≥ 1 medium). Daily summary email at DAILY_SUMMARY_HOUR (8) to the roles in
`reports.daily_summary_roles` (Management). A reconciliation test recomputes every number from
the base tables on the seed, with each filter.

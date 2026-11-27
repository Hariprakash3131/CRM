# Project: Recruitment & Staffing CRM (AI recruitment CRM)

## Mission
Build an AI recruitment CRM: job posting → application → AI chatbot → AI resume screening → proctored aptitude test → AI interview (Round 1) → coding/practical test (Round 2) → HR interview → offer letter → onboarding, with a client portal for agency clients, a candidate portal, and a live dashboard. AI scores and recommends with evidence at every step; **a human HR person always makes the final hiring decision.**

Deadline: final demo Friday 18-12-2026. Today's work must keep the whole candidate path working on staging, not just individual parts.

## Source of truth
- `docs/brief` (the project brief) — if code and brief disagree, the brief wins; ask before deviating.
- `docs/01_BUILD_GUIDE.md` — architecture, build order, database, APIs.
- `docs/04_FRONTEND_COLLECTION.md` — every page, route, role and API.
- Swagger at `/api/docs` is the live API contract.

## Technology — use ONLY these
- Frontend: React (Vite), HTML, CSS, **Tailwind CSS only for styling (no Bootstrap CSS)**, Bootstrap Icons (icons only), Axios, React Router, Recharts. Monaco editor and MediaPipe in the browser are allowed because the brief requires them. No other UI/state libraries without asking. Drag-and-drop uses native HTML5.
- Backend: Python, Django, Django REST Framework, JWT (simplejwt), Celery + Redis. API docs with drf-spectacular.
- Database: MySQL 8 (no other database).
- AI: Azure OpenAI (text + embeddings); pdfplumber, python-docx, Azure Document Intelligence (scanned CVs); Azure Speech (STT/TTS).
- Proctoring: WebRTC + MediaPipe in browser. Coding: Monaco + self-hosted Judge0.
- Messages: SMTP/Outlook, MSG91 SMS, WhatsApp Business Cloud API. Calendar: Microsoft Graph (Outlook), Google Calendar. Meetings: Teams/Meet links.
- PDF: WeasyPrint. Files: Azure Blob Storage. Hosting: Azure. Code: GitHub.
If something needs a library or service not listed, STOP and ask; do not add it silently.

## Non-negotiable rules
1. **Tenant isolation.** Every table has `company_id`. All models inherit `CompanyScopedModel`. All viewsets inherit the base viewset that filters by the caller's company. One company must never see another's data. Every new endpoint gets a cross-company test.
2. **Permissions from the database.** Use `HasModulePermission` reading `role_permissions` (module, action, scope all/team/own/assigned). Never hard-code role names in views. The frontend only hides buttons; the backend enforces.
3. **One AI service.** Only `apps/ai_engine/service.py` may call Azure OpenAI. Every AI result is saved in `ai_results` with score, reason, evidence, model, prompt version, tokens, cost, time. No score without a reason and evidence. AI never uses gender, religion, caste, age, photo or marital status (and not name/college when blind mode is on). Test this.
4. **AI recommends, humans decide.** Rejections of flagged proctoring tests need a recruiter review. Overrides need a written reason and an audit log row. HR feedback with a reason is required before Selected/Rejected/On hold. No candidate is rejected only for eye movement.
5. **Sensitive data** (phone, email, ID docs, bank, salary) encrypted at field level; keep `email_hash`/`phone_hash` for duplicate checks. Phone stored with +91. Salary stored as integer rupees per year (CTC).
6. **Server is the authority.** 3-strike rule, integrity score, pass/fail, offer validity, reschedule-once and status transitions are enforced on the backend. Never trust the browser's counters.
7. **Audit.** Log every recording/clip view, override, decision, export and deletion with user and time.
8. **Privacy.** Record consent (data use, recording, proctoring) before recording. Recordings/clips auto-delete after 90 days (company setting); scores and reports are kept. Candidates can download and request deletion of their data.
9. **MySQL users.** App connects as `crm_app` (no DROP/ALTER/GRANT). Migrations run as `crm_migrate` in CI only. Dashboards read reporting views as `crm_report` (no PII, no individual salary).
10. **Fictional data only.** Never use or generate real people's data. Seed with fake candidates and sample CVs.
11. **Swagger first.** Before writing logic for an endpoint: add serializer + view stub + schema so the frontend can start. Keep `/api/docs` accurate.
12. **Responsive.** Every page works on desktop and phone.

## Conventions
- API base `/api/v1`; JSON; snake_case; pagination `{count,next,previous,results}`; errors `{code, message, fields?}`.
- Backend apps: platform, jobs, candidates, ai_engine, chatbot, aptitude, interviews, assessments, hiring, analytics. Shared code in `common/`.
- Long work (CV parsing, AI scoring, emails, report generation, retention) runs in Celery; endpoints return quickly with a status to poll.
- Files go browser → Azure Blob via short-lived SAS URL; DB stores the path only.
- Statuses are enums exactly as in the brief (candidate, job, side statuses). Transitions go through one service function that writes `status_history` and `timeline_events`.
- Git: one branch per task `feature/M4-proctoring`; small commits; PR to `develop`; never commit secrets or `.env`.
- Python: type hints on service functions, black + ruff. React: function components, one component per file, API calls only in `src/api/*`, no business rules in components.
- Tests: pytest for backend (services + permissions + tenant isolation), a smoke test per page for frontend.

## Working method for every task
1. Restate the task and list the files you will touch.
2. Read the relevant part of the brief and the build guide.
3. Add/adjust Swagger contract and models/migrations.
4. Write tests (permission, tenant, happy path, one failure path), then implement.
5. Run tests, lint, and the app; check the feature in the browser when it has UI.
6. Summarise: what changed, how verified, what is next. If blocked or unsure, ask a precise question instead of guessing.

## Definition of done
Works on desktop and phone; only the right role and company can see the data; no errors; tests pass; Swagger updated; merged and visible on staging.

## Final acceptance (all 13 must pass before the demo)
1 job→approve→publish, apply from career page & WhatsApp, duplicate caught · 2 chatbot collects details+CV, match % with reasons, auto shortlist/reject email · 3 test won't start without camera/mic/screen share; tab switch, second face and leaving camera logged with clips; 3rd violation freezes · 4 flagged test reviewed before rejection; >50% → Round 1 · 5 Round 1 auto-booked, AI interview from CV, consented recording, scorecard Pass/Fail · 6 Round 2 code runs in browser, scored by test cases, copy flagged · 7 client approves; HR sees history + Hire Confidence and selects with feedback · 8 offer approved, sent, OTP accepted; documents verified; joining confirmed · 9 every AI score shows reason+evidence; every override has reason and audit row · 10 two companies isolated; roles see only their data; candidates/clients can't open staff screens · 11 recordings deleted after retention; candidate can download/delete data · 12 dashboard numbers match data; Excel/PDF export · 13 every page works at phone size.

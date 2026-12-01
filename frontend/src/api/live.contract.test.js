// @vitest-environment node
// Contract check against the REAL API (skipped unless LIVE_API=1):
//   LIVE_API=1 VITE_API_BASE_URL=http://localhost:8000/api/v1 npx vitest run src/api/live.contract.test.js
// Signs in as the demo admin and calls every M1-M8 and chat function the pages use.
import { beforeAll, describe, expect, it } from 'vitest'

const live = process.env.LIVE_API === '1'
const store = new Map()
globalThis.localStorage = {
  getItem: (k) => store.get(k) ?? null,
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
}

describe.skipIf(!live)('live API contract (M1)', () => {
  let auth
  let api
  beforeAll(async () => {
    auth = await import('./auth.js')
    api = await import('./platform.js')
    await auth.login({ email: 'admin@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
  })

  const paged = (d) => {
    expect(d).toEqual(expect.objectContaining({ count: expect.any(Number), results: expect.any(Array) }))
    return d.results
  }

  it('me has user type, company, roles and a permission map', async () => {
    const me = await auth.getMe()
    expect(me.user_type).toBe('staff')
    expect(me.company.slug).toBe('acme-demo')
    expect(me.permissions['settings.read']).toEqual(['all'])
  })

  it('users, teams, roles, permissions, role matrix, user roles', async () => {
    const users = paged(await api.listUsers({ user_type: 'staff' }))
    expect(users[0]).toEqual(expect.objectContaining({ full_name: expect.any(String), roles: expect.any(Array), is_active: expect.any(Boolean) }))
    paged(await api.listTeams())
    const roles = paged(await api.listRoles())
    expect(roles[0]).toEqual(expect.objectContaining({ name: expect.any(String), user_type: expect.any(String) }))
    const perms = paged(await api.listPermissions())
    expect(perms.length).toBeGreaterThan(40)
    const matrix = await api.getRolePermissions(roles[0].id)
    expect(matrix.permissions[0]).toEqual(expect.objectContaining({ permission_id: expect.any(Number), scope: expect.any(String) }))
    const ur = await api.getUserRoles(users[0].id)
    expect(ur.role_ids).toEqual(expect.any(Array))
  })

  it('company, settings, subscription', async () => {
    expect((await api.getCompany()).slug).toBe('acme-demo')
    const settings = await api.getSettings()
    expect(settings['screening.weights']).toEqual(expect.any(Object))
    expect((await api.getSubscription()).seats).toEqual(expect.any(Number))
  })

  it('templates (with preview), message logs, integrations, audit, notifications', async () => {
    const templates = paged(await api.listTemplates())
    const preview = await api.previewTemplate(templates[0].id, { name: 'Test' })
    expect(preview.body).toEqual(expect.any(String))
    paged(await api.listMessageLogs())
    paged(await api.listIntegrations())
    const audit = paged(await api.listAuditLogs({ action: 'auth.login' }))
    expect(audit.length).toBeGreaterThan(0)
    paged(await api.listNotifications())
  })
})

// Minimal one-page PDF with text (fictional applicant) for apply / bulk upload.
const pdf = (name) =>
  new File(
    [`%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 60>>stream
BT /F1 12 Tf 20 250 Td (${name} - Python Django 3 years) Tj ET
endstream endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
trailer<</Root 1 0 R>>
%%EOF`],
    `${name.replace(/\W+/g, '-')}.pdf`,
    { type: 'application/pdf' },
  )

describe.skipIf(!live)('live API contract (M2 jobs + career page)', () => {
  let auth
  let jobs
  let job
  const run = Date.now()
  beforeAll(async () => {
    auth = await import('./auth.js')
    jobs = await import('./jobs.js')
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
  })

  it('creates, edits, submits and approves a job; holds and reopens it', async () => {
    job = await jobs.createJob({
      title: `Contract Test Engineer ${run}`, description: 'Fictional job for the frontend contract test.',
      skills: [{ name: 'Python', required: true }], min_exp_months: 12, max_exp_months: 48,
      salary_min: 500000, salary_max: 900000, location: 'Pune', work_mode: 'hybrid', openings: 1,
      rounds: [{ round_type: 'aptitude', order: 1, pass_mark: 50, config: {} }],
    })
    expect(job).toEqual(expect.objectContaining({ id: expect.any(Number), status: 'draft', owner_name: expect.any(String) }))
    job = await jobs.updateJob(job.id, {
      rounds: [
        { round_type: 'aptitude', order: 1, pass_mark: 55, config: {} },
        { round_type: 'hr_interview', order: 2, pass_mark: null, config: {} },
      ],
    })
    expect(job.rounds.map((r) => r.round_type)).toEqual(['aptitude', 'hr_interview'])
    expect((await jobs.submitJob(job.id)).status).toBe('pending_approval')
    const pending = await jobs.listJobs({ status: 'pending_approval' })
    expect(pending.results.some((j) => j.id === job.id)).toBe(true)
    job = await jobs.approveJob(job.id, 'Looks good')
    expect(job.status).toBe('open')
    expect(job.career_url).toContain(`/careers/acme-demo/jobs/${job.slug}`)
    expect((await jobs.holdJob(job.id, 'Pausing')).status).toBe('on_hold')
    expect((await jobs.reopenJob(job.id)).status).toBe('open')
  })

  it('reject needs a comment', async () => {
    const draft = await jobs.createJob({ title: `Reject Me ${run}`, description: 'x', skills: [{ name: 'Go', required: true }], openings: 1 })
    await jobs.submitJob(draft.id)
    await expect(jobs.rejectJob(draft.id, '')).rejects.toMatchObject({ status: 400 })
    expect((await jobs.rejectJob(draft.id, 'Budget')).status).toBe('draft')
    expect((await jobs.closeJob(draft.id, 'cancelled')).status).toBe('closed')
  })

  it('public career list, detail and apply (duplicate is 409)', async () => {
    const list = await jobs.listPublicJobs('acme-demo', { search: `${run}` })
    expect(list.results.map((j) => j.slug)).toContain(job.slug)
    const detail = await jobs.getPublicJob('acme-demo', job.slug)
    expect(detail).toEqual(expect.objectContaining({ title: job.title, skills: ['Python'], rounds: expect.any(Array) }))
    expect(detail.salary_min).toBeUndefined()
    const fields = {
      full_name: 'Contract Applicant (fictional)', email: `applicant-${run}@example.test`,
      phone: `9${String(run).slice(-9)}`, cv: pdf('Contract Applicant'), consent_data_use: 'true',
    }
    const res = await jobs.applyToJob('acme-demo', job.slug, fields)
    expect(res).toEqual(expect.objectContaining({ reference: expect.any(String), status: 'received' }))
    await expect(jobs.applyToJob('acme-demo', job.slug, { ...fields, cv: pdf('Contract Applicant') })).rejects.toMatchObject({ status: 409, code: 'already_applied' })
    const apps = await jobs.listApplications({ job: job.id })
    expect(apps.results[0]).toEqual(expect.objectContaining({ candidate_name: expect.any(String), status: expect.any(String) }))
  })

  it('bulk upload returns 202 and can be polled', async () => {
    const started = await jobs.bulkUpload(job.id, [pdf(`Bulk Person ${run}`)], false)
    expect(started).toEqual(expect.objectContaining({ id: expect.any(Number), total: 1, items: expect.any(Array) }))
    let upload = started
    for (let i = 0; i < 30 && upload.status !== 'done'; i += 1) {
      await new Promise((r) => setTimeout(r, 1000))
      upload = await jobs.getBulkUpload(started.id)
    }
    expect(upload.status).toBe('done')
    expect(upload.items[0].status).toEqual(expect.stringMatching(/created|linked|already_applied|failed/))
    expect((await jobs.closeJob(job.id, 'cancelled', 'contract test')).status).toBe('closed')
  }, 60000)
})

describe.skipIf(!live)('live API contract (M3 candidates + screening)', () => {
  let auth
  let api
  let cand
  beforeAll(async () => {
    auth = await import('./auth.js')
    api = await import('./candidates.js')
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
  })

  it('lists and filters candidates', async () => {
    const list = await api.listCandidates({ skill: 'python', min_exp_months: 12 })
    expect(list.results[0]).toEqual(expect.objectContaining({ id: expect.any(Number), full_name: expect.any(String), skills: expect.any(Array), blind: expect.any(Boolean) }))
    cand = list.results[0]
    expect((await api.listCandidates({ status: 'shortlisted' })).count).toEqual(expect.any(Number))
  })

  it('profile, timeline and AI screening with reason and evidence', async () => {
    const c = await api.getCandidate(cand.id)
    expect(c).toEqual(expect.objectContaining({ applications: expect.any(Array), skill_rows: expect.any(Array), files: expect.any(Array), in_talent_pool: expect.any(Boolean) }))
    const tl = await api.getTimeline(cand.id, { page_size: 5 })
    expect(tl.results[0]).toEqual(expect.objectContaining({ kind: expect.any(String), title: expect.any(String), created_at: expect.any(String) }))
    const sc = (await api.getScreening(cand.id)).results[0]
    expect(sc).toEqual(expect.objectContaining({ id: expect.any(Number), score: expect.any(Number), reason: expect.any(String), breakdown: expect.any(Object), weights: expect.any(Object) }))
    expect(sc.evidence.length).toBeGreaterThan(0)
  })

  it('override and status change refuse an empty reason', async () => {
    const sc = (await api.getScreening(cand.id)).results[0]
    await expect(api.overrideScreening(sc.id, 'not_qualified', '')).rejects.toMatchObject({ status: 400 })
    const app = (await api.getCandidate(cand.id)).applications[0]
    await expect(api.changeStatus(cand.id, app.id, 'on_hold', '')).rejects.toMatchObject({ status: 400 })
  })

  it('compare two candidates', async () => {
    const two = (await api.listCandidates({ page_size: 2 })).results.map((c) => c.id)
    const rows = await api.compareCandidates(two)
    expect(rows).toHaveLength(2)
    expect(rows[0]).toEqual(expect.objectContaining({ candidate: expect.objectContaining({ id: expect.any(Number) }) }))
  })

  it('talent pool add / list / remove and CV flags list', async () => {
    const list = await api.listCandidates({ page_size: 50 })
    let target = null
    for (const c of list.results) {
      if (!(await api.getCandidate(c.id)).in_talent_pool) { target = c; break }
    }
    const entry = await api.addToTalentPool(target.id, ['contract-test'], 'temporary')
    expect((await api.listTalentPool({ tag: 'contract-test' })).results.map((e) => e.id)).toContain(entry.id)
    await api.removeFromTalentPool(entry.id)
    expect((await api.listTalentPool({ tag: 'contract-test' })).count).toBe(0)
    const flags = await api.listCvFlags({ status: 'open' })
    expect(flags).toEqual(expect.objectContaining({ count: expect.any(Number), results: expect.any(Array) }))
  })
})

// M4. The candidate part needs a real test link: invite a shortlisted (fictional) candidate,
// take the token from the dev outbox, then run with LIVE_TEST_TOKEN=<token>.
describe.skipIf(!live)('live API contract (M4 aptitude + proctoring)', () => {
  let auth
  let apt
  const token = process.env.LIVE_TEST_TOKEN
  beforeAll(async () => {
    auth = await import('./auth.js')
    apt = await import('./aptitude.js')
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
  })

  it('question bank, tests, attempts, report and review queue', async () => {
    const qs = await apt.listQuestions({ difficulty: 'easy' })
    expect(qs.results[0]).toEqual(expect.objectContaining({ id: expect.any(Number), kind: expect.any(String), options: expect.any(Array) }))
    const q = await apt.createQuestion({ topic: 'contract-test', difficulty: 'easy', kind: 'numeric', text: 'Fictional: 6 x 7?', options: [], answer: { value: 42, tolerance: 0 }, marks: 1, explanation: '', is_active: false })
    await apt.deleteQuestion(q.id)
    const tests = await apt.listTests()
    expect(tests.results[0]).toEqual(expect.objectContaining({ counts_by_difficulty: expect.any(Object), pass_percent: expect.any(Number) }))
    const attempts = await apt.listAttempts({ page_size: 5 })
    const report = await apt.getAttemptReport(attempts.results[0].id)
    expect(report).toEqual(expect.objectContaining({ integrity_score: expect.any(Number), violations: expect.any(Array), questions: expect.any(Array), counts: expect.any(Object) }))
    expect((await apt.listReviewQueue()).results.every((a) => a.review_status === 'pending')).toBe(true)
    await expect(apt.reviewAttempt(attempts.results[0].id, 'valid', '')).rejects.toMatchObject({ status: 400 })
  })

  it('an invalid test link is refused', async () => {
    await expect(apt.openTest('not-a-real-token')).rejects.toMatchObject({ status: expect.any(Number) })
  })

  it.skipIf(!token)('candidate flow: precheck, consent, start, answer, violation, submit', async () => {
    let state = await apt.openTest(token)
    expect(state.status).toMatch(/not_started|precheck/)
    await expect(apt.startTest(token)).rejects.toMatchObject({ status: 409 })
    const target = await apt.getUploadUrl(state.attempt_id, token, 'id_photo', 'image/jpeg')
    const path = await apt.uploadBlob(target, new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xd9])], { type: 'image/jpeg' }))
    state = await apt.sendPrecheck(token, { camera: true, microphone: true, screen_share: true, fullscreen: true, id_photo_path: path, id_match_score: 0.9 })
    expect(state.precheck_passed).toBe(true)
    state = await apt.sendConsent(token, true, true)
    expect(state.consent_given).toBe(true)
    state = await apt.startTest(token)
    expect(state.status).toBe('in_progress')
    expect(state.seconds_left).toBeGreaterThan(0)
    expect(state.questions[0]).not.toHaveProperty('answer')
    const q = state.questions[0]
    expect(await apt.saveAnswer(state.attempt_id, token, q.id, q.kind === 'numeric' ? 1 : 0, 1500)).toEqual({ saved: true })
    const v = await apt.reportViolation(state.attempt_id, token, 'tab_switch', { via: 'contract-test' })
    expect(v).toEqual(expect.objectContaining({ action: 'warning', strikes: 1, status: 'in_progress' }))
    const done = await apt.submitTest(state.attempt_id, token)
    expect(done.status).toBe('submitted')
    const queue = await apt.listReviewQueue({ page_size: 100 })
    expect(queue.results.map((a) => a.id)).toContain(state.attempt_id)
  })
})

// M5. The candidate part signs in with an email OTP: request it, read the code from the dev
// outbox, then run with LIVE_CANDIDATE_EMAIL=<email> LIVE_CANDIDATE_OTP=<code>.
describe.skipIf(!live)('live API contract (M5 scheduling + AI interview)', () => {
  let auth
  let itv
  beforeAll(async () => {
    auth = await import('./auth.js')
    itv = await import('./interviews.js')
  })

  it('staff: calendar week, availability, slots, scorecard and an audited recording link', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const week = await itv.listInterviews({ date_from: '2026-11-23', date_to: '2026-11-29', page_size: 100 })
    expect(week.count).toBeGreaterThan(0)
    week.results.forEach((i) => {
      const d = new Date(i.scheduled_at).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
      expect(d >= '2026-11-23' && d <= '2026-11-29').toBe(true)
    })
    await expect(itv.listInterviews({ date_from: '23-11-2026' })).rejects.toMatchObject({ status: 400, code: 'invalid_date' })
    const a = await itv.addAvailability({ start_at: '2027-01-05T04:30:00Z', end_at: '2027-01-05T07:30:00Z' })
    expect((await itv.listAvailability({ page_size: 100 })).results.map((x) => x.id)).toContain(a.id)
    await itv.removeAvailability(a.id)
    expect((await itv.listSlots({ page_size: 5 })).results).toEqual(expect.any(Array))
    const done = week.results.find((i) => i.status === 'completed' && i.kind === 'ai')
    const card = await itv.getScorecard(done.id)
    expect(card.scorecard).toEqual(expect.objectContaining({ total: expect.stringMatching(/^\d+(\.\d+)?$/), result: expect.stringMatching(/pass|fail/), weights: expect.any(Object) }))
    expect(card.questions[0]).toEqual(expect.objectContaining({ text: expect.any(String), reason: expect.anything() }))
    const withRec = week.results.filter((i) => i.status === 'completed' && i.kind === 'ai')
    for (const i of withRec) {
      const c = await itv.getScorecard(i.id)
      if (c.recordings.length) {
        const r = await itv.getRecording(c.recordings[0].id)
        expect(r).toEqual(expect.objectContaining({ url: expect.any(String), expires_in: 300 }))
        break
      }
    }
  })

  const email = process.env.LIVE_CANDIDATE_EMAIL
  const otp = process.env.LIVE_CANDIDATE_OTP
  it.skipIf(!email || !otp)('candidate: my interviews, free slots, and booking refused when not waiting', async () => {
    await auth.verifyOtp({ company: 'acme-demo', email, code: otp, userType: 'candidate' })
    const mine = await itv.listMyInterviews()
    expect(mine.results.length).toBeGreaterThan(0)
    const booked = mine.results.find((i) => ['scheduled', 'rescheduled'].includes(i.status))
    const slots = await itv.listFreeSlots(booked.id)
    expect(slots).toEqual(expect.any(Array))
    await expect(itv.bookSlot(booked.id, slots[0]?.id || 1)).rejects.toMatchObject({ status: 409, code: 'not_waiting' })
    await expect(itv.listFreeSlots(999999)).rejects.toMatchObject({ status: 404 })
  })
})

// M6. The candidate part needs Judge0 running, a not-started Round 2 attempt and an email OTP:
// LIVE_CANDIDATE_EMAIL, LIVE_CANDIDATE_OTP, LIVE_R2_ATTEMPT.
describe.skipIf(!live)('live API contract (M6 Round 2)', () => {
  let auth
  let r2
  beforeAll(async () => {
    auth = await import('./auth.js')
    r2 = await import('./round2.js')
  })

  it('staff: library, tasks with hidden cases, languages, attempts, report and plagiarism', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const lib = await r2.listAssessments({ page_size: 100 })
    let code = null
    for (const a of lib.results.filter((x) => x.task_count > 0)) {
      code = (await r2.listTasks(a.id)).results.find((t) => t.kind === 'coding')
      if (code) break
    }
    expect(code.test_cases.some((c) => c.is_hidden)).toBe(true)
    expect(typeof code.starter_code).toBe('object') // per language: { "71": "..." }
    const langs = await r2.listLanguages()
    expect(langs.map((l) => l.id)).toContain(71)
    const attempts = await r2.listRound2({ page_size: 100 })
    const done = attempts.results.find((a) => a.status === 'submitted')
    const rep = await r2.getRound2Report(done.id)
    expect(rep).toEqual(expect.objectContaining({ attempt: expect.any(Object), submissions: expect.any(Array), events: expect.any(Array) }))
    if (rep.report) expect(rep.report.details).toEqual(expect.objectContaining({ tasks: expect.any(Array), evaluation: expect.any(Object) }))
    const sub = rep.submissions.find((s) => s.language_id)
    if (sub) expect(await r2.getPlagiarism(sub.id)).toEqual(expect.objectContaining({ results: expect.any(Array) }))
    // a decision is refused when the attempt is not waiting for review (never try it on a pending one)
    const settled = attempts.results.find((a) => a.status === 'submitted' && a.review_status !== 'pending')
    await expect(r2.reviewRound2(settled.id, 'pass', 'contract check: must be refused')).rejects.toMatchObject({ status: 409, code: 'not_pending' })
  }, 60000)

  const email = process.env.LIVE_CANDIDATE_EMAIL
  const otp = process.env.LIVE_CANDIDATE_OTP
  const attemptId = Number(process.env.LIVE_R2_ATTEMPT)
  it.skipIf(!email || !otp || !attemptId)('candidate: start, run on examples, submit with hidden cases, finish', async () => {
    await auth.verifyOtp({ company: 'acme-demo', email, code: otp, userType: 'candidate' })
    const step = async (name, fn) => {
      try {
        return await fn()
      } catch (err) {
        throw new Error(`${name}: ${err.status} ${err.code} ${err.message} ${JSON.stringify(err.fields)}`)
      }
    }
    expect((await step('list', () => r2.listMyRound2())).results.map((a) => a.id)).toContain(attemptId)
    let state = await r2.getMyRound2(attemptId)
    if (state.status === 'not_started') state = await r2.startRound2(attemptId)
    expect(state.status).toBe('in_progress')
    const task = state.tasks.find((t) => t.kind === 'coding')
    expect(task.examples.length).toBeGreaterThan(0)
    expect(JSON.stringify(state.tasks)).not.toContain('is_hidden')
    await step('event', () => r2.logEvent(attemptId, 'paste', { chars: 12, problem: task.id }))
    const solution = task.languages.some((l) => l.id === 71) ? 71 : task.languages[0].id
    const starter = (task.starter_code && task.starter_code[String(solution)]) || 'print(1)'
    const run = await step('run', () => r2.runCode({ attempt: attemptId, problem: task.id, language_id: solution, code: starter }))
    expect(run).toEqual(expect.objectContaining({ final: false, status: expect.stringMatching(/done|error/) }))
    const submit = await step('submit', () => r2.submitTask({ attempt: attemptId, problem: task.id, language_id: solution, code: starter }))
    expect(submit).toEqual(expect.objectContaining({ final: true, total: expect.any(Number) }))
    expect(submit.results.filter((r) => r.hidden).every((r) => !('expected' in r) && !('input' in r))).toBe(true)
    const done = await r2.finishRound2(attemptId)
    expect(done.status).toBe('submitted')
  }, 120000)
})

// M7. Read-only except refusals. Client and candidate parts sign in with email OTPs:
// LIVE_CLIENT_OTP (client@initech.example.test), LIVE_CANDIDATE_EMAIL + LIVE_CANDIDATE_OTP.
describe.skipIf(!live)('live API contract (M7 client, HR, offers, onboarding)', () => {
  let auth
  let h
  beforeAll(async () => {
    auth = await import('./auth.js')
    h = await import('./hiring.js')
  })
  const step = async (name, fn) => {
    try {
      return await fn()
    } catch (err) {
      throw new Error(`${name}: ${err.status} ${err.code} ${err.message} ${JSON.stringify(err.fields)}`)
    }
  }

  it('staff: HR stage, Hire Confidence, offers, next-best, onboarding, joinings, and refusals', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const offers = await step('offers', () => h.listOffers({ page_size: 100 }))
    const accepted = offers.results.find((o) => o.status === 'accepted' && o.candidate_name)
    const app = await step('application', () => h.getApplication(accepted.application))
    expect(app).toEqual(expect.objectContaining({ candidate: expect.any(Number), job_title: expect.any(String) }))
    const hc = await step('hire-confidence', () => h.getHireConfidence(app.candidate, app.id))
    expect(hc).toEqual(expect.objectContaining({ score: expect.any(Number), recommendation: expect.stringMatching(/strong_hire|hire|borderline|no_hire/), evidence: expect.any(Array), rounds: expect.any(Object) }))
    expect(hc.evidence.length).toBeGreaterThan(0)
    expect((await step('hr-feedback', () => h.listHRFeedback(app.id))).results).toEqual(expect.any(Array))
    await expect(h.saveHRFeedback({ application: app.id, decision: 'selected', reason: 'short' })).rejects.toMatchObject({ status: 400 })
    await expect(h.createOffer({ application: app.id, designation: 'X', ctc: 100, joining_date: '2027-01-04', location: 'Pune' })).rejects.toMatchObject({ status: 409, code: 'not_selected' })
    expect((await step('templates', () => h.listOfferTemplates())).results).toEqual(expect.any(Array))
    const offer = await step('offer', () => h.getOffer(accepted.id))
    expect(typeof offer.ctc).toBe('number')
    const declined = offers.results.find((o) => o.status === 'declined')
    if (declined) expect(await step('next-best', () => h.nextBest(declined.id))).toEqual(expect.any(Array))
    const docs = await step('documents', () => h.listDocuments(app.id))
    expect(docs[0]).toEqual(expect.objectContaining({ kind: expect.any(String), label: expect.any(String), status: expect.any(String) }))
    const uploaded = docs.find((d) => d.original_name)
    if (uploaded) expect(await step('document file', () => h.documentFile(uploaded.id))).toEqual(expect.objectContaining({ url: expect.any(String), expires_in: 300 }))
    expect((await step('joinings', () => h.listJoinings())).results[0]).toEqual(expect.objectContaining({ application: expect.any(Number), status: expect.any(String) }))
  }, 60000)

  it.skipIf(!process.env.LIVE_CLIENT_OTP)('client: jobs, shared candidates without contacts, offers without salary, requests, refusal', async () => {
    await auth.verifyOtp({ company: 'acme-demo', email: 'client@initech.example.test', code: process.env.LIVE_CLIENT_OTP, userType: 'client' })
    const jobs = (await step('client jobs', () => h.clientJobs())).results
    expect(jobs.some((j) => j.application_count > 0)).toBe(true)
    const shared = await step('client candidates', () => h.clientCandidates())
    expect(shared.results.length).toBeGreaterThan(0)
    const c = shared.results[0]
    expect(c.candidate).not.toHaveProperty('email')
    expect(c.candidate).not.toHaveProperty('phone')
    const offers = await step('client offers', () => h.clientOffers())
    offers.results.forEach((o) => expect(o).not.toHaveProperty('ctc'))
    expect((await step('client requests', () => h.clientJobRequests())).results).toEqual(expect.any(Array))
    await expect(h.clientDecideCandidate(c.share_id, 'rejected', '')).rejects.toMatchObject({ status: 400 })
  }, 60000)

  it.skipIf(!process.env.LIVE_CANDIDATE_OTP)('candidate: my offers with salary and my onboarding documents', async () => {
    await auth.verifyOtp({ company: 'acme-demo', email: process.env.LIVE_CANDIDATE_EMAIL, code: process.env.LIVE_CANDIDATE_OTP, userType: 'candidate' })
    const mine = await step('my offers', () => h.myOffers())
    expect(mine.results.length).toBeGreaterThan(0)
    const one = await step('my offer', () => h.myOffer(mine.results[0].id))
    expect(one).toEqual(expect.objectContaining({ ctc: expect.any(Number), company: expect.any(String), status: expect.any(String) }))
    expect(one.breakup === null || (typeof one.breakup === 'object' && !Array.isArray(one.breakup))).toBe(true)
    expect(await step('my documents', () => h.myDocuments())).toEqual(expect.any(Array))
  }, 60000)
})

// M8. Reports read the crm_report views; exports are audit logged.
describe.skipIf(!live)('live API contract (M8 dashboard + reports)', () => {
  let auth
  let r
  beforeAll(async () => {
    auth = await import('./auth.js')
    r = await import('./reports.js')
  })

  it('manager: every report, filters, and Excel / PDF export', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const o = await r.getOverview()
    expect(o).toEqual(expect.objectContaining({ open_jobs: expect.any(Number), funnel: expect.any(Array), offers: expect.any(Object), as_of: expect.any(String) }))
    expect(o.funnel[0]).toEqual(expect.objectContaining({ stage: 'applied', applications: expect.any(Number) }))
    const f = await r.getFunnel({ job: o.funnel.length ? undefined : 0 })
    expect(f[0].applications).toBe(o.funnel[0].applications)
    const week = await r.getOverview({ date_from: '2026-11-24', date_to: '2026-11-30' })
    expect(week.applications).toBeLessThanOrEqual(o.applications)
    await expect(r.getOverview({ date_from: '2026-12-31', date_to: '2026-01-01' })).rejects.toMatchObject({ status: 400 })
    expect(await r.getSources()).toEqual(expect.any(Array))
    expect(await r.getRecruiters()).toEqual(expect.any(Array))
    expect(await r.getTimeToHire()).toEqual(expect.objectContaining({ hires: expect.any(Number) }))
    expect(await r.getCostPerHire()).toEqual(expect.objectContaining({ jobs: expect.any(Array) }))
    expect(await r.getIntegrity()).toEqual(expect.objectContaining({ pending: expect.any(Number) }))
    expect(await r.getForecast()).toEqual(expect.objectContaining({ basis: expect.any(String), jobs: expect.any(Array) }))
    expect(await r.getDropOffRisk()).toEqual(expect.objectContaining({ rule: expect.any(String), applications: expect.any(Array) }))
    for (const file of ['xlsx', 'pdf']) {
      const { blob, filename } = await r.exportReport('overview', {}, file)
      const size = blob?.size ?? blob?.byteLength ?? blob?.length
      expect(size).toBeGreaterThan(500)
      expect(filename).toMatch(new RegExp(`^overview-.*\.${file}$`))
    }
  }, 60000)

  it('recruiter: own numbers only, never more than the whole company', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const company = await r.getOverview()
    await auth.login({ email: 'recruiter2@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    const mine = await r.getOverview()
    expect(mine.applications).toBeLessThan(company.applications)
    const asSomeoneElse = await r.getOverview({ recruiter: 110 })
    expect(asSomeoneElse.applications).toBe(mine.applications) // the server ignores another recruiter id
  }, 60000)
})

// Chatbot. Stops before contact details, so no candidate or application is created.
describe.skipIf(!live)('live API contract (Chatbot)', () => {
  let auth
  let chat
  beforeAll(async () => {
    auth = await import('./auth.js')
    chat = await import('./chat.js')
  })

  it('web chat: start with consent, answer, switch language, read messages, wrong token refused', async () => {
    await auth.logout().catch(() => {})
    const s = await chat.startChat({ company: 'acme-demo', language: 'en', consent: true })
    expect(s).toEqual(expect.objectContaining({ id: expect.any(Number), token: expect.any(String), state: 'active', replies: expect.any(Array) }))
    expect(s.replies.length).toBeGreaterThan(0)
    const next = await chat.sendChat(s.id, s.token, 'Chat Contract Tester (fictional)')
    expect(next.replies.length).toBeGreaterThan(0)
    const ta = await chat.setChatLanguage(s.id, s.token, 'ta')
    expect(ta.language).toBe('ta')
    const msgs = await chat.chatMessages(s.id, s.token)
    expect(msgs.map((m) => m.direction)).toEqual(expect.arrayContaining(['in', 'out']))
    expect(msgs.find((m) => m.direction === 'in').text).toBe('Chat Contract Tester (fictional)')
    const after = await chat.chatMessages(s.id, s.token, msgs[msgs.length - 1].id)
    expect(after).toEqual([])
    await expect(chat.chatMessages(s.id, 'not-the-token')).rejects.toMatchObject({ status: 404 })
    await expect(chat.startChat({ company: 'no-such-company' })).rejects.toMatchObject({ status: 404 })
  }, 60000)

  it('staff: handover queue lists sessions by state', async () => {
    await auth.login({ email: 'hr@acme-demo.example.test', password: 'Demo-Fict!onal-2026', company: 'acme-demo' })
    for (const state of ['handed_over', 'active']) {
      const list = await chat.listHandovers({ state })
      expect(list).toEqual(expect.objectContaining({ count: expect.any(Number), results: expect.any(Array) }))
      list.results.forEach((h) => expect(h.state).toBe(state))
      if (list.results[0]) expect(await chat.getHandover(list.results[0].id)).toEqual(expect.objectContaining({ messages: expect.any(Array), answers: expect.any(Object) }))
    }
  }, 60000)
})

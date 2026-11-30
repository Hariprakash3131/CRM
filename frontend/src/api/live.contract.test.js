// @vitest-environment node
// Contract check against the REAL API (skipped unless LIVE_API=1):
//   LIVE_API=1 VITE_API_BASE_URL=http://localhost:8000/api/v1 npx vitest run src/api/live.contract.test.js
// Signs in as the demo admin and calls every M1 and M2 function the pages use.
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

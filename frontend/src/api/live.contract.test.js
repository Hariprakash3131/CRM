// @vitest-environment node
// Contract check against the REAL API (skipped unless LIVE_API=1):
//   LIVE_API=1 VITE_API_BASE_URL=http://localhost:8000/api/v1 npx vitest run src/api/live.contract.test.js
// Signs in as the demo admin and calls every M1 function the pages use.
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

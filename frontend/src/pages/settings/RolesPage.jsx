import { useEffect, useMemo, useState } from 'react'
import { getRolePermissions, listPermissions, listRoles, setRolePermissions } from '../../api/platform.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import NewRoleDialog from '../../components/settings/NewRoleDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

const SCOPES = [
  { value: '', label: '—' },
  { value: 'all', label: 'All' },
  { value: 'team', label: 'Team' },
  { value: 'own', label: 'Own' },
  { value: 'assigned', label: 'Assigned' },
]

// Permission matrix from the database (rule 2): module × action, scope all/team/own/assigned.
export default function RolesPage() {
  const { notify } = useToast()
  const roles = useAsync(() => listRoles(), [])
  const catalogue = useAsync(() => listPermissions(), [])
  const [roleId, setRoleId] = useState(null)
  const [matrix, setMatrix] = useState({})
  const [loadingMatrix, setLoadingMatrix] = useState(false)
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState(false)

  const modules = useMemo(() => {
    const out = {}
    for (const p of catalogue.data?.results || []) (out[p.module] ||= []).push(p)
    return out
  }, [catalogue.data])

  useEffect(() => {
    if (!roleId && roles.data?.results?.length) setRoleId(roles.data.results[0].id)
  }, [roles.data, roleId])

  useEffect(() => {
    if (!roleId) return
    setLoadingMatrix(true)
    getRolePermissions(roleId)
      .then((d) => setMatrix(Object.fromEntries(d.permissions.map((p) => [p.permission_id, p.scope]))))
      .catch((err) => notify(err.message, 'error'))
      .finally(() => setLoadingMatrix(false))
  }, [roleId, notify])

  const save = async () => {
    setBusy(true)
    try {
      const permissions = Object.entries(matrix)
        .filter(([, scope]) => scope)
        .map(([id, scope]) => ({ permission_id: Number(id), scope }))
      await setRolePermissions(roleId, permissions)
      notify('Permissions saved. Users with this role see the change at once.')
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const role = roles.data?.results?.find((r) => r.id === roleId)
  return (
    <>
      <PageHeader
        title="Roles & permissions"
        subtitle="What each role may see and do. The API enforces every rule."
        actions={<Button variant="secondary" icon="bi-plus" onClick={() => setAdding(true)}>New role</Button>}
      />
      {(roles.loading || catalogue.loading) && <Spinner label="Loading roles" />}
      {roles.error && <ErrorState error={roles.error} onRetry={roles.reload} />}
      {catalogue.error && <ErrorState error={catalogue.error} onRetry={catalogue.reload} />}
      {roles.data && catalogue.data && (
        <div className="flex flex-col gap-4 lg:flex-row">
          <div className="lg:w-56">
            <Select
              label="Role"
              className="lg:hidden"
              value={roleId || ''}
              onChange={(e) => setRoleId(Number(e.target.value))}
              options={roles.data.results.map((r) => ({ value: r.id, label: r.name }))}
            />
            <ul className="hidden flex-col gap-1 lg:flex">
              {roles.data.results.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => setRoleId(r.id)}
                    className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm ${r.id === roleId ? 'bg-indigo-50 font-medium text-indigo-700' : 'hover:bg-slate-100'}`}
                  >
                    {r.name}
                    {r.is_system && <Badge>system</Badge>}
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex-1">
            {role && <p className="mb-3 text-sm text-slate-600">{role.description || role.name} · {role.user_type} accounts</p>}
            {loadingMatrix ? (
              <Spinner label="Loading permissions" />
            ) : (
              <div className="flex flex-col gap-3">
                {Object.entries(modules).map(([module, perms]) => (
                  <section key={module} className="rounded-lg border border-slate-200 bg-white p-3">
                    <h2 className="mb-2 font-medium text-slate-800 capitalize">{module}</h2>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                      {perms.map((p) => (
                        <Select
                          key={p.id}
                          label={p.action}
                          value={matrix[p.id] || ''}
                          onChange={(e) => setMatrix((m) => ({ ...m, [p.id]: e.target.value }))}
                          options={SCOPES}
                        />
                      ))}
                    </div>
                  </section>
                ))}
                <div className="sticky bottom-0 flex justify-end bg-slate-50 py-3">
                  <Button busy={busy} icon="bi-save" onClick={save}>Save permissions</Button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {adding && (
        <NewRoleDialog
          onClose={() => setAdding(false)}
          onSaved={(r) => {
            setAdding(false)
            notify('Role created')
            roles.reload()
            setRoleId(r.id)
          }}
        />
      )}
    </>
  )
}

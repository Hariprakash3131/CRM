import { useState } from 'react'
import {
  activateUser,
  deactivateUser,
  listRoles,
  listUsers,
} from '../../api/platform.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import RolesDialog from '../../components/settings/RolesDialog.jsx'
import AddUserDialog from '../../components/settings/AddUserDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

const TYPES = [
  { value: '', label: 'All accounts' },
  { value: 'staff', label: 'Staff' },
  { value: 'client', label: 'Client' },
  { value: 'candidate', label: 'Candidate' },
]

export default function UsersPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const editable = can('settings.update')
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', user_type: 'staff' })
  const { data, loading, error, reload } = useAsync(
    () => listUsers({ page, search: filters.search || undefined, user_type: filters.user_type || undefined }),
    [page, filters],
  )
  const roles = useAsync(() => (editable ? listRoles() : Promise.resolve({ results: [] })), [editable])
  const [rolesFor, setRolesFor] = useState(null)
  const [toggle, setToggle] = useState(null)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)

  const doToggle = async () => {
    setBusy(true)
    try {
      await (toggle.is_active ? deactivateUser(toggle.id) : activateUser(toggle.id))
      notify(toggle.is_active ? 'User deactivated' : 'User activated')
      setToggle(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const columns = [
    { key: 'full_name', label: 'Name', primary: true },
    { key: 'email', label: 'Email' },
    { key: 'user_type', label: 'Type', render: (u) => <Badge>{u.user_type}</Badge> },
    { key: 'roles', label: 'Roles', render: (u) => (u.roles || []).join(', ') || '–' },
    {
      key: 'is_active',
      label: 'Status',
      render: (u) => <Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'Active' : 'Inactive'}</Badge>,
    },
  ]

  return (
    <>
      <PageHeader
        title="Users"
        subtitle="Staff, client and candidate accounts of your company"
        actions={editable && <Button icon="bi-person-plus" onClick={() => setAdding(true)}>Add staff user</Button>}
      />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <FormInput
          aria-label="Search users"
          placeholder="Search by name"
          value={filters.search}
          onChange={(e) => {
            setPage(1)
            setFilters((f) => ({ ...f, search: e.target.value }))
          }}
          className="sm:col-span-2"
        />
        <Select
          aria-label="Account type"
          options={TYPES}
          value={filters.user_type}
          onChange={(e) => {
            setPage(1)
            setFilters((f) => ({ ...f, user_type: e.target.value }))
          }}
        />
      </div>
      {loading && <Spinner label="Loading users" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-people" title="No users match" />}
      {data && data.results.length > 0 && (
        <DataTable
          columns={columns}
          rows={data.results}
          actions={
            editable
              ? (u) => (
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button variant="secondary" onClick={() => setRolesFor(u)}>Roles</Button>
                    <Button variant={u.is_active ? 'danger' : 'secondary'} onClick={() => setToggle(u)}>
                      {u.is_active ? 'Deactivate' : 'Activate'}
                    </Button>
                  </div>
                )
              : undefined
          }
        />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}

      <ConfirmDialog
        open={Boolean(toggle)}
        title={toggle?.is_active ? 'Deactivate user?' : 'Activate user?'}
        text={toggle?.is_active ? `${toggle?.full_name} will not be able to sign in.` : `${toggle?.full_name} can sign in again.`}
        confirmLabel={toggle?.is_active ? 'Deactivate' : 'Activate'}
        danger={toggle?.is_active}
        busy={busy}
        onConfirm={doToggle}
        onClose={() => setToggle(null)}
      />
      {rolesFor && (
        <RolesDialog
          user={rolesFor}
          roles={(roles.data?.results || []).filter((r) => r.user_type === rolesFor.user_type)}
          onClose={() => setRolesFor(null)}
          onSaved={() => {
            setRolesFor(null)
            notify('Roles updated')
            reload()
          }}
        />
      )}
      {adding && (
        <AddUserDialog
          roles={(roles.data?.results || []).filter((r) => r.user_type === 'staff')}
          onClose={() => setAdding(false)}
          onSaved={() => {
            setAdding(false)
            notify('User created')
            reload()
          }}
        />
      )}
    </>
  )
}

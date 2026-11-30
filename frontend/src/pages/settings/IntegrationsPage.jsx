import { useState } from 'react'
import { listIntegrations, testIntegration, updateIntegration } from '../../api/platform.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import IntegrationDialog from '../../components/settings/IntegrationDialog.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { KINDS } from '../../config/integrations.js'


// Secrets are write-only: the API returns only which keys are set, never their values.
export default function IntegrationsPage() {
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => listIntegrations(), [])
  const [editing, setEditing] = useState(null)
  const byKind = Object.fromEntries((data?.results || []).map((i) => [i.kind, i]))

  const toggle = async (integ) => {
    try {
      await updateIntegration(integ.id, { is_enabled: !integ.is_enabled })
      reload()
    } catch (err) {
      notify(err.message, 'error')
    }
  }
  const test = async (integ) => {
    try {
      const res = await testIntegration(integ.id)
      notify(`Test: ${res.status || 'done'}`)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    }
  }

  return (
    <>
      <PageHeader title="Integrations" subtitle="Connect email, SMS, WhatsApp, calendars and AI" />
      {loading && <Spinner />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && (
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {KINDS.map(({ kind, label, icon }) => {
            const integ = byKind[kind]
            return (
              <li key={kind} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
                <div className="flex items-start justify-between gap-2">
                  <span className="flex items-center gap-2 font-medium text-slate-800">
                    <i className={`bi ${icon} text-indigo-600`} aria-hidden="true" /> {label}
                  </span>
                  {integ ? (
                    <Badge tone={integ.is_enabled ? 'green' : 'gray'}>{integ.is_enabled ? 'On' : 'Off'}</Badge>
                  ) : (
                    <Badge>Not set up</Badge>
                  )}
                </div>
                {integ && (
                  <p className="text-xs text-slate-500">
                    Keys set: {(integ.configured_keys || []).join(', ') || 'none'} · status {integ.status}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" onClick={() => setEditing({ kind, label, integ })}>
                    {integ ? 'Change settings' : 'Set up'}
                  </Button>
                  {integ && (
                    <>
                      <Button variant="secondary" onClick={() => toggle(integ)}>{integ.is_enabled ? 'Turn off' : 'Turn on'}</Button>
                      <Button variant="ghost" onClick={() => test(integ)}>Test</Button>
                    </>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
      {editing && (
        <IntegrationDialog
          {...editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            notify('Saved. Secret values are stored encrypted and never shown again.')
            reload()
          }}
        />
      )}
    </>
  )
}

import { useEffect, useState } from 'react'
import { getCompany, getSettings, saveSettings, updateCompany } from '../../api/platform.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import SettingField from '../../components/settings/SettingField.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

// Rules from brief §6 (cutoffs, weights, strikes, validity, retention…) are company settings;
// this page only edits them — the API validates every value.
export default function CompanySettingsPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const editable = can('settings.update')
  const company = useAsync(() => getCompany(), [])
  const settings = useAsync(() => getSettings(), [])
  const [profile, setProfile] = useState(null)
  const [values, setValues] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (company.data) setProfile(company.data)
  }, [company.data])
  useEffect(() => {
    if (settings.data) setValues(settings.data)
  }, [settings.data])

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const changed = Object.fromEntries(
        Object.entries(values).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(settings.data[k])),
      )
      await updateCompany({ name: profile.name, legal_name: profile.legal_name, timezone: profile.timezone })
      if (Object.keys(changed).length) await saveSettings(changed)
      notify('Settings saved')
      settings.reload()
      company.reload()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const loading = company.loading || settings.loading
  const failed = company.error || settings.error
  return (
    <>
      <PageHeader title="Company settings" subtitle="Defaults from the brief; change them for your company" />
      {loading && <Spinner label="Loading settings" />}
      {failed && <ErrorState error={failed} onRetry={() => { company.reload(); settings.reload() }} />}
      {profile && values && (
        <div className="flex flex-col gap-5">
          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="mb-3 font-medium text-slate-800">Company</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <FormInput label="Name" disabled={!editable} value={profile.name || ''} onChange={(e) => setProfile({ ...profile, name: e.target.value })} />
              <FormInput label="Legal name" disabled={!editable} value={profile.legal_name || ''} onChange={(e) => setProfile({ ...profile, legal_name: e.target.value })} />
              <FormInput label="Time zone" disabled={!editable} value={profile.timezone || ''} onChange={(e) => setProfile({ ...profile, timezone: e.target.value })} />
            </div>
          </section>
          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="mb-3 font-medium text-slate-800">Hiring rules</h2>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {Object.keys(values).sort().map((key) => (
                <SettingField
                  key={key}
                  name={key}
                  value={values[key]}
                  disabled={!editable}
                  onChange={(v) => setValues((s) => ({ ...s, [key]: v }))}
                />
              ))}
            </div>
          </section>
          {error && <ErrorState error={error} />}
          {editable && (
            <div className="sticky bottom-0 flex justify-end bg-slate-50 py-3">
              <Button busy={busy} icon="bi-save" onClick={save}>Save settings</Button>
            </div>
          )}
        </div>
      )}
    </>
  )
}

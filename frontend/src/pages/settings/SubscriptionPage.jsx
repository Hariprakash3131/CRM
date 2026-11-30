import { useEffect, useState } from 'react'
import { getSubscription, updateSubscription } from '../../api/platform.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

export default function SubscriptionPage() {
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => getSubscription(), [])
  const [form, setForm] = useState(null)
  const [saveError, setSaveError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (data) setForm({ plan: data.plan, seats: data.seats })
  }, [data])

  const save = async () => {
    setBusy(true)
    setSaveError(null)
    try {
      await updateSubscription({ plan: form.plan, seats: Number(form.seats) })
      notify('Subscription updated')
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }
  const date = (d) => (d ? new Date(d).toLocaleDateString() : '–')
  return (
    <>
      <PageHeader title="Subscription" subtitle="Plan and seats (Azure Marketplace)" />
      {loading && <Spinner />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && form && (
        <div className="max-w-lg rounded-lg border border-slate-200 bg-white p-4">
          <dl className="mb-4 grid grid-cols-2 gap-2 text-sm">
            <dt className="text-slate-500">Status</dt>
            <dd><Badge tone={data.status === 'active' ? 'green' : 'amber'}>{data.status}</Badge></dd>
            <dt className="text-slate-500">Started</dt>
            <dd>{date(data.starts_at)}</dd>
            <dt className="text-slate-500">Ends</dt>
            <dd>{date(data.ends_at)}</dd>
          </dl>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FormInput label="Plan" value={form.plan} onChange={(e) => setForm({ ...form, plan: e.target.value })} error={saveError?.fields?.plan} />
            <FormInput label="Seats" type="number" min="1" value={form.seats} onChange={(e) => setForm({ ...form, seats: e.target.value })} error={saveError?.fields?.seats} />
          </div>
          {saveError && !saveError.fields?.plan && !saveError.fields?.seats && (
            <p role="alert" className="mt-3 text-sm text-red-600">{saveError.message}</p>
          )}
          <div className="mt-4 flex justify-end">
            <Button busy={busy} onClick={save}>Save</Button>
          </div>
        </div>
      )}
    </>
  )
}

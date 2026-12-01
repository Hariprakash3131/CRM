import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { absoluteUrl } from '../../api/client.js'
import { acceptOffer, declineOffer, myOffer, requestAcceptCode } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { date, inr } from '../../config/hiring.js'

// /portal/offers/:id — read the offer, accept with the 6-digit code from the email (time and
// IP are saved), or decline with a reason.
export default function OfferAcceptPage() {
  const { id } = useParams()
  const { data, loading, error, reload } = useAsync(() => myOffer(id), [id])
  const [codeSent, setCodeSent] = useState(false)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [declining, setDeclining] = useState(false)

  const run = async (name, fn, after) => {
    setBusy(name)
    setMessage('')
    try {
      await fn()
      after?.()
    } catch (err) {
      setMessage(err.message)
    } finally {
      setBusy('')
    }
  }

  if (loading) return <Spinner label="Loading your offer" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const o = data
  const breakup = Object.entries(o.breakup || {})
  const open = o.status === 'sent'

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{o.designation}</h1>
          <p className="text-sm text-slate-600">{o.company} · {o.job_title}</p>
        </div>
        <StatusBadge status={o.status} />
      </header>
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div><dt className="text-xs text-slate-500">Annual CTC</dt><dd className="text-lg font-semibold">{inr(o.ctc)}</dd></div>
          <div><dt className="text-xs text-slate-500">Joining date</dt><dd>{date(o.joining_date)}</dd></div>
          <div><dt className="text-xs text-slate-500">Location</dt><dd>{o.location || '–'}</dd></div>
          <div><dt className="text-xs text-slate-500">Probation</dt><dd>{o.probation_months} months</dd></div>
        </dl>
        {breakup.length > 0 && (
          <table className="mt-4 w-full text-sm">
            <tbody>{breakup.map(([k, v]) => <tr key={k} className="border-t border-slate-100"><td className="py-1.5">{k}</td><td className="py-1.5 text-right">{inr(v)}</td></tr>)}</tbody>
          </table>
        )}
        {o.terms && <p className="mt-3 text-sm text-slate-700">{o.terms}</p>}
        {o.pdf_url && <a href={absoluteUrl(o.pdf_url)} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-2 text-sm text-indigo-700 underline"><i className="bi bi-filetype-pdf" aria-hidden="true" />Offer letter (PDF)</a>}
      </section>

      {open && (
        <section className="flex flex-col gap-3 rounded-lg border border-indigo-200 bg-white p-4">
          <p className="text-sm text-slate-700">Please reply by <b>{date(o.valid_until)}</b>. To accept, we email you a 6-digit code.</p>
          {!codeSent ? (
            <Button className="self-start" icon="bi-envelope" busy={busy === 'code'} onClick={() => run('code', () => requestAcceptCode(id), () => setCodeSent(true))}>Email me the code</Button>
          ) : (
            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <FormInput label="6-digit code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
              <Button icon="bi-check2-circle" busy={busy === 'accept'} disabled={code.length !== 6} onClick={() => run('accept', () => acceptOffer(id, code), reload)}>Accept offer</Button>
              <button type="button" className="text-sm text-indigo-700 underline" onClick={() => run('code', () => requestAcceptCode(id))}>Send a new code</button>
            </div>
          )}
          <button type="button" className="self-start text-sm text-red-700 underline" onClick={() => setDeclining(true)}>Decline this offer</button>
        </section>
      )}
      {o.status === 'accepted' && (
        <section role="status" className="flex flex-col gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <p>You accepted this offer on {new Date(o.accepted_at).toLocaleString('en-IN')}. Welcome aboard!</p>
          <Link to="/portal/onboarding" className="font-medium underline">Upload your joining documents</Link>
        </section>
      )}
      {o.status === 'declined' && <p role="status" className="rounded-md bg-slate-100 p-3 text-sm">You declined this offer on {date(o.declined_at)}.</p>}
      {o.status === 'expired' && <p role="status" className="rounded-md bg-slate-100 p-3 text-sm">This offer expired on {date(o.valid_until)}.</p>}
      {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
      {declining && (
        <ReasonDialog open title="Decline the offer?" text="Your reason helps the team. You cannot accept after declining." confirmLabel="Decline"
          busy={busy === 'decline'} onConfirm={(reason) => run('decline', () => declineOffer(id, reason), () => { setDeclining(false); reload() })}
          onClose={() => setDeclining(false)} />
      )}
    </div>
  )
}

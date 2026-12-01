import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  approveOffer, createOffer, getApplication, getOffer, listOfferTemplates, nextBest, offerPdf, sendOffer, submitOffer, updateOffer, withdrawOffer,
} from '../../api/hiring.js'
import { absoluteUrl } from '../../api/client.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import BreakupEditor from '../../components/hiring/BreakupEditor.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { DEFAULT_LETTER, OFFER_ACTIONS, date, inr, renderLetter } from '../../config/hiring.js'

const EMPTY = { template: '', designation: '', ctc: '', breakup: [], joining_date: '', location: '', probation_months: 6, terms: '' }
const fromOffer = (o) => ({
  template: o.template ? String(o.template) : '', designation: o.designation, ctc: String(o.ctc ?? ''),
  breakup: Object.entries(o.breakup || {}).map(([name, amount]) => ({ name, amount: String(amount) })),
  joining_date: o.joining_date || '', location: o.location || '', probation_months: o.probation_months ?? 6, terms: o.terms || '',
})
const toBody = (f) => ({
  template: f.template ? Number(f.template) : null, designation: f.designation.trim(), ctc: Number(f.ctc),
  breakup: Object.fromEntries(f.breakup.filter((r) => r.name.trim()).map((r) => [r.name.trim(), Number(r.amount) || 0])),
  joining_date: f.joining_date, location: f.location, probation_months: Number(f.probation_months), terms: f.terms,
})

// /app/offers/new?application=…  and  /app/offers/:id
export default function OfferEditorPage() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const editing = Boolean(id)
  const navigate = useNavigate()
  const { can, user } = useAuth()
  const { notify } = useToast()
  const offer = useAsync(() => (editing ? getOffer(id) : Promise.resolve(null)), [id])
  const appId = editing ? offer.data?.application : params.get('application')
  const app = useAsync(() => (appId ? getApplication(appId) : Promise.resolve(null)), [appId])
  const templates = useAsync(() => listOfferTemplates(), [])
  const [f, setF] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState('')
  const [withdrawing, setWithdrawing] = useState(false)
  const [suggestions, setSuggestions] = useState(null)
  useEffect(() => {
    if (offer.data) setF(fromOffer(offer.data))
  }, [offer.data])

  const status = offer.data?.status || 'draft'
  const allowed = (OFFER_ACTIONS[status] || []).filter(([, perm]) => can(perm) || (!editing && perm === 'offers.update' && can('offers.create'))).map(([a]) => a)
  const writable = status === 'draft' && (editing ? can('offers.update') : can('offers.create'))
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e?.target ? e.target.value : e }))

  const act = async (name, fn, ok) => {
    setBusy(name)
    setErrors({})
    try {
      const res = await fn()
      notify(ok)
      return res
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
      return null
    } finally {
      setBusy('')
    }
  }
  const save = async () => {
    const res = await act('save', () => (editing ? updateOffer(id, toBody(f)) : createOffer({ application: Number(appId), ...toBody(f) })), 'Offer saved as a draft')
    if (res && !editing) navigate(`/app/offers/${res.id}`, { replace: true })
    if (res && editing) offer.reload()
  }
  const step = async (name, fn, ok) => {
    if (await act(name, fn, ok)) offer.reload()
  }
  const openPdf = async () => {
    const r = await act('pdf', () => offerPdf(id), 'Opening the PDF')
    if (r) window.open(absoluteUrl(r.url), '_blank', 'noopener')
  }

  if (editing && offer.loading) return <Spinner label="Loading offer" />
  if (offer.error) return <ErrorState error={offer.error} onRetry={offer.reload} />
  if (!appId) return <ErrorState error={{ message: 'Open the offer from the HR interview page of a selected candidate.' }} />

  const tpl = (templates.data?.results || []).find((t) => String(t.id) === f.template)
  const preview = renderLetter(tpl?.body || DEFAULT_LETTER, {
    company: user?.company?.name || '', today: date(new Date()), name: app.data?.candidate_name || 'Candidate',
    designation: f.designation, location: f.location, joining_date: date(f.joining_date), ctc: Number(f.ctc || 0).toLocaleString('en-IN'),
    breakup: f.breakup.filter((r) => r.name).map((r) => [r.name, Number(r.amount || 0).toLocaleString('en-IN')]),
    probation: f.probation_months, terms: f.terms, valid_until: offer.data?.valid_until ? date(offer.data.valid_until) : 'the validity date',
  })

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={editing ? `Offer: ${offer.data.candidate_name}` : `New offer${app.data ? `: ${app.data.candidate_name}` : ''}`}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={status} />{app.data?.job_title}{offer.data?.valid_until && ` · valid until ${date(offer.data.valid_until)}`}{appId && <Link to={`/app/hr-interview/${appId}`} className="text-indigo-700 hover:underline">HR interview</Link>}</span>}
        actions={<>
          {allowed.includes('save') && writable && <Button variant="secondary" busy={busy === 'save'} disabled={!f.designation.trim() || !f.ctc || !f.joining_date || !f.location.trim()} onClick={save}>Save draft</Button>}
          {editing && allowed.includes('submit') && <Button busy={busy === 'submit'} onClick={() => step('submit', () => submitOffer(id), 'Sent for approval')}>Send for approval</Button>}
          {allowed.includes('approve') && <Button icon="bi-check-lg" busy={busy === 'approve'} onClick={() => step('approve', () => approveOffer(id), 'Offer approved')}>Approve</Button>}
          {allowed.includes('send') && <Button icon="bi-send" busy={busy === 'send'} onClick={() => step('send', () => sendOffer(id), 'Offer sent to the candidate')}>Send to candidate</Button>}
          {allowed.includes('withdraw') && <Button variant="danger" onClick={() => setWithdrawing(true)}>Withdraw</Button>}
          {editing && offer.data?.sent_at && <Button variant="secondary" icon="bi-filetype-pdf" busy={busy === 'pdf'} onClick={openPdf}>PDF</Button>}
          {allowed.includes('next_best') && <Button variant="secondary" busy={busy === 'next'} onClick={async () => setSuggestions(await act('next', () => nextBest(id), 'Next-best candidates loaded'))}>Next-best candidates</Button>}
        </>}
      />
      {offer.data?.decline_reason && <p className="rounded-md bg-red-50 p-3 text-sm text-red-800">Declined: {offer.data.decline_reason}</p>}
      {offer.data?.accepted_at && <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-800">Accepted on {new Date(offer.data.accepted_at).toLocaleString('en-IN')} with the email code (IP {offer.data.accepted_ip}).</p>}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <fieldset disabled={!writable} className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2">
            <Select label="Letter template" className="sm:col-span-2" value={f.template} onChange={set('template')}
              options={[{ value: '', label: 'Standard letter' }, ...(templates.data?.results || []).filter((t) => t.is_active).map((t) => ({ value: String(t.id), label: t.name }))]} />
            <FormInput label="Designation" value={f.designation} onChange={set('designation')} error={errors.designation} />
            <FormInput label="CTC (₹ per year)" type="number" min="1" value={f.ctc} onChange={set('ctc')} error={errors.ctc} hint={f.ctc ? inr(f.ctc) : ''} />
            <FormInput label="Joining date" type="date" value={f.joining_date} onChange={set('joining_date')} error={errors.joining_date} />
            <FormInput label="Location" value={f.location} onChange={set('location')} error={errors.location} />
            <FormInput label="Probation (months)" type="number" min="0" value={f.probation_months} onChange={set('probation_months')} />
            <div className="sm:col-span-2"><BreakupEditor value={f.breakup} onChange={set('breakup')} ctc={f.ctc} error={errors.breakup} /></div>
            <TextArea label="Other terms" rows={3} className="sm:col-span-2" value={f.terms} onChange={set('terms')} />
          </fieldset>
          {errors.non_field_errors && <p role="alert" className="mt-2 text-sm text-red-700">{[].concat(errors.non_field_errors).join(' ')}</p>}
        </section>
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-2 text-sm font-semibold text-slate-500">Preview</h2>
          {/* letter text comes from our own templates; every value is escaped in renderLetter */}
          <article className="prose-sm max-w-none text-sm text-slate-800 [&_h1]:text-lg [&_h1]:font-semibold [&_h2]:mt-3 [&_h2]:font-semibold [&_p]:mt-2 [&_table]:mt-2 [&_td]:border [&_td]:px-2 [&_th]:border [&_th]:px-2"
            dangerouslySetInnerHTML={{ __html: preview }} />
          <p className="mt-3 text-xs text-slate-500">The PDF the candidate receives is made by the server when the offer is sent.</p>
        </section>
      </div>
      {suggestions && (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-2 font-semibold text-slate-900">Next-best candidates for this job</h2>
          {suggestions.length === 0 ? <p className="text-sm text-slate-500">No other candidates are far enough along.</p> : (
            <ul className="flex flex-col gap-2 text-sm">
              {suggestions.map((s) => (
                <li key={s.application} className="flex flex-wrap items-center justify-between gap-2">
                  <Link to={`/app/hr-interview/${s.application}`} className="text-indigo-700 hover:underline">{s.candidate_name}</Link>
                  <span className="text-slate-600">{Math.round(s.score)} ({s.basis === 'hire_confidence' ? 'Hire Confidence' : 'round results'}) · <StatusBadge status={s.status} /></span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      {withdrawing && (
        <ReasonDialog open title="Withdraw this offer?" text="The candidate can no longer accept it." confirmLabel="Withdraw" busy={busy === 'withdraw'}
          onConfirm={(reason) => { setWithdrawing(false); step('withdraw', () => withdrawOffer(id, reason), 'Offer withdrawn') }} onClose={() => setWithdrawing(false)} />
      )}
    </div>
  )
}

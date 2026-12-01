import { useState } from 'react'
import { exportReport } from '../../api/reports.js'
import useAuth from '../../auth/useAuth.js'
import useToast from '../toast/useToast.js'
import Button from '../ui/Button.jsx'

// Excel / PDF download of a report with the current filters (the server logs every export).
export default function ExportButtons({ name, filters }) {
  const { can } = useAuth()
  const { notify } = useToast()
  const [busy, setBusy] = useState('')
  if (!can('reports.export')) return null
  const download = async (file) => {
    setBusy(file)
    try {
      const { blob, filename } = await exportReport(name, filters, file)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      notify(err.message || 'The export failed.', 'error')
    } finally {
      setBusy('')
    }
  }
  return (
    <div className="flex gap-2">
      <Button variant="secondary" icon="bi-file-earmark-excel" busy={busy === 'xlsx'} onClick={() => download('xlsx')}>Excel</Button>
      <Button variant="secondary" icon="bi-file-earmark-pdf" busy={busy === 'pdf'} onClick={() => download('pdf')}>PDF</Button>
    </div>
  )
}

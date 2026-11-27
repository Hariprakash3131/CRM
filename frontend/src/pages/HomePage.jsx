import { useEffect, useState } from 'react'
import { getHealth } from '../api/health.js'

const LABELS = { database: 'Database', cache: 'Redis' }

export default function HomePage() {
  const [state, setState] = useState({ loading: true, data: null, error: null })

  useEffect(() => {
    let active = true
    getHealth()
      .then((data) => active && setState({ loading: false, data, error: null }))
      .catch(() =>
        active && setState({ loading: false, data: null, error: 'API is not reachable.' }),
      )
    return () => {
      active = false
    }
  }, [])

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-10">
      <h1 className="text-2xl font-semibold sm:text-3xl">Recruitment CRM</h1>
      <p className="mt-1 text-sm text-slate-500">System status</p>

      <section className="mt-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        {state.loading && (
          <p className="flex items-center gap-2 text-slate-500" role="status">
            <i className="bi bi-arrow-repeat animate-spin" aria-hidden="true" /> Checking…
          </p>
        )}

        {state.error && (
          <p className="flex items-center gap-2 text-red-600" role="alert">
            <i className="bi bi-x-circle-fill" aria-hidden="true" /> {state.error}
          </p>
        )}

        {state.data && (
          <>
            <p
              className={`flex items-center gap-2 font-medium ${
                state.data.status === 'ok' ? 'text-emerald-700' : 'text-amber-700'
              }`}
            >
              <i
                className={`bi ${
                  state.data.status === 'ok' ? 'bi-check-circle-fill' : 'bi-exclamation-triangle-fill'
                }`}
                aria-hidden="true"
              />
              {state.data.status === 'ok' ? 'All systems running' : 'Some services are down'}
            </p>
            <ul className="mt-4 divide-y divide-slate-100">
              {Object.entries(state.data.checks).map(([name, up]) => (
                <li key={name} className="flex items-center justify-between py-2 text-sm">
                  <span>{LABELS[name] ?? name}</span>
                  <span className={up ? 'text-emerald-700' : 'text-red-600'}>
                    {up ? 'Up' : 'Down'}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <a
        href="/api/docs/"
        className="mt-4 inline-flex items-center gap-1 text-sm text-indigo-600 hover:underline"
      >
        <i className="bi bi-journal-code" aria-hidden="true" /> API docs (Swagger)
      </a>
    </main>
  )
}

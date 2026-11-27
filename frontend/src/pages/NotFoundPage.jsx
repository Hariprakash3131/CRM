import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center px-4 text-center">
      <i className="bi bi-signpost-split text-4xl text-slate-400" aria-hidden="true" />
      <h1 className="mt-3 text-xl font-semibold">Page not found</h1>
      <Link to="/" className="mt-4 text-sm text-indigo-600 hover:underline">
        Go home
      </Link>
    </main>
  )
}

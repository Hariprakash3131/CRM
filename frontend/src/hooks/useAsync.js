import { useCallback, useEffect, useRef, useState } from 'react'

// Loads data for a page: { data, loading, error, reload }. `deps` re-run the loader.
export default function useAsync(loader, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const latest = useRef(0)

  const run = useCallback(async () => {
    const call = ++latest.current
    setState((s) => ({ ...s, loading: true, error: null }))
    try {
      const data = await loader()
      if (call === latest.current) setState({ data, loading: false, error: null })
    } catch (error) {
      if (call === latest.current) setState({ data: null, loading: false, error })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    run()
  }, [run])

  return { ...state, reload: run }
}

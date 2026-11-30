import { useCallback, useEffect, useMemo, useState } from 'react'
import AuthContext from './AuthContext.js'
import { can as canFor } from './permissions.js'
import { getMe, logout } from '../api/auth.js'
import { getTokens } from '../api/tokens.js'

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(() => Boolean(getTokens()))

  const refreshMe = useCallback(async () => {
    if (!getTokens()) {
      setUser(null)
      setLoading(false)
      return null
    }
    try {
      const me = await getMe()
      setUser(me)
      return me
    } catch {
      setUser(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshMe()
    const onLogout = () => setUser(null)
    window.addEventListener('crm:logout', onLogout)
    return () => window.removeEventListener('crm:logout', onLogout)
  }, [refreshMe])

  const signOut = useCallback(async () => {
    await logout().catch(() => {})
    setUser(null)
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      can: (code) => canFor(user, code),
      refreshMe,
      signIn: (me) => setUser(me),
      signOut,
    }),
    [user, loading, refreshMe, signOut],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

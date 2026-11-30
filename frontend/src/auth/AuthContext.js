import { createContext } from 'react'

// { user, loading, can(code), refreshMe(), signIn(user), signOut() }
const AuthContext = createContext(null)

export default AuthContext

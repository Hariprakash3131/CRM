import { useContext } from 'react'
import TestSessionContext from './TestSessionContext.js'

export default function useTestSession() {
  const ctx = useContext(TestSessionContext)
  if (!ctx) throw new Error('useTestSession must be used inside TestLayout')
  return ctx
}

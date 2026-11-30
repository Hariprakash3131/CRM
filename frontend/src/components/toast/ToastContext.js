import { createContext } from 'react'

// notify(message, tone = 'success' | 'error')
const ToastContext = createContext({ notify: () => {} })

export default ToastContext

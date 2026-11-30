import { createContext } from 'react'

// { token, camStream, screenStream, setStreams(cam, screen), clearStreams() }
const TestSessionContext = createContext(null)
export default TestSessionContext

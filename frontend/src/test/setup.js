import { afterEach, expect } from 'vitest'
import { cleanup } from '@testing-library/react'
import * as matchers from '@testing-library/jest-dom/matchers'

// Register jest-dom matchers on this project's vitest `expect` explicitly.
expect.extend(matchers)
afterEach(() => cleanup())

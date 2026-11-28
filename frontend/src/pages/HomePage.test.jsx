import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import HomePage from './HomePage.jsx'
import { getHealth } from '../api/health.js'

vi.mock('../api/health.js', () => ({ getHealth: vi.fn() }))

const renderPage = () =>
  render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  )

describe('HomePage', () => {
  it('shows all systems running when the API is healthy', async () => {
    getHealth.mockResolvedValue({ status: 'ok', checks: { database: true, cache: true } })
    renderPage()
    expect(screen.getByRole('status')).toHaveTextContent('Checking')
    expect(await screen.findByText('All systems running')).toBeInTheDocument()
  })

  it('shows which service is down when degraded', async () => {
    getHealth.mockResolvedValue({ status: 'degraded', checks: { database: false, cache: true } })
    renderPage()
    expect(await screen.findByText('Some services are down')).toBeInTheDocument()
    expect(screen.getByText('Down')).toBeInTheDocument()
  })

  it('shows an error when the API is unreachable', async () => {
    getHealth.mockRejectedValue(new Error('network'))
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('API is not reachable')
  })
})

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}))

import { OnboardingWizard } from '@/components/onboarding/OnboardingWizard'

describe('OnboardingWizard contract payloads', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends zillow/facebook sources and backend-compatible pet and bathroom phrasing', async () => {
    const captured: { payload: Record<string, unknown> | null } = { payload: null }

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      if (url.endsWith('/api/preferences') && init?.method === 'POST') {
        const parsed = JSON.parse(String(init.body)) as Record<string, unknown>
        captured.payload = parsed
        return {
          ok: true,
          json: async () => ({ id: 'pref-1', ...parsed }),
        } as Response
      }
      if (url.endsWith('/api/search-runs') && init?.method === 'POST') {
        return {
          ok: true,
          json: async () => ({
            id: 'run-1',
            discovery_run_id: 'd-1',
            city: 'Austin, TX',
            preference_id: 'pref-1',
            status: 'running',
            current_stage: 'discovery',
            cancel_requested: false,
            sources_checked: 0,
            managers_validated: 0,
            listings_seen: 0,
            great_matches: 0,
            worth_a_look: 0,
            near_misses: 0,
            filtered_out: 0,
            cost_usd_so_far: 0,
            active_revision: 1,
            started_at: new Date().toISOString(),
            finished_at: null,
            filter_summary: {},
            suggestions: [],
            suggestions_early_signal: false,
          }),
        } as Response
      }
      return { ok: true, json: async () => ({}) } as Response
    })

    vi.stubGlobal('fetch', fetchMock)

    render(<OnboardingWizard onCompleted={vi.fn()} />)

    fireEvent.change(screen.getByPlaceholderText('e.g. Austin, TX or San Francisco, CA'), {
      target: { value: 'Austin, TX' },
    })
    fireEvent.click(screen.getByRole('button', { name: '2+ BA' }))
    fireEvent.click(screen.getByRole('button', { name: /Dog Friendly/i }))
    fireEvent.click(screen.getByRole('button', { name: /Continue to AI Setup/i }))

    fireEvent.click(screen.getByRole('button', { name: /Continue to Sources/i }))

    fireEvent.click(screen.getByRole('checkbox', { name: /Zillow & Facebook Rentals/i }))
    fireEvent.change(screen.getByPlaceholderText('apify_api_...'), {
      target: { value: 'apify_api_test123' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Review & Launch/i }))

    fireEvent.click(screen.getByRole('button', { name: /Start Searching Now/i }))

    await waitFor(() => {
      expect(captured.payload).not.toBeNull()
    })

    expect(captured.payload?.sources_enabled).toEqual([
      'craigslist',
      'pm_direct',
      'zillow',
      'facebook',
    ])
    expect(String(captured.payload?.description)).toContain('2+ bathrooms')
    expect(String(captured.payload?.description)).toContain('dogs allowed (dog-friendly)')
  })
})

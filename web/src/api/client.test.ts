import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from './client'
import { fitTraitsInRows, formatRelativeTime, isUserRole, parseRoleplayProse } from './format'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('parseRoleplayProse', () => {
  it('normalizes escaped newlines and splits italic actions safely', () => {
    const raw = '*Aria draws Moonblade.*\\n\\n"Who goes there?" *She narrows her eyes.*'
    expect(parseRoleplayProse(raw)).toEqual([
      [{ text: 'Aria draws Moonblade.', italic: true }],
      [
        { text: '"Who goes there?" ', italic: false },
        { text: 'She narrows her eyes.', italic: true },
      ],
    ])
  })

  it('recognizes both human and user roles', () => {
    expect(isUserRole('human')).toBe(true)
    expect(isUserRole('user')).toBe(true)
    expect(isUserRole('assistant')).toBe(false)
  })

  it('treats timezone-naive backend timestamps as UTC', () => {
    const now = Date.now()
    const naiveUtc = new Date(now - 30_000).toISOString().replace('Z', '')
    expect(formatRelativeTime(naiveUtc)).toBe('just now')
  })

  it('fits trait pills within two rows and reserves room for +N badge', () => {
    expect(fitTraitsInRows([60, 70, 80], 240)).toBe(3)
    expect(fitTraitsInRows([80, 90, 100, 120, 70], 220)).toBe(3)
  })
})

describe('api client', () => {
  it('calls /api endpoints and unwraps JSON responses', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ slug: 'aria', name: 'Aria', background: 'Elven warrior' }],
    })
    vi.stubGlobal('fetch', fetchMock)

    const characters = await api.getCharacters()
    expect(characters).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledWith('/api/characters', { headers: {} })
  })

  it('surfaces FastAPI detail message on HTTP error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        json: async () => ({ detail: 'Thread not found: aria-1234' }),
      }),
    )

    await expect(api.getMessages('aria-1234')).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      message: 'Thread not found: aria-1234',
    } satisfies Partial<ApiError>)
  })
})

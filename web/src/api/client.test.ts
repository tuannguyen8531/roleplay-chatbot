import { afterEach, describe, expect, it, vi } from 'vitest'
import { ARCANA_SYMBOLS, formatArcanaLabel, getArcanaMeta, getCharacterArcana, syncArcanaRegistry } from './arcana'
import { ApiError, api } from './client'
import {
  countWords,
  extractOpeningQuote,
  fitTraitsInRows,
  formatRelativeTime,
  isUserRole,
  parseRoleplayBlocks,
  parseRoleplayProse,
  splitRoleplayParagraphs,
} from './format'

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

  it('counts words across whitespace and Vietnamese text', () => {
    expect(countWords('   ')).toBe(0)
    expect(countWords('Lâm Như Nguyệt\n  nhanh trí, dịu dàng')).toBe(7)
  })

  it('assigns distinct Arcana symbols and palettes across roster characters', () => {
    syncArcanaRegistry(['aria', 'kai', 'elizabeth', 'ruyue'])
    const items = ['aria', 'kai', 'elizabeth', 'ruyue'].map((slug) => getCharacterArcana(slug))
    expect(new Set(items.map((x) => x.index)).size).toBe(4)
    expect(new Set(items.map((x) => x.symbol)).size).toBe(4)
    expect(getCharacterArcana('ARIA')).toEqual(items[0])
    expect(ARCANA_SYMBOLS).toContain(items[0].symbol)
    for (const item of items) {
      expect(item.title).toBeTruthy()
      expect(item.svg).toContain('<svg')
    }
    expect(formatArcanaLabel(getArcanaMeta('dawnplume'))).toBe('I · Dawnplume')
    expect(formatArcanaLabel(getArcanaMeta('solstice'))).toBe('XII · Solstice')
  })

  it('extracts only the first spoken dialogue quote from a roleplay greeting', () => {
    const greeting =
      '*Aria rests her hand on Moonblade.*\\n\\n"A stranger in the Silverwood? Bold." *She tilts her head.* "Speak."'
    expect(extractOpeningQuote(greeting)).toBe('"A stranger in the Silverwood? Bold."')
  })

  it('separates pure narration blocks from dialogue blocks and handles unclosed streaming actions', () => {
    const sample = '*Aria draws Moonblade.*\\n\\n"Who goes there?"\\n\\n*She listens closely'
    expect(parseRoleplayBlocks(sample, true)).toEqual([
      { kind: 'narration', segments: [{ text: 'Aria draws Moonblade.', italic: true }] },
      { kind: 'dialogue', segments: [{ text: '"Who goes there?"', italic: false }] },
      { kind: 'narration', segments: [{ text: 'She listens closely', italic: true }] },
    ])
  })
})

describe('api client', () => {
  it('reads split stream events and displays paragraphs without splitting the stored reply', async () => {
    const result = { thread_id: 'aria-1', response: 'Chào bạn.\n\nMời vào.', turn_count: 1 }
    const encoder = new TextEncoder()
    const bytes = encoder.encode([
      JSON.stringify({ type: 'delta', text: 'Chào bạn.\n' }),
      JSON.stringify({ type: 'delta', text: '\nMời vào.' }),
      JSON.stringify({ type: 'done', result }),
      '',
    ].join('\n'))
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        bytes.forEach((byte) => controller.enqueue(Uint8Array.of(byte)))
        controller.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(body, { headers: { 'Content-Type': 'application/x-ndjson' } }),
    ))

    let text = ''
    const paragraphs: string[][] = []
    const saved = await api.sendMessage('aria-1', 'Hello', (delta) => {
      text += delta
      paragraphs.push(splitRoleplayParagraphs(text))
    })
    expect(paragraphs).toEqual([['Chào bạn.'], ['Chào bạn.', 'Mời vào.']])
    expect(saved).toEqual(result)
  })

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

  it('creates and deletes characters including 204 empty responses', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 201,
        json: async () => ({
          slug: 'abc1234',
          name: 'An Hòa',
          persona: 'Merchant',
          background: 'Village',
          greeting: 'Hello',
          traits: ['calm'],
          speech_style: 'default',
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 204,
      })
    vi.stubGlobal('fetch', fetchMock)

    const created = await api.createCharacter({
      name: 'An Hòa',
      persona: 'Merchant',
      background: 'Village',
      greeting: 'Hello',
      traits: ['calm'],
    })
    expect(created.slug).toBe('abc1234')
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/characters', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: 'An Hòa',
        persona: 'Merchant',
        background: 'Village',
        greeting: 'Hello',
        traits: ['calm'],
      }),
    })

    await expect(api.deleteCharacter('abc1234')).resolves.toBeUndefined()
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/characters/abc1234', {
      method: 'DELETE',
      headers: {},
    })
  })
})

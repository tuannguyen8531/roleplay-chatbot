export interface ProseSegment {
  text: string
  italic: boolean
}

export interface RoleplayBlock {
  kind: 'narration' | 'dialogue'
  segments: ProseSegment[]
}

export function splitRoleplayParagraphs(raw: string): string[] {
  return raw
    .replace(/\\n/g, '\n')
    .replace(/\r\n/g, '\n')
    .split(/\n(?:[^\S\n]*\n)+/)
    .map((part) => part.trim())
    .filter(Boolean)
}

function parseInlineAsterisks(paragraph: string, allowUnclosedTail = false): ProseSegment[] {
  const segments: ProseSegment[] = []
  const pattern = /\*([^*]+)\*/g
  let lastIndex = 0

  for (const match of paragraph.matchAll(pattern)) {
    const start = match.index ?? 0
    if (start > lastIndex) {
      segments.push({ text: paragraph.slice(lastIndex, start), italic: false })
    }
    segments.push({ text: match[1], italic: true })
    lastIndex = start + match[0].length
  }

  if (lastIndex < paragraph.length) {
    const rest = paragraph.slice(lastIndex)
    if (allowUnclosedTail && /^\*[^*]+$/.test(rest.trimStart())) {
      const leadingSpaces = rest.slice(0, rest.length - rest.trimStart().length)
      if (leadingSpaces) segments.push({ text: leadingSpaces, italic: false })
      segments.push({ text: rest.trimStart().slice(1), italic: true })
    } else {
      segments.push({ text: rest, italic: false })
    }
  }

  return segments
}

/**
 * Split roleplay text into paragraphs and `*action*` italic spans without HTML injection.
 * Also normalizes escaped `\n` sequences present in some seed greetings.
 */
export function parseRoleplayProse(raw: string): ProseSegment[][] {
  return splitRoleplayParagraphs(raw)
    .map((paragraph) => parseInlineAsterisks(paragraph))
    .filter((segments) => segments.length > 0)
}

/**
 * Classify each paragraph of an assistant roleplay turn into pure stage `narration`
 * (only `*action*` spans, rendered outside dialogue bubbles) or spoken `dialogue`.
 * When `streaming` is true, an unclosed `*action` at the end of the final paragraph
 * is treated as narration immediately so bubbles never flicker mid-stream.
 */
export function parseRoleplayBlocks(raw: string, streaming = false): RoleplayBlock[] {
  const paragraphs = splitRoleplayParagraphs(raw)
  return paragraphs
    .map((paragraph, idx) => {
      const isLast = idx === paragraphs.length - 1
      const segments = parseInlineAsterisks(paragraph, streaming && isLast)
      const hasSpoken = segments.some((seg) => !seg.italic && seg.text.trim().length > 0)
      const hasItalic = segments.some((seg) => seg.italic && seg.text.trim().length > 0)
      return {
        kind: hasItalic && !hasSpoken ? ('narration' as const) : ('dialogue' as const),
        segments,
      }
    })
    .filter((block) => block.segments.length > 0)
}

export function isUserRole(role: string): boolean {
  return role === 'human' || role === 'user'
}

/**
 * Extract the first spoken dialogue line from a roleplay greeting for display quotes,
 * omitting `*action*` stage directions that belong inside the chat scene.
 */
export function extractOpeningQuote(raw?: string | null): string {
  if (!raw) return ''
  const normalized = raw.replace(/\\n/g, '\n').replace(/\r\n/g, '\n').trim()
  if (!normalized) return ''

  const quoted = normalized.match(/["“]([^"”]+)["”]/)
  if (quoted?.[1]?.trim()) {
    const line = quoted[1].trim()
    return line.length > 160 ? `"${line.slice(0, 157).trimEnd()}…"` : `"${line}"`
  }

  const withoutActions = normalized
    .replace(/\*[^*]+\*/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  const fallback = withoutActions || normalized.replace(/\*/g, '').replace(/\s+/g, ' ').trim()
  return fallback.length > 160 ? `${fallback.slice(0, 157).trimEnd()}…` : fallback
}

export function formatRelativeTime(iso?: string | null): string {
  if (!iso) return ''
  const hasTimezone = /[zZ]|[+-]\d{2}:?\d{2}$/.test(iso)
  const timestamp = Date.parse(hasTimezone ? iso : `${iso}Z`)
  if (Number.isNaN(timestamp)) return ''

  const diffSec = Math.round((Date.now() - timestamp) / 1000)
  if (diffSec < 60) return 'just now'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`
  if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d ago`
  return new Date(timestamp).toLocaleDateString()
}

function countWrappedRows(widths: number[], containerWidth: number, gap: number): number {
  let rows = 1
  let lineWidth = 0
  for (const width of widths) {
    if (lineWidth > 0 && lineWidth + gap + width > containerWidth) {
      rows += 1
      lineWidth = width
    } else {
      lineWidth = lineWidth > 0 ? lineWidth + gap + width : width
    }
  }
  return rows
}

/**
 * Return how many trait chips fit within `maxRows` lines, reserving room for a `+N` pill when truncated.
 */
export const PRESET_TRAITS = [
  'brave',
  'witty',
  'loyal',
  'calm',
  'observant',
  'mysterious',
  'sarcastic',
  'kind',
  'cunning',
  'polite',
  'reckless',
  'stoic',
  'playful',
  'protective',
  'resourceful',
  'curious',
] as const

export const CHARACTER_LIMITS = {
  nameChars: 60,
  personaWords: 120,
  personaChars: 1000,
  backgroundWords: 200,
  backgroundChars: 1600,
  greetingWords: 150,
  greetingChars: 1200,
  speechStyleWords: 60,
  speechStyleChars: 400,
  maxTraits: 12,
  traitChars: 32,
} as const

export const CHAT_MESSAGE_LIMITS = {
  words: 500,
  chars: 4000,
} as const

export function countWords(text: string): number {
  const trimmed = text.trim()
  return trimmed ? trimmed.split(/\s+/).length : 0
}

export function fitTraitsInRows(
  widths: number[],
  containerWidth: number,
  maxRows = 2,
  gap = 6,
  badgeWidth = 42,
): number {
  if (widths.length === 0 || containerWidth <= 0) return widths.length
  if (countWrappedRows(widths, containerWidth, gap) <= maxRows) return widths.length

  for (let count = widths.length - 1; count >= 1; count -= 1) {
    if (countWrappedRows([...widths.slice(0, count), badgeWidth], containerWidth, gap) <= maxRows) {
      return count
    }
  }
  return 0
}

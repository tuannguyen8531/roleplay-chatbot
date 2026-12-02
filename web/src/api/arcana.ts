import { reactive } from 'vue'

import emperorSvg from '@/assets/arcana/emperor.svg?raw'
import empressSvg from '@/assets/arcana/empress.svg?raw'
import foolSvg from '@/assets/arcana/fool.svg?raw'
import hermitSvg from '@/assets/arcana/hermit.svg?raw'
import highPriestessSvg from '@/assets/arcana/high-priestess.svg?raw'
import justiceSvg from '@/assets/arcana/justice.svg?raw'
import loversSvg from '@/assets/arcana/lovers.svg?raw'
import magicianSvg from '@/assets/arcana/magician.svg?raw'
import moonSvg from '@/assets/arcana/moon.svg?raw'
import starSvg from '@/assets/arcana/star.svg?raw'
import sunSvg from '@/assets/arcana/sun.svg?raw'
import wheelOfFortuneSvg from '@/assets/arcana/wheel-of-fortune.svg?raw'

export const ARCANA_SYMBOLS = [
  'fool',
  'magician',
  'high-priestess',
  'empress',
  'emperor',
  'lovers',
  'hermit',
  'wheel-of-fortune',
  'justice',
  'star',
  'moon',
  'sun',
] as const

export type ArcanaSymbol = (typeof ARCANA_SYMBOLS)[number]

export interface ArcanaMeta {
  numeral: string
  title: string
  svg: string
}

export const ARCANA_CATALOG: Record<ArcanaSymbol, ArcanaMeta> = {
  fool: { numeral: '', title: 'The Fool', svg: foolSvg },
  magician: { numeral: 'I', title: 'The Magician', svg: magicianSvg },
  'high-priestess': { numeral: 'II', title: 'The High Priestess', svg: highPriestessSvg },
  empress: { numeral: 'III', title: 'The Empress', svg: empressSvg },
  emperor: { numeral: 'IV', title: 'The Emperor', svg: emperorSvg },
  lovers: { numeral: 'VI', title: 'The Lovers', svg: loversSvg },
  hermit: { numeral: 'IX', title: 'The Hermit', svg: hermitSvg },
  'wheel-of-fortune': { numeral: 'X', title: 'Wheel of Fortune', svg: wheelOfFortuneSvg },
  justice: { numeral: 'XI', title: 'Justice', svg: justiceSvg },
  star: { numeral: 'XVII', title: 'The Star', svg: starSvg },
  moon: { numeral: 'XVIII', title: 'The Moon', svg: moonSvg },
  sun: { numeral: 'XIX', title: 'The Sun', svg: sunSvg },
}

export interface CharacterArcana extends ArcanaMeta {
  symbol: ArcanaSymbol
  color: string
  soft: string
  index: number
}

const PALETTE_COUNT = 8

function hashSlug(input: string): number {
  let hash = 2166136261
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

export function getArcanaMeta(symbol: ArcanaSymbol): ArcanaMeta {
  return ARCANA_CATALOG[symbol] ?? ARCANA_CATALOG.star
}

export function formatArcanaLabel(meta: Pick<ArcanaMeta, 'numeral' | 'title'>): string {
  return meta.numeral ? `${meta.numeral} · ${meta.title}` : meta.title
}

function makeArcana(paletteIdx: number, symbolIdx: number): CharacterArcana {
  const symbol = ARCANA_SYMBOLS[symbolIdx % ARCANA_SYMBOLS.length]
  const meta = getArcanaMeta(symbol)
  return {
    symbol,
    ...meta,
    color: `var(--arcana-${paletteIdx % PALETTE_COUNT})`,
    soft: `var(--arcana-${paletteIdx % PALETTE_COUNT}-soft)`,
    index: paletteIdx % PALETTE_COUNT,
  }
}

const registry = reactive<Record<string, CharacterArcana>>({})

/**
 * Assign distinct aura colors (up to 8 unique) and Major Arcana occult sigils (up to 12 unique)
 * across the active character roster so companions never look monotone.
 */
export function syncArcanaRegistry(slugs: string[]): void {
  const unique = Array.from(new Set(slugs.map((s) => s.trim().toLowerCase()).filter(Boolean))).sort()
  const usedPalettes = new Set<number>()
  const usedSymbols = new Set<number>()

  for (const slug of unique) {
    const hash = hashSlug(slug)
    let paletteIdx = hash % PALETTE_COUNT
    if (usedPalettes.size < PALETTE_COUNT) {
      while (usedPalettes.has(paletteIdx)) {
        paletteIdx = (paletteIdx + 1) % PALETTE_COUNT
      }
    }
    usedPalettes.add(paletteIdx)

    let symbolIdx = (hash >>> 3) % ARCANA_SYMBOLS.length
    if (usedSymbols.size < ARCANA_SYMBOLS.length) {
      while (usedSymbols.has(symbolIdx)) {
        symbolIdx = (symbolIdx + 1) % ARCANA_SYMBOLS.length
      }
    }
    usedSymbols.add(symbolIdx)

    registry[slug] = makeArcana(paletteIdx, symbolIdx)
  }
}

/**
 * Look up a character's Major Arcana occult sigil, Tarot metadata, and color aura.
 */
export function getCharacterArcana(slug: string): CharacterArcana {
  const key = slug.trim().toLowerCase() || 'companion'
  if (registry[key]) return registry[key]
  const hash = hashSlug(key)
  return makeArcana(hash % PALETTE_COUNT, (hash >>> 3) % ARCANA_SYMBOLS.length)
}

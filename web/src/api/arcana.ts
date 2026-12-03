import { reactive } from 'vue'

import arcanumSvg from '@/assets/arcana/arcanum.svg?raw'
import astralisSvg from '@/assets/arcana/astralis.svg?raw'
import astrolabeSvg from '@/assets/arcana/astrolabe.svg?raw'
import dawnplumeSvg from '@/assets/arcana/dawnplume.svg?raw'
import ironhornSvg from '@/assets/arcana/ironhorn.svg?raw'
import rosecrownSvg from '@/assets/arcana/rosecrown.svg?raw'
import scaleswornSvg from '@/assets/arcana/scalesworn.svg?raw'
import solsticeSvg from '@/assets/arcana/solstice.svg?raw'
import starlanternSvg from '@/assets/arcana/starlantern.svg?raw'
import twinflameSvg from '@/assets/arcana/twinflame.svg?raw'
import veilmoonSvg from '@/assets/arcana/veilmoon.svg?raw'
import watchtowerSvg from '@/assets/arcana/watchtower.svg?raw'

export const ARCANA_SYMBOLS = [
  'dawnplume',
  'arcanum',
  'veilmoon',
  'rosecrown',
  'ironhorn',
  'twinflame',
  'starlantern',
  'astrolabe',
  'scalesworn',
  'astralis',
  'watchtower',
  'solstice',
] as const

export type ArcanaSymbol = (typeof ARCANA_SYMBOLS)[number]

export interface ArcanaMeta {
  numeral: string
  title: string
  svg: string
}

export const ARCANA_CATALOG: Record<ArcanaSymbol, ArcanaMeta> = {
  dawnplume: { numeral: 'I', title: 'Dawnplume', svg: dawnplumeSvg },
  arcanum: { numeral: 'II', title: 'Arcanum', svg: arcanumSvg },
  veilmoon: { numeral: 'III', title: 'Veilmoon', svg: veilmoonSvg },
  rosecrown: { numeral: 'IV', title: 'Rosecrown', svg: rosecrownSvg },
  ironhorn: { numeral: 'V', title: 'Ironhorn', svg: ironhornSvg },
  twinflame: { numeral: 'VI', title: 'Twinflame', svg: twinflameSvg },
  starlantern: { numeral: 'VII', title: 'Starlantern', svg: starlanternSvg },
  astrolabe: { numeral: 'VIII', title: 'Astrolabe', svg: astrolabeSvg },
  scalesworn: { numeral: 'IX', title: 'Scalesworn', svg: scaleswornSvg },
  astralis: { numeral: 'X', title: 'Astralis', svg: astralisSvg },
  watchtower: { numeral: 'XI', title: 'Watchtower', svg: watchtowerSvg },
  solstice: { numeral: 'XII', title: 'Solstice', svg: solsticeSvg },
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
  return ARCANA_CATALOG[symbol] ?? ARCANA_CATALOG.astralis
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
 * Assign distinct aura colors (up to 8 unique) and Grimoire Seals (up to 12 unique)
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
 * Look up a character's Grimoire Seal, metadata, and color aura.
 */
export function getCharacterArcana(slug: string): CharacterArcana {
  const key = slug.trim().toLowerCase() || 'companion'
  if (registry[key]) return registry[key]
  const hash = hashSlug(key)
  return makeArcana(hash % PALETTE_COUNT, (hash >>> 3) % ARCANA_SYMBOLS.length)
}

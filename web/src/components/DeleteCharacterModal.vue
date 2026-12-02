<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { AlertCircle, Loader2, X } from '@lucide/vue'
import { getCharacterArcana } from '@/api/arcana'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import type { CharacterSummary } from '@/api/types'

const props = defineProps<{
  character: CharacterSummary | null
  threadCount: number
  deleting: boolean
  error: string | null
}>()

const emit = defineEmits<{
  close: []
  confirm: [slug: string]
}>()

const arcana = computed(() => getCharacterArcana(props.character?.slug ?? 'companion'))
const ritualActive = ref(false)
let ritualTimer: number | null = null

const isBusy = computed(() => props.deleting || ritualActive.value)

function clearRitualTimer() {
  if (ritualTimer !== null) {
    window.clearTimeout(ritualTimer)
    ritualTimer = null
  }
}

watch(
  () => props.character,
  () => {
    clearRitualTimer()
    ritualActive.value = false
  },
)

watch(
  () => props.error,
  (err) => {
    if (err) {
      clearRitualTimer()
      ritualActive.value = false
    }
  },
)

function handleConfirm() {
  if (isBusy.value || !props.character) return
  const slug = props.character.slug
  ritualActive.value = true
  clearRitualTimer()
  ritualTimer = window.setTimeout(() => {
    ritualTimer = null
    emit('confirm', slug)
  }, 1500)
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.character && !isBusy.value) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => {
  clearRitualTimer()
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <Transition
    enter-active-class="transition-opacity duration-200 ease-out"
    enter-from-class="opacity-0"
    enter-to-class="opacity-100"
    leave-active-class="transition-opacity duration-150 ease-in"
    leave-from-class="opacity-100"
    leave-to-class="opacity-0"
  >
    <div
      v-if="character"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
      @click.self="!isBusy && emit('close')"
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="delete-character-title"
        aria-describedby="delete-character-desc"
        class="grimoire-parchment w-full max-w-md overflow-hidden"
      >
        <!-- Corner ink flourishes -->
        <span class="pointer-events-none absolute left-3 top-3 z-10 h-3.5 w-3.5 border-l-2 border-t-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute right-3 top-3 z-10 h-3.5 w-3.5 border-r-2 border-t-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-3 left-3 z-10 h-3.5 w-3.5 border-b-2 border-l-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-3 right-3 z-10 h-3.5 w-3.5 border-b-2 border-r-2 border-(--p-corner)" aria-hidden="true" />

        <!-- Subtle rotating watermark Arcana sigil (dissolves over 1.5s on farewell) -->
        <div
          class="pointer-events-none absolute -bottom-14 -right-12 z-0 text-(--p-crimson)"
          :class="isBusy ? 'grimoire-ritual-dissolve' : 'opacity-[0.1]'"
          aria-hidden="true"
        >
          <ArcanaSigil :symbol="arcana.symbol" :size="230" spin-ring />
        </div>

        <!-- Parchment Header -->
        <div class="relative z-10 flex items-start justify-between gap-3 border-b border-(--p-border-soft) px-6 pb-4 pt-6">
          <div class="flex items-center gap-3.5">
            <span
              class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-[1.5px] border-(--p-crimson)/55 bg-(--p-crimson-soft) p-1 text-(--p-crimson)"
              :class="isBusy ? 'grimoire-medallion-dissolve' : ''"
              aria-hidden="true"
            >
              <ArcanaSigil :symbol="arcana.symbol" :size="38" />
            </span>
            <div class="min-w-0">
              <p class="font-display text-[10px] font-bold tracking-[0.18em] text-(--p-crimson) uppercase">
                ✦ Rite of Farewell
              </p>
              <h2 id="delete-character-title" class="mt-0.5 truncate font-display text-lg font-extrabold text-(--p-ink)">
                Release {{ character.name }}?
              </h2>
            </div>
          </div>

          <button
            type="button"
            class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-(--p-ink-muted) transition-colors hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink) disabled:opacity-50"
            :disabled="isBusy"
            aria-label="Close farewell scroll"
            @click="emit('close')"
          >
            <X :size="16" />
          </button>
        </div>

        <!-- Manuscript Body -->
        <div id="delete-character-desc" class="relative z-10 space-y-3.5 px-6 py-5 font-serif text-sm text-(--p-ink-soft)">
          <p class="leading-relaxed">
            To sunder this covenant is to bid <strong class="font-display font-bold text-(--p-ink)">{{ character.name }}</strong>
            pass beyond the veil. Every ink-mark of their sojourn shall fade from these pages:
          </p>
          <ul class="space-y-1.5 pl-1 text-[13px] leading-relaxed text-(--p-ink-soft)">
            <li class="flex items-start gap-2">
              <span class="mt-0.5 text-[10px] text-(--p-crimson)" aria-hidden="true">✦</span>
              <span>
                <template v-if="threadCount > 0">
                  All {{ threadCount }} bound {{ threadCount === 1 ? 'chronicle' : 'chronicles' }} and roads walked together
                </template>
                <template v-else>
                  Every bound chronicle and road walked together
                </template>
              </span>
            </li>
            <li class="flex items-start gap-2">
              <span class="mt-0.5 text-[10px] text-(--p-crimson)" aria-hidden="true">✦</span>
              <span>All whispered memories and truths kept in their name</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="mt-0.5 text-[10px] text-(--p-crimson)" aria-hidden="true">✦</span>
              <span>Their likeness and Major Arcana seal</span>
            </li>
          </ul>
          <p class="border-l-2 border-(--p-crimson)/65 pl-3 text-xs italic text-(--p-crimson)">
            Once the seal is broken, no incantation may call them back.
          </p>

          <div
            v-if="error"
            role="alert"
            class="flex items-start gap-2 rounded-lg border border-(--p-crimson)/40 bg-(--p-crimson-soft) px-3 py-2.5 font-sans text-xs text-(--p-crimson)"
          >
            <AlertCircle :size="15" class="mt-0.5 shrink-0" />
            <span>{{ error }}</span>
          </div>
        </div>

        <!-- Wax-Seal Footer -->
        <div class="relative z-10 flex items-center justify-end gap-2.5 border-t border-(--p-border-soft) bg-(--p-footer) px-6 py-4">
          <button
            type="button"
            class="min-h-[40px] rounded-lg border border-(--p-border) bg-(--p-btn-bg) px-4 py-2 font-display text-[11px] font-bold tracking-[0.11em] text-(--p-ink-soft) uppercase transition-colors hover:border-(--p-gold) hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink) disabled:opacity-50"
            :disabled="isBusy"
            @click="emit('close')"
          >
            Keep the Bond
          </button>
          <button
            type="button"
            class="grimoire-wax-btn group inline-flex min-h-[40px] items-center justify-center gap-2 px-4 py-2 font-display text-[11px] font-bold tracking-[0.12em] uppercase disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="isBusy"
            @click="handleConfirm"
          >
            <Loader2 v-if="isBusy" :size="15" class="animate-spin" />
            <GrimoireIcon v-else name="delete" :size="15" />
            <span>{{ isBusy ? 'Unbinding…' : error ? 'Retry the Rite' : 'Break the Seal' }}</span>
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

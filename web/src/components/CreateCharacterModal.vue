<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { AlertCircle, Check, Loader2, Plus, X } from '@lucide/vue'
import { CHARACTER_LIMITS, PRESET_TRAITS, countWords } from '@/api/format'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import type { CreateCharacterRequest } from '@/api/types'

const props = defineProps<{
  open: boolean
  submitting: boolean
  serverError: string | null
}>()

const emit = defineEmits<{
  close: []
  submit: [payload: CreateCharacterRequest]
}>()

const nameInput = ref<HTMLInputElement | null>(null)
const traitInput = ref('')
const traits = ref<string[]>([])
const ritualActive = ref(false)
let ritualTimer: number | null = null

const isBusy = computed(() => props.submitting || ritualActive.value)

function clearRitualTimer() {
  if (ritualTimer !== null) {
    window.clearTimeout(ritualTimer)
    ritualTimer = null
  }
}

const form = reactive({
  name: '',
  persona: '',
  background: '',
  greeting: '',
  speech_style: '',
})

const fieldErrors = reactive<
  Record<'name' | 'persona' | 'background' | 'greeting' | 'speech_style' | 'traits', string>
>({
  name: '',
  persona: '',
  background: '',
  greeting: '',
  speech_style: '',
  traits: '',
})

const personaWords = computed(() => countWords(form.persona))
const backgroundWords = computed(() => countWords(form.background))
const greetingWords = computed(() => countWords(form.greeting))
const styleWords = computed(() => countWords(form.speech_style))

const hasWordOverflow = computed(
  () =>
    personaWords.value > CHARACTER_LIMITS.personaWords ||
    backgroundWords.value > CHARACTER_LIMITS.backgroundWords ||
    greetingWords.value > CHARACTER_LIMITS.greetingWords ||
    styleWords.value > CHARACTER_LIMITS.speechStyleWords,
)

function counterClass(current: number, max: number): string {
  if (current > max) return 'font-semibold text-(--p-crimson)'
  if (current >= Math.floor(max * 0.85)) return 'font-medium text-(--p-gold)'
  return 'text-(--p-ink-muted)'
}

function resetForm() {
  form.name = ''
  form.persona = ''
  form.background = ''
  form.greeting = ''
  form.speech_style = ''
  traitInput.value = ''
  traits.value = []
  fieldErrors.name = ''
  fieldErrors.persona = ''
  fieldErrors.background = ''
  fieldErrors.greeting = ''
  fieldErrors.speech_style = ''
  fieldErrors.traits = ''
}

watch(
  () => props.open,
  async (isOpen) => {
    clearRitualTimer()
    ritualActive.value = false
    if (!isOpen) return
    resetForm()
    await nextTick()
    nameInput.value?.focus()
  },
)

watch(
  () => props.serverError,
  (err) => {
    if (err) {
      clearRitualTimer()
      ritualActive.value = false
    }
  },
)

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.open && !isBusy.value) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => {
  clearRitualTimer()
  window.removeEventListener('keydown', handleKeydown)
})

function hasTrait(label: string): boolean {
  const target = label.toLowerCase()
  return traits.value.some((item) => item.toLowerCase() === target)
}

function addTraitValue(raw: string): boolean {
  const cleaned = raw.trim().slice(0, CHARACTER_LIMITS.traitChars)
  if (!cleaned) return false
  if (hasTrait(cleaned)) return false
  if (traits.value.length >= CHARACTER_LIMITS.maxTraits) {
    fieldErrors.traits = `At most ${CHARACTER_LIMITS.maxTraits} hallmarks may be inscribed.`
    return false
  }
  fieldErrors.traits = ''
  traits.value.push(cleaned)
  return true
}

function togglePresetTrait(preset: string) {
  const idx = traits.value.findIndex((item) => item.toLowerCase() === preset.toLowerCase())
  if (idx >= 0) {
    traits.value.splice(idx, 1)
    fieldErrors.traits = ''
    return
  }
  addTraitValue(preset)
}

function commitTraitInput() {
  const parts = traitInput.value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
  for (const part of parts) {
    addTraitValue(part)
  }
  traitInput.value = ''
}

function onTraitKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' || event.key === ',') {
    event.preventDefault()
    commitTraitInput()
  } else if (event.key === 'Backspace' && !traitInput.value && traits.value.length > 0) {
    traits.value.pop()
    fieldErrors.traits = ''
  }
}

function removeTrait(index: number) {
  traits.value.splice(index, 1)
  fieldErrors.traits = ''
}

function handleSubmit() {
  if (isBusy.value) return
  commitTraitInput()

  const name = form.name.trim()
  const persona = form.persona.trim()
  const background = form.background.trim()
  const greeting = form.greeting.trim()
  const speechStyle = form.speech_style.trim()

  fieldErrors.name = !name
    ? 'A true name must be inscribed.'
    : name.length > CHARACTER_LIMITS.nameChars
      ? `At most ${CHARACTER_LIMITS.nameChars} letters may fit upon the seal.`
      : ''

  fieldErrors.persona = !persona
    ? 'Inscribe their soul and bearing.'
    : personaWords.value > CHARACTER_LIMITS.personaWords
      ? `Keep this passage within ${CHARACTER_LIMITS.personaWords} words.`
      : ''

  fieldErrors.background = !background
    ? 'Inscribe their origins and chronicle.'
    : backgroundWords.value > CHARACTER_LIMITS.backgroundWords
      ? `Keep this chronicle within ${CHARACTER_LIMITS.backgroundWords} words.`
      : ''

  fieldErrors.greeting = !greeting
    ? 'Inscribe the first words they speak.'
    : greetingWords.value > CHARACTER_LIMITS.greetingWords
      ? `Keep their first words within ${CHARACTER_LIMITS.greetingWords} words.`
      : ''

  fieldErrors.speech_style =
    styleWords.value > CHARACTER_LIMITS.speechStyleWords
      ? `Keep their cadence within ${CHARACTER_LIMITS.speechStyleWords} words.`
      : ''

  if (
    fieldErrors.name ||
    fieldErrors.persona ||
    fieldErrors.background ||
    fieldErrors.greeting ||
    fieldErrors.speech_style
  ) {
    return
  }

  const payload: CreateCharacterRequest = {
    name,
    persona,
    background,
    greeting,
    traits: [...traits.value],
    ...(speechStyle ? { speech_style: speechStyle } : {}),
  }

  ritualActive.value = true
  clearRitualTimer()
  ritualTimer = window.setTimeout(() => {
    ritualTimer = null
    emit('submit', payload)
  }, 1500)
}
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
      v-if="open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
      @click.self="!isBusy && emit('close')"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="create-character-title"
        class="grimoire-parchment flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden"
      >
        <!-- Corner ink flourishes -->
        <span class="pointer-events-none absolute left-3 top-3 z-20 h-3.5 w-3.5 border-l-2 border-t-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute right-3 top-3 z-20 h-3.5 w-3.5 border-r-2 border-t-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-3 left-3 z-20 h-3.5 w-3.5 border-b-2 border-l-2 border-(--p-corner)" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-3 right-3 z-20 h-3.5 w-3.5 border-b-2 border-r-2 border-(--p-corner)" aria-hidden="true" />

        <!-- Subtle watermark wheel sigil behind parchment (ignites for 1.5s on summon) -->
        <div
          class="pointer-events-none absolute -right-16 -top-14 z-0 text-(--p-gold) transition-opacity duration-300"
          :class="isBusy ? 'grimoire-ritual-ignite' : 'opacity-[0.09]'"
          aria-hidden="true"
        >
          <ArcanaSigil symbol="wheel-of-fortune" :size="260" spin-ring />
        </div>

        <!-- Parchment Header -->
        <div class="relative z-10 flex items-start justify-between gap-3 border-b border-(--p-border-soft) px-6 pb-4 pt-6">
          <div>
            <p class="font-display text-[10px] font-bold tracking-[0.18em] text-(--p-gold) uppercase">
              ✦ Covenant of the Grimoire
            </p>
            <h2 id="create-character-title" class="mt-0.5 font-display text-xl font-extrabold tracking-wide text-(--p-ink)">
              Scroll of Summoning
            </h2>
            <p class="mt-1 font-serif text-xs italic text-(--p-ink-muted)">
              Inscribe a soul’s true name and bind their Major Arcana seal unto these pages.
            </p>
          </div>
          <button
            type="button"
            class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-(--p-ink-muted) transition-colors hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink) disabled:opacity-50"
            :disabled="isBusy"
            aria-label="Close scroll of summoning"
            @click="emit('close')"
          >
            <X :size="17" />
          </button>
        </div>

        <!-- Manuscript Form Body -->
        <form
          id="create-character-form"
          class="grimoire-parchment-scroll relative z-10 flex-1 space-y-4 overflow-y-auto px-6 py-5"
          @submit.prevent="handleSubmit"
        >
          <div
            v-if="serverError"
            role="alert"
            class="flex items-center gap-2 rounded-lg border border-(--p-crimson)/40 bg-(--p-crimson-soft) px-3.5 py-2.5 text-xs text-(--p-crimson)"
          >
            <AlertCircle :size="15" class="shrink-0" />
            <span>{{ serverError }}</span>
          </div>

          <!-- True Name -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-name" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                True Name <span class="text-(--p-crimson)">*</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(form.name.trim().length, CHARACTER_LIMITS.nameChars)">
                {{ form.name.trim().length }} / {{ CHARACTER_LIMITS.nameChars }}
              </span>
            </div>
            <input
              id="char-name"
              ref="nameInput"
              v-model="form.name"
              type="text"
              autocomplete="off"
              :maxlength="CHARACTER_LIMITS.nameChars"
              placeholder="e.g. Lin Ruyue, Ser Alistair of Silverwood"
              class="grimoire-parchment-input mt-1.5 w-full rounded-lg px-3.5 py-2.5 font-serif text-sm"
              :class="fieldErrors.name ? 'border-(--p-crimson)!' : ''"
              @input="fieldErrors.name = ''"
            />
            <p v-if="fieldErrors.name" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.name }}</p>
          </div>

          <!-- Soul & Nature -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-persona" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                Soul &amp; Nature <span class="text-(--p-crimson)">*</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(personaWords, CHARACTER_LIMITS.personaWords)">
                {{ personaWords }} / {{ CHARACTER_LIMITS.personaWords }} words
              </span>
            </div>
            <textarea
              id="char-persona"
              v-model="form.persona"
              rows="2"
              :maxlength="CHARACTER_LIMITS.personaChars"
              placeholder="Their bearing, temperament, and the part they walk in this realm…"
              class="grimoire-parchment-input mt-1.5 w-full resize-y rounded-lg px-3.5 py-2.5 font-serif text-sm leading-relaxed"
              :class="fieldErrors.persona || personaWords > CHARACTER_LIMITS.personaWords ? 'border-(--p-crimson)!' : ''"
              @input="fieldErrors.persona = ''"
            />
            <p v-if="fieldErrors.persona" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.persona }}</p>
          </div>

          <!-- Chronicle & Origins -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-background" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                Chronicle &amp; Origins <span class="text-(--p-crimson)">*</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(backgroundWords, CHARACTER_LIMITS.backgroundWords)">
                {{ backgroundWords }} / {{ CHARACTER_LIMITS.backgroundWords }} words
              </span>
            </div>
            <textarea
              id="char-background"
              v-model="form.background"
              rows="3"
              :maxlength="CHARACTER_LIMITS.backgroundChars"
              placeholder="Whence they came, oaths sworn, old scars, and the quest that drives them…"
              class="grimoire-parchment-input mt-1.5 w-full resize-y rounded-lg px-3.5 py-2.5 font-serif text-sm leading-relaxed"
              :class="fieldErrors.background || backgroundWords > CHARACTER_LIMITS.backgroundWords ? 'border-(--p-crimson)!' : ''"
              @input="fieldErrors.background = ''"
            />
            <p v-if="fieldErrors.background" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.background }}</p>
          </div>

          <!-- First Words -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-greeting" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                First Words <span class="text-(--p-crimson)">*</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(greetingWords, CHARACTER_LIMITS.greetingWords)">
                {{ greetingWords }} / {{ CHARACTER_LIMITS.greetingWords }} words
              </span>
            </div>
            <textarea
              id="char-greeting"
              v-model="form.greeting"
              rows="3"
              :maxlength="CHARACTER_LIMITS.greetingChars"
              placeholder='*She inclines her head beneath the lantern glow.* "Well met, wanderer."'
              class="grimoire-parchment-input mt-1.5 w-full resize-y rounded-lg px-3.5 py-2.5 font-serif text-sm leading-relaxed"
              :class="fieldErrors.greeting || greetingWords > CHARACTER_LIMITS.greetingWords ? 'border-(--p-crimson)!' : ''"
              @input="fieldErrors.greeting = ''"
            />
            <p v-if="fieldErrors.greeting" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.greeting }}</p>
            <p v-else class="mt-1 font-serif text-[11.5px] italic text-(--p-ink-muted)">
              Enclose gestures in <code class="font-mono not-italic text-(--p-ink-soft)">*asterisks*</code> to weave italicized narration.
            </p>
          </div>

          <!-- Hallmarks of Spirit (Traits) -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-traits" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                Hallmarks of Spirit <span class="font-serif text-[11px] font-normal italic tracking-normal text-(--p-ink-muted) normal-case">(optional)</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(traits.length, CHARACTER_LIMITS.maxTraits)">
                {{ traits.length }} / {{ CHARACTER_LIMITS.maxTraits }}
              </span>
            </div>

            <!-- Inscribed hallmarks -->
            <div v-if="traits.length" class="mt-2 flex flex-wrap gap-1.5">
              <span
                v-for="(trait, index) in traits"
                :key="trait"
                class="inline-flex items-center gap-1 rounded-full border border-(--p-gold)/45 bg-(--p-gold-soft) py-0.5 pl-2.5 pr-1.5 font-serif text-xs font-medium text-(--p-gold)"
              >
                <span>{{ trait }}</span>
                <button
                  type="button"
                  class="inline-flex h-4 w-4 items-center justify-center rounded-full text-(--p-gold)/80 hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink)"
                  :aria-label="`Remove hallmark ${trait}`"
                  @click="removeTrait(index)"
                >
                  <X :size="11" />
                </button>
              </span>
            </div>

            <!-- Custom hallmark input -->
            <div class="mt-2 flex gap-2">
              <input
                id="char-traits"
                v-model="traitInput"
                type="text"
                autocomplete="off"
                :maxlength="CHARACTER_LIMITS.traitChars"
                :disabled="traits.length >= CHARACTER_LIMITS.maxTraits"
                placeholder="Inscribe a hallmark and press Enter or comma…"
                class="grimoire-parchment-input min-w-0 flex-1 rounded-lg px-3.5 py-2 font-serif text-sm disabled:opacity-60"
                @keydown="onTraitKeydown"
              />
              <button
                type="button"
                class="inline-flex h-10 items-center gap-1 rounded-lg border border-(--p-border) bg-(--p-btn-bg) px-3 font-display text-[11px] font-bold tracking-[0.08em] text-(--p-ink-soft) uppercase transition-colors hover:border-(--p-gold) hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink) disabled:opacity-50"
                :disabled="!traitInput.trim() || traits.length >= CHARACTER_LIMITS.maxTraits"
                @click="commitTraitInput"
              >
                <Plus :size="13" />
                <span>Inscribe</span>
              </button>
            </div>
            <p v-if="fieldErrors.traits" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.traits }}</p>

            <!-- Preset hallmarks -->
            <div class="mt-2.5">
              <p class="mb-1.5 font-serif text-[11.5px] italic text-(--p-ink-muted)">
                Common hallmarks (touch to inscribe):
              </p>
              <div class="flex flex-wrap gap-1.5">
                <button
                  v-for="preset in PRESET_TRAITS"
                  :key="preset"
                  type="button"
                  class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 font-serif text-xs transition-colors disabled:opacity-45"
                  :class="
                    hasTrait(preset)
                      ? 'border-(--p-gold)/55 bg-(--p-gold-soft) font-medium text-(--p-gold)'
                      : 'border-(--p-border-soft) bg-(--p-btn-bg) text-(--p-ink-soft) hover:border-(--p-gold)/65 hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink)'
                  "
                  :aria-pressed="hasTrait(preset)"
                  :disabled="!hasTrait(preset) && traits.length >= CHARACTER_LIMITS.maxTraits"
                  @click="togglePresetTrait(preset)"
                >
                  <Check v-if="hasTrait(preset)" :size="12" />
                  <Plus v-else :size="12" />
                  <span>{{ preset }}</span>
                </button>
              </div>
            </div>
          </div>

          <!-- Cadence & Tongue -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-style" class="font-display text-[11px] font-bold tracking-[0.12em] text-(--p-ink-soft) uppercase">
                Cadence &amp; Tongue <span class="font-serif text-[11px] font-normal italic tracking-normal text-(--p-ink-muted) normal-case">(optional)</span>
              </label>
              <span class="font-serif text-[11px] italic" :class="counterClass(styleWords, CHARACTER_LIMITS.speechStyleWords)">
                {{ styleWords }} / {{ CHARACTER_LIMITS.speechStyleWords }} words
              </span>
            </div>
            <input
              id="char-style"
              v-model="form.speech_style"
              type="text"
              autocomplete="off"
              :maxlength="CHARACTER_LIMITS.speechStyleChars"
              placeholder="Courtly, archaic, sharp-tongued, or left unadorned…"
              class="grimoire-parchment-input mt-1.5 w-full rounded-lg px-3.5 py-2.5 font-serif text-sm"
              :class="fieldErrors.speech_style || styleWords > CHARACTER_LIMITS.speechStyleWords ? 'border-(--p-crimson)!' : ''"
              @input="fieldErrors.speech_style = ''"
            />
            <p v-if="fieldErrors.speech_style" class="mt-1 font-serif text-xs italic text-(--p-crimson)">{{ fieldErrors.speech_style }}</p>
          </div>
        </form>

        <!-- Gilded Seal Footer -->
        <div class="relative z-10 flex items-center justify-end gap-2.5 border-t border-(--p-border-soft) bg-(--p-footer) px-6 py-4">
          <button
            type="button"
            class="min-h-[40px] rounded-lg border border-(--p-border) bg-(--p-btn-bg) px-4 py-2 font-display text-[11px] font-bold tracking-[0.11em] text-(--p-ink-soft) uppercase transition-colors hover:border-(--p-gold) hover:bg-(--p-btn-bg-hover) hover:text-(--p-ink) disabled:opacity-50"
            :disabled="isBusy"
            @click="emit('close')"
          >
            Lay Down the Quill
          </button>
          <button
            type="submit"
            form="create-character-form"
            class="grimoire-gold-btn group inline-flex min-h-[40px] items-center justify-center gap-2 px-5 py-2 font-display text-[11px] font-bold tracking-[0.12em] uppercase disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="isBusy || hasWordOverflow"
          >
            <Loader2 v-if="isBusy" :size="15" class="animate-spin" />
            <GrimoireIcon v-else name="summon" :size="17" />
            <span>{{ isBusy ? 'Weaving the Seal…' : 'Inscribe & Summon' }}</span>
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { AlertCircle, Check, Loader2, Plus, X } from '@lucide/vue'
import { CHARACTER_LIMITS, PRESET_TRAITS, countWords } from '@/api/format'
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
  if (current > max) return 'text-danger font-medium'
  if (current >= Math.floor(max * 0.85)) return 'text-warn'
  return 'text-fg-muted'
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
    if (!isOpen) return
    resetForm()
    await nextTick()
    nameInput.value?.focus()
  },
)

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.open && !props.submitting) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', handleKeydown))

function hasTrait(label: string): boolean {
  const target = label.toLowerCase()
  return traits.value.some((item) => item.toLowerCase() === target)
}

function addTraitValue(raw: string): boolean {
  const cleaned = raw.trim().slice(0, CHARACTER_LIMITS.traitChars)
  if (!cleaned) return false
  if (hasTrait(cleaned)) return false
  if (traits.value.length >= CHARACTER_LIMITS.maxTraits) {
    fieldErrors.traits = `Maximum ${CHARACTER_LIMITS.maxTraits} traits allowed.`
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
  if (props.submitting) return
  commitTraitInput()

  const name = form.name.trim()
  const persona = form.persona.trim()
  const background = form.background.trim()
  const greeting = form.greeting.trim()
  const speechStyle = form.speech_style.trim()

  fieldErrors.name = !name
    ? 'Name is required.'
    : name.length > CHARACTER_LIMITS.nameChars
      ? `Max ${CHARACTER_LIMITS.nameChars} characters.`
      : ''

  fieldErrors.persona = !persona
    ? 'Persona is required.'
    : personaWords.value > CHARACTER_LIMITS.personaWords
      ? `Keep persona within ${CHARACTER_LIMITS.personaWords} words.`
      : ''

  fieldErrors.background = !background
    ? 'Background is required.'
    : backgroundWords.value > CHARACTER_LIMITS.backgroundWords
      ? `Keep background within ${CHARACTER_LIMITS.backgroundWords} words.`
      : ''

  fieldErrors.greeting = !greeting
    ? 'Opening greeting is required.'
    : greetingWords.value > CHARACTER_LIMITS.greetingWords
      ? `Keep greeting within ${CHARACTER_LIMITS.greetingWords} words.`
      : ''

  fieldErrors.speech_style =
    styleWords.value > CHARACTER_LIMITS.speechStyleWords
      ? `Keep speech style within ${CHARACTER_LIMITS.speechStyleWords} words.`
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

  emit('submit', payload)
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
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-xs"
      @click.self="!submitting && emit('close')"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="create-character-title"
        class="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl"
      >
        <!-- Header -->
        <div class="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <h2 id="create-character-title" class="font-serif text-lg font-semibold text-fg-primary">
              Create Character
            </h2>
            <p class="mt-0.5 text-xs text-fg-muted">
              A unique slug will be generated automatically.
            </p>
          </div>
          <button
            type="button"
            class="inline-flex h-9 w-9 items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-elevated hover:text-fg-primary disabled:opacity-50"
            :disabled="submitting"
            aria-label="Close create character dialog"
            @click="emit('close')"
          >
            <X :size="18" />
          </button>
        </div>

        <!-- Form body -->
        <form id="create-character-form" class="flex-1 space-y-4 overflow-y-auto px-5 py-4" @submit.prevent="handleSubmit">
          <div
            v-if="serverError"
            role="alert"
            class="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger-subtle px-3.5 py-2.5 text-xs text-danger"
          >
            <AlertCircle :size="15" class="shrink-0" />
            <span>{{ serverError }}</span>
          </div>

          <!-- Name -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-name" class="text-xs font-medium text-fg-secondary">
                Name <span class="text-danger">*</span>
              </label>
              <span class="text-[11px]" :class="counterClass(form.name.trim().length, CHARACTER_LIMITS.nameChars)">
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
              placeholder="e.g. Lin Ruyue"
              class="mt-1.5 w-full rounded-xl border bg-base px-3.5 py-2.5 text-sm text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none"
              :class="fieldErrors.name ? 'border-danger' : 'border-border'"
              @input="fieldErrors.name = ''"
            />
            <p v-if="fieldErrors.name" class="mt-1 text-xs text-danger">{{ fieldErrors.name }}</p>
          </div>

          <!-- Persona -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-persona" class="text-xs font-medium text-fg-secondary">
                Persona <span class="text-danger">*</span>
              </label>
              <span class="text-[11px]" :class="counterClass(personaWords, CHARACTER_LIMITS.personaWords)">
                {{ personaWords }} / {{ CHARACTER_LIMITS.personaWords }} words
              </span>
            </div>
            <textarea
              id="char-persona"
              v-model="form.persona"
              rows="2"
              :maxlength="CHARACTER_LIMITS.personaChars"
              placeholder="Who the character is, their personality and role…"
              class="mt-1.5 w-full resize-y rounded-xl border bg-base px-3.5 py-2.5 text-sm leading-relaxed text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none"
              :class="fieldErrors.persona || personaWords > CHARACTER_LIMITS.personaWords ? 'border-danger' : 'border-border'"
              @input="fieldErrors.persona = ''"
            />
            <p v-if="fieldErrors.persona" class="mt-1 text-xs text-danger">{{ fieldErrors.persona }}</p>
          </div>

          <!-- Background -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-background" class="text-xs font-medium text-fg-secondary">
                Background <span class="text-danger">*</span>
              </label>
              <span class="text-[11px]" :class="counterClass(backgroundWords, CHARACTER_LIMITS.backgroundWords)">
                {{ backgroundWords }} / {{ CHARACTER_LIMITS.backgroundWords }} words
              </span>
            </div>
            <textarea
              id="char-background"
              v-model="form.background"
              rows="3"
              :maxlength="CHARACTER_LIMITS.backgroundChars"
              placeholder="Backstory, origins, relationships, and current quest…"
              class="mt-1.5 w-full resize-y rounded-xl border bg-base px-3.5 py-2.5 text-sm leading-relaxed text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none"
              :class="fieldErrors.background || backgroundWords > CHARACTER_LIMITS.backgroundWords ? 'border-danger' : 'border-border'"
              @input="fieldErrors.background = ''"
            />
            <p v-if="fieldErrors.background" class="mt-1 text-xs text-danger">{{ fieldErrors.background }}</p>
          </div>

          <!-- Greeting -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-greeting" class="text-xs font-medium text-fg-secondary">
                Opening Greeting <span class="text-danger">*</span>
              </label>
              <span class="text-[11px]" :class="counterClass(greetingWords, CHARACTER_LIMITS.greetingWords)">
                {{ greetingWords }} / {{ CHARACTER_LIMITS.greetingWords }} words
              </span>
            </div>
            <textarea
              id="char-greeting"
              v-model="form.greeting"
              rows="3"
              :maxlength="CHARACTER_LIMITS.greetingChars"
              placeholder='*She tilts her head with a warm smile.* "Welcome, traveler."'
              class="mt-1.5 w-full resize-y rounded-xl border bg-base px-3.5 py-2.5 font-serif text-sm leading-relaxed text-fg-primary placeholder:font-sans placeholder:text-fg-muted focus:border-accent focus:outline-none"
              :class="fieldErrors.greeting || greetingWords > CHARACTER_LIMITS.greetingWords ? 'border-danger' : 'border-border'"
              @input="fieldErrors.greeting = ''"
            />
            <p v-if="fieldErrors.greeting" class="mt-1 text-xs text-danger">{{ fieldErrors.greeting }}</p>
            <p v-else class="mt-1 text-[11px] text-fg-muted">
              Wrap actions in <code class="font-mono">*asterisks*</code> for italicized narration.
            </p>
          </div>

          <!-- Traits -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-traits" class="text-xs font-medium text-fg-secondary">
                Traits <span class="font-normal text-fg-muted">(optional)</span>
              </label>
              <span class="text-[11px]" :class="counterClass(traits.length, CHARACTER_LIMITS.maxTraits)">
                {{ traits.length }} / {{ CHARACTER_LIMITS.maxTraits }}
              </span>
            </div>

            <!-- Selected traits -->
            <div v-if="traits.length" class="mt-2 flex flex-wrap gap-1.5">
              <span
                v-for="(trait, index) in traits"
                :key="trait"
                class="inline-flex items-center gap-1 rounded-full border border-accent/35 bg-accent-subtle py-0.5 pl-2.5 pr-1.5 text-xs text-accent"
              >
                <span>{{ trait }}</span>
                <button
                  type="button"
                  class="inline-flex h-4 w-4 items-center justify-center rounded-full text-accent/80 hover:bg-surface hover:text-fg-primary"
                  :aria-label="`Remove trait ${trait}`"
                  @click="removeTrait(index)"
                >
                  <X :size="11" />
                </button>
              </span>
            </div>

            <!-- Custom trait input -->
            <div class="mt-2 flex gap-2">
              <input
                id="char-traits"
                v-model="traitInput"
                type="text"
                autocomplete="off"
                :maxlength="CHARACTER_LIMITS.traitChars"
                :disabled="traits.length >= CHARACTER_LIMITS.maxTraits"
                placeholder="Type a custom trait and press Enter or comma…"
                class="min-w-0 flex-1 rounded-xl border border-border bg-base px-3.5 py-2 text-sm text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none disabled:opacity-60"
                @keydown="onTraitKeydown"
              />
              <button
                type="button"
                class="inline-flex h-10 items-center gap-1 rounded-xl border border-border bg-elevated px-3 text-xs font-medium text-fg-secondary transition-colors hover:border-border-hover hover:text-fg-primary disabled:opacity-50"
                :disabled="!traitInput.trim() || traits.length >= CHARACTER_LIMITS.maxTraits"
                @click="commitTraitInput"
              >
                <Plus :size="14" />
                <span>Add</span>
              </button>
            </div>
            <p v-if="fieldErrors.traits" class="mt-1 text-xs text-danger">{{ fieldErrors.traits }}</p>

            <!-- Preset trait quick picks -->
            <div class="mt-2.5">
              <p class="mb-1.5 text-[11px] text-fg-muted">Suggested traits (click to add):</p>
              <div class="flex flex-wrap gap-1.5">
                <button
                  v-for="preset in PRESET_TRAITS"
                  :key="preset"
                  type="button"
                  class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition-colors disabled:opacity-45"
                  :class="
                    hasTrait(preset)
                      ? 'border-accent/40 bg-accent-subtle text-accent'
                      : 'border-border bg-base text-fg-secondary hover:border-border-hover hover:text-fg-primary'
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

          <!-- Speech style -->
          <div>
            <div class="flex items-center justify-between gap-2">
              <label for="char-style" class="text-xs font-medium text-fg-secondary">
                Speech Style <span class="font-normal text-fg-muted">(optional)</span>
              </label>
              <span class="text-[11px]" :class="counterClass(styleWords, CHARACTER_LIMITS.speechStyleWords)">
                {{ styleWords }} / {{ CHARACTER_LIMITS.speechStyleWords }} words
              </span>
            </div>
            <input
              id="char-style"
              v-model="form.speech_style"
              type="text"
              autocomplete="off"
              :maxlength="CHARACTER_LIMITS.speechStyleChars"
              placeholder='Defaults to "default" if left blank'
              class="mt-1.5 w-full rounded-xl border bg-base px-3.5 py-2.5 text-sm text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none"
              :class="fieldErrors.speech_style || styleWords > CHARACTER_LIMITS.speechStyleWords ? 'border-danger' : 'border-border'"
              @input="fieldErrors.speech_style = ''"
            />
            <p v-if="fieldErrors.speech_style" class="mt-1 text-xs text-danger">{{ fieldErrors.speech_style }}</p>
          </div>
        </form>

        <!-- Footer -->
        <div class="flex items-center justify-end gap-2.5 border-t border-border bg-elevated/40 px-5 py-3.5">
          <button
            type="button"
            class="min-h-[40px] rounded-xl border border-border bg-surface px-4 py-2 text-sm font-medium text-fg-secondary transition-colors hover:border-border-hover hover:text-fg-primary disabled:opacity-50"
            :disabled="submitting"
            @click="emit('close')"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="create-character-form"
            class="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-accent px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="submitting || hasWordOverflow"
          >
            <Loader2 v-if="submitting" :size="16" class="animate-spin" />
            <span>{{ submitting ? 'Creating…' : 'Create Character' }}</span>
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

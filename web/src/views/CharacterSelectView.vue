<script setup lang="ts">
import { computed, ref } from 'vue'
import { AlertCircle, Loader2, Menu, RefreshCw, UserPlus } from '@lucide/vue'
import CharacterCard from '@/components/CharacterCard.vue'
import CreateCharacterModal from '@/components/CreateCharacterModal.vue'
import DeleteCharacterModal from '@/components/DeleteCharacterModal.vue'
import type {
  CharacterDetail,
  CharacterSummary,
  CreateCharacterRequest,
  ThreadResponse,
} from '@/api/types'

const props = defineProps<{
  characters: CharacterSummary[]
  characterDetails: Record<string, CharacterDetail>
  threads: ThreadResponse[]
  loading: boolean
  busy: boolean
  creatingCharacter: boolean
  deletingCharacterSlug: string | null
  error: string | null
  onCreateCharacter: (
    payload: CreateCharacterRequest,
  ) => Promise<{ ok: true; character: CharacterDetail } | { ok: false; error: string }>
  onDeleteCharacter: (slug: string) => Promise<{ ok: true } | { ok: false; error: string }>
}>()

const emit = defineEmits<{
  start: [slug: string]
  resume: [threadId: string]
  loadDetail: [slug: string]
  retry: []
  openSidebar: []
}>()

const createModalOpen = ref(false)
const createError = ref<string | null>(null)
const pendingDelete = ref<CharacterSummary | null>(null)
const deleteError = ref<string | null>(null)

const latestThreadBySlug = computed(() => {
  const map: Record<string, ThreadResponse> = {}
  for (const thread of props.threads) {
    if (!map[thread.character_slug]) {
      map[thread.character_slug] = thread
    }
  }
  return map
})

const pendingDeleteThreadCount = computed(() => {
  if (!pendingDelete.value) return 0
  return props.threads.filter((t) => t.character_slug === pendingDelete.value?.slug).length
})

function openCreateModal() {
  createError.value = null
  createModalOpen.value = true
}

function closeCreateModal() {
  createModalOpen.value = false
  createError.value = null
}

async function handleCreateSubmit(payload: CreateCharacterRequest) {
  createError.value = null
  const result = await props.onCreateCharacter(payload)
  if (result.ok) {
    createModalOpen.value = false
  } else {
    createError.value = result.error
  }
}

function openDeleteModal(character: CharacterSummary) {
  deleteError.value = null
  pendingDelete.value = character
}

function closeDeleteModal() {
  pendingDelete.value = null
  deleteError.value = null
}

async function handleDeleteConfirm(slug: string) {
  deleteError.value = null
  const result = await props.onDeleteCharacter(slug)
  if (result.ok) {
    pendingDelete.value = null
  } else {
    deleteError.value = result.error
  }
}
</script>

<template>
  <main class="flex min-w-0 flex-1 flex-col overflow-y-auto">
    <!-- Mobile top bar -->
    <header class="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-base/90 px-4 py-3 backdrop-blur lg:hidden">
      <div class="flex items-center gap-3">
        <button
          type="button"
          class="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-surface text-fg-primary"
          aria-label="Open conversations sidebar"
          @click="emit('openSidebar')"
        >
          <Menu :size="18" />
        </button>
        <h1 class="font-serif text-base font-semibold text-fg-primary">Choose a Character</h1>
      </div>

      <button
        type="button"
        class="inline-flex h-10 items-center gap-1.5 rounded-xl bg-accent px-3 text-xs font-medium text-on-accent transition-colors hover:bg-accent-hover"
        @click="openCreateModal"
      >
        <UserPlus :size="15" />
        <span>New</span>
      </button>
    </header>

    <div class="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6 lg:px-10 lg:py-12">
      <div class="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p class="text-xs font-semibold uppercase tracking-widest text-accent">Story Studio</p>
          <h1 class="mt-1.5 font-serif text-2xl font-semibold text-fg-primary sm:text-3xl">
            Who would you like to meet today?
          </h1>
          <p class="mt-2 max-w-2xl text-sm leading-relaxed text-fg-secondary">
            Select a character to open a new thread, or resume where your previous conversation left off.
          </p>
        </div>

        <button
          type="button"
          class="hidden min-h-[42px] shrink-0 items-center gap-2 rounded-xl bg-accent px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-hover lg:inline-flex"
          @click="openCreateModal"
        >
          <UserPlus :size="16" />
          <span>New Character</span>
        </button>
      </div>

      <!-- Error state -->
      <div
        v-if="error"
        role="alert"
        class="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-danger/30 bg-danger-subtle px-4 py-3 text-sm text-danger"
      >
        <div class="flex items-center gap-2.5">
          <AlertCircle :size="18" class="shrink-0" />
          <span>{{ error }}</span>
        </div>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-danger/30 px-3 py-1.5 text-xs font-medium hover:bg-danger/10"
          @click="emit('retry')"
        >
          <RefreshCw :size="14" />
          <span>Retry</span>
        </button>
      </div>

      <!-- Loading state -->
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2.5 rounded-2xl border border-border bg-surface py-16 text-sm text-fg-muted"
      >
        <Loader2 :size="18" class="animate-spin text-accent" />
        <span>Loading characters…</span>
      </div>

      <!-- Empty state -->
      <div
        v-else-if="characters.length === 0"
        class="flex flex-col items-center justify-center gap-4 rounded-2xl border border-dashed border-border bg-surface px-4 py-16 text-center text-sm text-fg-muted"
      >
        <p>No characters yet. Create one to start a new story.</p>
        <button
          type="button"
          class="inline-flex min-h-[40px] items-center gap-2 rounded-xl bg-accent px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-hover"
          @click="openCreateModal"
        >
          <UserPlus :size="16" />
          <span>New Character</span>
        </button>
      </div>

      <!-- Character grid -->
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <CharacterCard
          v-for="character in characters"
          :key="character.slug"
          :character="character"
          :detail="characterDetails[character.slug]"
          :latest-thread="latestThreadBySlug[character.slug]"
          :busy="busy"
          :deleting="deletingCharacterSlug === character.slug"
          @start="emit('start', $event)"
          @resume="emit('resume', $event)"
          @load-detail="emit('loadDetail', $event)"
          @request-delete="openDeleteModal"
        />
      </div>
    </div>

    <CreateCharacterModal
      :open="createModalOpen"
      :submitting="creatingCharacter"
      :server-error="createError"
      @close="closeCreateModal"
      @submit="handleCreateSubmit"
    />

    <DeleteCharacterModal
      :character="pendingDelete"
      :thread-count="pendingDeleteThreadCount"
      :deleting="pendingDelete !== null && deletingCharacterSlug === pendingDelete.slug"
      :error="deleteError"
      @close="closeDeleteModal"
      @confirm="handleDeleteConfirm"
    />
  </main>
</template>

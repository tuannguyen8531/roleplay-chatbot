<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { type ArcanaSymbol, getCharacterArcana } from '@/api/arcana'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import CreateCharacterModal from '@/components/CreateCharacterModal.vue'
import DeleteCharacterModal from '@/components/DeleteCharacterModal.vue'
import GrimoireEmblem from '@/components/GrimoireEmblem.vue'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import GrimoireIntroSplash from '@/components/GrimoireIntroSplash.vue'
import ThreadSidebar from '@/components/ThreadSidebar.vue'
import { useChat } from '@/composables/useChat'
import type { CharacterSummary, CreateCharacterRequest } from '@/api/types'
import CharacterSelectView from '@/views/CharacterSelectView.vue'
import ChatView from '@/views/ChatView.vue'

const chat = useChat()
const theme = ref<'dark' | 'light'>('dark')
const chroniclesOpen = ref(false)

const createModalOpen = ref(false)
const createError = ref<string | null>(null)
const pendingDelete = ref<CharacterSummary | null>(null)
const deleteError = ref<string | null>(null)
const selectViewRef = ref<InstanceType<typeof CharacterSelectView> | null>(null)
const chatViewRef = ref<InstanceType<typeof ChatView> | null>(null)
const showIntroSplash = ref(true)
let introTimer: number | null = null

function dismissIntroSplash() {
  if (introTimer !== null) {
    window.clearTimeout(introTimer)
    introTimer = null
  }
  showIntroSplash.value = false
}

interface PortalBurst {
  id: number
  symbol: ArcanaSymbol
  color: string
  direction: 'enter' | 'exit'
}

const portalBurst = ref<PortalBurst | null>(null)
let portalSeq = 0
let portalTimer: number | null = null
let lastActiveSlug = 'astralis'

function triggerPortal(slug: string, direction: 'enter' | 'exit') {
  const arcana = getCharacterArcana(slug)
  if (portalTimer !== null) {
    window.clearTimeout(portalTimer)
  }
  portalSeq += 1
  portalBurst.value = {
    id: portalSeq,
    symbol: arcana.symbol,
    color: arcana.color,
    direction,
  }
  portalTimer = window.setTimeout(() => {
    portalBurst.value = null
    portalTimer = null
  }, 1530)
}

watch(
  () => chat.activeThread.value,
  (nextThread, prevThread) => {
    const nextId = nextThread?.thread_id ?? null
    const prevId = prevThread?.thread_id ?? null
    if (nextId === prevId) return
    if (nextThread) {
      lastActiveSlug = nextThread.character_slug
      triggerPortal(nextThread.character_slug, 'enter')
    } else if (prevThread) {
      triggerPortal(prevThread.character_slug || lastActiveSlug, 'exit')
    }
  },
)

const pendingDeleteThreadCount = computed(() => {
  if (!pendingDelete.value) return 0
  return chat.threads.value.filter((t) => t.character_slug === pendingDelete.value?.slug).length
})

function applyTheme(next: 'dark' | 'light') {
  theme.value = next
  document.documentElement.dataset.theme = next
  localStorage.setItem('roleplay-theme', next)
}

interface ThemeBurst {
  id: number
  target: 'dark' | 'light'
}

const themeBurst = ref<ThemeBurst | null>(null)
let themeBurstSeq = 0
let themeBurstTimer: number | null = null

function triggerThemeBurst(target: 'dark' | 'light') {
  if (themeBurstTimer !== null) {
    window.clearTimeout(themeBurstTimer)
  }
  themeBurstSeq += 1
  themeBurst.value = { id: themeBurstSeq, target }
  themeBurstTimer = window.setTimeout(() => {
    themeBurst.value = null
    themeBurstTimer = null
  }, 840)
}

function toggleTheme(event?: MouseEvent) {
  const next: 'dark' | 'light' = theme.value === 'dark' ? 'light' : 'dark'
  triggerThemeBurst(next)

  const prefersReduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const startTransition = (
    document as Document & {
      startViewTransition?: (cb: () => void) => { ready: Promise<void> }
    }
  ).startViewTransition

  if (!startTransition || prefersReduced) {
    applyTheme(next)
    return
  }

  const targetEl = event?.currentTarget as HTMLElement | null
  const rect = targetEl?.getBoundingClientRect()
  const x = rect ? rect.left + rect.width / 2 : window.innerWidth - 36
  const y = rect ? rect.top + rect.height / 2 : 36
  const endRadius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y),
  )

  const transition = startTransition.call(document, () => {
    applyTheme(next)
  })

  transition.ready.then(() => {
    document.documentElement.animate(
      {
        clipPath: [
          `circle(0px at ${x}px ${y}px)`,
          `circle(${endRadius}px at ${x}px ${y}px)`,
        ],
      },
      {
        duration: 760,
        easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
        pseudoElement: '::view-transition-new(root)',
      },
    )
  }).catch(() => {
    // Fallback gracefully if view transition is interrupted
  })
}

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
  const result = await chat.createCharacter(payload)
  if (result.ok) {
    createModalOpen.value = false
    chat.showCharacters()
    selectViewRef.value?.selectFeaturedSlug(result.character.slug)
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
  const result = await chat.deleteCharacter(slug)
  if (result.ok) {
    pendingDelete.value = null
  } else {
    deleteError.value = result.error
  }
}

async function handleSendMessage(text: string) {
  const threadId = chat.activeThread.value?.thread_id
  const ok = await chat.sendMessage(text)
  if (!ok && threadId) {
    chatViewRef.value?.restoreDraft(threadId, text)
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && chroniclesOpen.value) {
    chroniclesOpen.value = false
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  const saved = localStorage.getItem('roleplay-theme')
  if (saved === 'light' || saved === 'dark') {
    applyTheme(saved)
  }
  introTimer = window.setTimeout(() => {
    introTimer = null
    showIntroSplash.value = false
  }, 2200)
  void chat.init()
})

onBeforeUnmount(() => {
  if (portalTimer !== null) {
    window.clearTimeout(portalTimer)
  }
  if (introTimer !== null) {
    window.clearTimeout(introTimer)
  }
  if (themeBurstTimer !== null) {
    window.clearTimeout(themeBurstTimer)
  }
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="text-fg-primary" :class="chat.activeThread.value ? 'h-dvh overflow-hidden' : 'min-h-screen'">
    <div
      class="mx-auto flex w-full max-w-[1720px] flex-col px-4 pt-4 sm:px-6 lg:px-8"
      :class="chat.activeThread.value ? 'h-full overflow-hidden pb-4' : 'min-h-screen pb-8'"
    >
      <!-- Blended Grimoire Masthead -->
      <header class="grimoire-hairline mb-5 flex shrink-0 items-center justify-between gap-3 pb-4">
        <button
          type="button"
          class="inline-flex items-center gap-3 text-left transition-opacity hover:opacity-90"
          @click="chat.showCharacters()"
        >
          <GrimoireEmblem :size="28" spin-ring class="text-accent" />
          <span class="font-display text-lg font-extrabold tracking-[0.18em] text-fg-primary">
            GRIMOIRE
          </span>
          <span class="hidden border-l border-border-soft pl-3 font-serif text-xs italic text-fg-muted md:inline">
            Where every voice remembers
          </span>
        </button>

        <div class="flex items-center gap-2 sm:gap-2.5">
          <button
            type="button"
            class="inline-flex h-9 items-center gap-2 rounded-full border border-border-soft px-3.5 text-xs font-semibold text-fg-secondary transition-colors hover:border-accent hover:bg-accent-subtle hover:text-fg-primary"
            :class="chat.activeThread.value ? 'inline-flex' : 'inline-flex xl:hidden'"
            @click="chroniclesOpen = true"
          >
            <GrimoireIcon name="chronicles" :size="15" class="text-accent" />
            <span>Chronicles</span>
            <span class="rounded-full bg-accent-subtle px-2 py-0.5 text-[11px] font-bold text-accent">
              {{ chat.threads.value.length }}
            </span>
          </button>

          <button
            type="button"
            class="group inline-flex h-9 items-center gap-1.5 rounded-full border border-accent bg-accent-subtle px-3.5 font-display text-[11px] font-bold tracking-[0.08em] text-accent uppercase transition-colors hover:bg-accent hover:text-on-accent sm:px-4"
            @click="openCreateModal"
          >
            <GrimoireIcon name="summon" :size="18" />
            <span class="hidden sm:inline">Summon Companion</span>
            <span class="sm:hidden">Summon</span>
          </button>

          <button
            type="button"
            class="group inline-flex h-9 w-9 items-center justify-center rounded-full border border-border-soft text-accent transition-all duration-200 hover:rotate-12 hover:border-accent hover:bg-accent-subtle"
            :aria-label="theme === 'dark' ? 'Switch to daylight parchment theme' : 'Switch to astral night theme'"
            @click="toggleTheme($event)"
          >
            <GrimoireIcon v-if="theme === 'dark'" name="sun" :size="17" />
            <GrimoireIcon v-else name="moon" :size="17" />
          </button>
        </div>
      </header>

      <!-- Active View with Arcane Portal Transition -->
      <Transition name="grimoire-portal" mode="out-in">
        <ChatView
          v-if="chat.activeThread.value"
          ref="chatViewRef"
          :key="`chat-${chat.activeThread.value.thread_id}`"
          :thread="chat.activeThread.value"
          :character="chat.activeCharacter.value"
          :messages="chat.messages.value"
          :streaming-reply="chat.streamingReply.value"
          :loading="chat.loadingThread.value"
          :sending="chat.sending.value"
          :creating="chat.creatingThread.value"
          :error="chat.error.value"
          @send="handleSendMessage"
          @new-thread="chat.startThread"
          @back="chat.showCharacters"
          @clear-error="chat.clearError"
        />

        <CharacterSelectView
          v-else
          key="companion-hall"
          ref="selectViewRef"
          :characters="chat.characters.value"
          :character-details="chat.characterDetails"
          :threads="chat.threads.value"
          :health="chat.health.value"
          :loading="chat.loadingInit.value"
          :busy="chat.creatingThread.value || chat.loadingThread.value"
          :deleting-character-slug="chat.deletingCharacterSlug.value"
          :deleting-thread-id="chat.deletingThreadId.value"
          :error="chat.error.value"
          @start="chat.startThread"
          @resume="chat.selectThread"
          @delete-thread="chat.deleteThread"
          @load-detail="chat.ensureCharacterDetail"
          @open-create="openCreateModal"
          @request-delete-character="openDeleteModal"
          @retry="chat.init"
        />
      </Transition>
    </div>

    <!-- Non-blocking Arcane Portal Sigil Flash Overlay -->
    <div
      v-if="portalBurst"
      :key="portalBurst.id"
      class="pointer-events-none fixed inset-0 z-40 flex items-center justify-center overflow-hidden"
      :style="{ '--portal-color': portalBurst.color, color: portalBurst.color }"
      aria-hidden="true"
    >
      <div class="grimoire-portal-veil absolute inset-0" />
      <div class="grimoire-portal-wave absolute h-72 w-72 rounded-full" />
      <div
        :class="
          portalBurst.direction === 'enter'
            ? 'grimoire-portal-sigil-enter'
            : 'grimoire-portal-sigil-exit'
        "
      >
        <ArcanaSigil :symbol="portalBurst.symbol" :size="320" />
      </div>
    </div>

    <!-- Non-blocking Celestial Dawn / Astral Night Theme Switch Sigil -->
    <div
      v-if="themeBurst"
      :key="themeBurst.id"
      class="pointer-events-none fixed inset-0 z-50 flex items-center justify-center overflow-hidden"
      :style="{ color: themeBurst.target === 'light' ? '#8c5a14' : '#e6b85c' }"
      aria-hidden="true"
    >
      <div class="grimoire-theme-ring absolute h-56 w-56 rounded-full" />
      <div class="grimoire-theme-sigil">
        <ArcanaSigil :symbol="themeBurst.target === 'light' ? 'solstice' : 'watchtower'" :size="260" />
      </div>
    </div>

    <!-- First-load 12-Arcana Grand Ritual Circle Splash -->
    <GrimoireIntroSplash :visible="showIntroSplash" @dismiss="dismissIntroSplash" />

    <!-- Slide-over Chronicles Drawer -->
    <Transition
      enter-active-class="transition-opacity duration-200 ease-out"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="transition-opacity duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="chroniclesOpen"
        class="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs"
        aria-hidden="true"
        @click="chroniclesOpen = false"
      />
    </Transition>

    <Transition
      enter-active-class="transition-transform duration-250 ease-[cubic-bezier(0.16,1,0.3,1)]"
      enter-from-class="-translate-x-full"
      enter-to-class="translate-x-0"
      leave-active-class="transition-transform duration-180 ease-in"
      leave-from-class="translate-x-0"
      leave-to-class="-translate-x-full"
    >
      <div v-if="chroniclesOpen" class="fixed inset-y-0 left-0 z-50">
        <ThreadSidebar
          :threads="chat.threads.value"
          :active-thread-id="chat.activeThread.value?.thread_id ?? null"
          :deleting-thread-id="chat.deletingThreadId.value"
          :health="chat.health.value"
          :loading="chat.loadingInit.value"
          @select-thread="chat.selectThread"
          @delete-thread="chat.deleteThread"
          @show-characters="chat.showCharacters"
          @close="chroniclesOpen = false"
        />
      </div>
    </Transition>

    <!-- Modals -->
    <CreateCharacterModal
      :open="createModalOpen"
      :submitting="chat.creatingCharacter.value"
      :server-error="createError"
      @close="closeCreateModal"
      @submit="handleCreateSubmit"
    />

    <DeleteCharacterModal
      :character="pendingDelete"
      :thread-count="pendingDeleteThreadCount"
      :deleting="pendingDelete !== null && chat.deletingCharacterSlug.value === pendingDelete.slug"
      :error="deleteError"
      @close="closeDeleteModal"
      @confirm="handleDeleteConfirm"
    />
  </div>
</template>

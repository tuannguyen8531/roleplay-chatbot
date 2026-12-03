import { computed, reactive, ref } from 'vue'
import { syncArcanaRegistry } from '@/api/arcana'
import { ApiError, api } from '@/api/client'
import type {
  CharacterDetail,
  CharacterSummary,
  ChatMessage,
  CreateCharacterRequest,
  HealthResponse,
  ThreadResponse,
} from '@/api/types'

function readError(err: unknown): string {
  if (err instanceof ApiError) return err.message
  if (err instanceof Error) return err.message
  return 'Something went wrong. Please try again.'
}

function syncUrlThread(threadId: string | null) {
  const url = new URL(window.location.href)
  if (threadId) {
    url.searchParams.set('thread', threadId)
  } else {
    url.searchParams.delete('thread')
  }
  window.history.replaceState({}, '', url)
}

export function useChat() {
  const health = ref<HealthResponse | null>(null)
  const characters = ref<CharacterSummary[]>([])
  const characterDetails = reactive<Record<string, CharacterDetail>>({})
  const threads = ref<ThreadResponse[]>([])

  const activeThread = ref<ThreadResponse | null>(null)
  const messages = ref<ChatMessage[]>([])
  const pendingReply = ref<{ threadId: string; text: string } | null>(null)
  const streamingReply = computed(() =>
    pendingReply.value?.threadId === activeThread.value?.thread_id ? pendingReply.value?.text ?? '' : '',
  )

  const loadingInit = ref(false)
  const loadingThread = ref(false)
  const creatingThread = ref(false)
  const creatingCharacter = ref(false)
  const deletingCharacterSlug = ref<string | null>(null)
  const sending = ref(false)
  const deletingThreadId = ref<string | null>(null)
  const error = ref<string | null>(null)

  const activeCharacter = computed<CharacterDetail | null>(() => {
    if (!activeThread.value) return null
    return characterDetails[activeThread.value.character_slug] ?? null
  })

  async function ensureCharacterDetail(slug: string): Promise<CharacterDetail | null> {
    if (characterDetails[slug]) return characterDetails[slug]
    try {
      const detail = await api.getCharacter(slug)
      characterDetails[slug] = detail
      return detail
    } catch {
      return null
    }
  }

  async function refreshThreads() {
    threads.value = await api.getThreads()
  }

  async function init() {
    loadingInit.value = true
    error.value = null
    try {
      const [healthRes, charsRes, threadsRes] = await Promise.all([
        api.getHealth().catch(() => null),
        api.getCharacters(),
        api.getThreads(),
      ])
      health.value = healthRes
      characters.value = charsRes
      threads.value = threadsRes
      syncArcanaRegistry([
        ...charsRes.map((c) => c.slug),
        ...threadsRes.map((t) => t.character_slug),
      ])
      void Promise.all(charsRes.map((c) => ensureCharacterDetail(c.slug)))

      const initialThreadId = new URLSearchParams(window.location.search).get('thread')
      if (initialThreadId && threadsRes.some((t) => t.thread_id === initialThreadId)) {
        await selectThread(initialThreadId)
      }
    } catch (err) {
      error.value = readError(err)
    } finally {
      loadingInit.value = false
    }
  }

  async function selectThread(threadId: string) {
    loadingThread.value = true
    error.value = null
    try {
      const [threadRes, msgsRes] = await Promise.all([
        api.getThread(threadId),
        api.getMessages(threadId),
      ])
      activeThread.value = threadRes
      messages.value = msgsRes
      syncUrlThread(threadId)
      void ensureCharacterDetail(threadRes.character_slug)
    } catch (err) {
      error.value = readError(err)
    } finally {
      loadingThread.value = false
    }
  }

  async function startThread(characterSlug: string) {
    creatingThread.value = true
    error.value = null
    try {
      const created = await api.createThread(characterSlug)
      activeThread.value = created
      messages.value = []
      threads.value = [created, ...threads.value.filter((t) => t.thread_id !== created.thread_id)]
      syncUrlThread(created.thread_id)
      void ensureCharacterDetail(characterSlug)
    } catch (err) {
      error.value = readError(err)
    } finally {
      creatingThread.value = false
    }
  }

  async function sendMessage(text: string): Promise<boolean> {
    const trimmed = text.trim()
    if (!trimmed || !activeThread.value || sending.value) return false

    const threadId = activeThread.value.thread_id
    sending.value = true
    error.value = null

    const optimistic: ChatMessage = { role: 'human', content: trimmed }
    messages.value = [...messages.value, optimistic]
    const optimisticMessages = messages.value
    pendingReply.value = { threadId, text: '' }

    try {
      const res = await api.sendMessage(threadId, trimmed, (delta) => {
        if (pendingReply.value) pendingReply.value.text += delta
      })

      const now = new Date().toISOString()
      if (activeThread.value?.thread_id === threadId) {
        if (messages.value === optimisticMessages) {
          messages.value = [...messages.value, { role: 'assistant', content: res.response }]
        } else {
          const saved = await api.getMessages(threadId)
          if (activeThread.value?.thread_id === threadId) messages.value = saved
        }
      }
      if (activeThread.value?.thread_id === threadId) {
        activeThread.value = {
          ...activeThread.value,
          turn_count: res.turn_count,
          message_count: messages.value.length,
          updated_at: now,
        }
      }

      // Refresh thread metadata in background so sidebar ordering & summary stay current.
      void refreshThreads().catch(() => {})
      return true
    } catch (err) {
      if (activeThread.value?.thread_id === threadId) {
        if (messages.value === optimisticMessages) messages.value = messages.value.slice(0, -1)
        error.value = readError(err)
      }
      return false
    } finally {
      pendingReply.value = null
      sending.value = false
    }
  }

  async function deleteThread(threadId: string) {
    deletingThreadId.value = threadId
    error.value = null
    try {
      await api.deleteThread(threadId)
      threads.value = threads.value.filter((t) => t.thread_id !== threadId)
      if (activeThread.value?.thread_id === threadId) {
        activeThread.value = null
        messages.value = []
        syncUrlThread(null)
      }
    } catch (err) {
      error.value = readError(err)
    } finally {
      deletingThreadId.value = null
    }
  }

  async function createCharacter(
    payload: CreateCharacterRequest,
  ): Promise<{ ok: true; character: CharacterDetail } | { ok: false; error: string }> {
    creatingCharacter.value = true
    try {
      const created = await api.createCharacter(payload)
      characterDetails[created.slug] = created
      const summary: CharacterSummary = {
        slug: created.slug,
        name: created.name,
        background: created.background,
      }
      characters.value = [summary, ...characters.value.filter((c) => c.slug !== created.slug)]
      syncArcanaRegistry(characters.value.map((c) => c.slug))
      return { ok: true, character: created }
    } catch (err) {
      return { ok: false, error: readError(err) }
    } finally {
      creatingCharacter.value = false
    }
  }

  async function deleteCharacter(
    slug: string,
  ): Promise<{ ok: true } | { ok: false; error: string }> {
    deletingCharacterSlug.value = slug
    error.value = null
    try {
      await api.deleteCharacter(slug)
      characters.value = characters.value.filter((c) => c.slug !== slug)
      delete characterDetails[slug]
      threads.value = threads.value.filter((t) => t.character_slug !== slug)
      if (activeThread.value?.character_slug === slug) {
        activeThread.value = null
        messages.value = []
        syncUrlThread(null)
      }
      void refreshThreads().catch(() => {})
      return { ok: true }
    } catch (err) {
      return { ok: false, error: readError(err) }
    } finally {
      deletingCharacterSlug.value = null
    }
  }

  function showCharacters() {
    activeThread.value = null
    messages.value = []
    error.value = null
    syncUrlThread(null)
  }

  function clearError() {
    error.value = null
  }

  return {
    health,
    characters,
    characterDetails,
    threads,
    activeThread,
    activeCharacter,
    messages,
    streamingReply,
    loadingInit,
    loadingThread,
    creatingThread,
    creatingCharacter,
    deletingCharacterSlug,
    sending,
    deletingThreadId,
    error,
    init,
    ensureCharacterDetail,
    createCharacter,
    deleteCharacter,
    selectThread,
    startThread,
    sendMessage,
    deleteThread,
    showCharacters,
    clearError,
  }
}

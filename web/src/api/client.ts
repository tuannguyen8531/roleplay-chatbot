import type {
  CharacterDetail,
  CharacterSummary,
  ChatMessage,
  DeleteThreadResponse,
  HealthResponse,
  SendMessageResponse,
  ThreadResponse,
} from './types'

const API_BASE = '/api'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  })

  if (!response.ok) {
    let detail = response.statusText || 'Request failed'
    try {
      const body = (await response.json()) as { detail?: string }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        detail = body.detail
      }
    } catch {
      // Fall back to HTTP status text when response is not JSON.
    }
    throw new ApiError(response.status, detail)
  }

  return (await response.json()) as T
}

export const api = {
  getHealth(): Promise<HealthResponse> {
    return request('/health')
  },

  getCharacters(): Promise<CharacterSummary[]> {
    return request('/characters')
  },

  getCharacter(slug: string): Promise<CharacterDetail> {
    return request(`/characters/${encodeURIComponent(slug)}`)
  },

  getThreads(characterSlug?: string, limit = 50): Promise<ThreadResponse[]> {
    const params = new URLSearchParams({ limit: String(limit) })
    if (characterSlug) params.set('character_slug', characterSlug)
    return request(`/threads?${params.toString()}`)
  },

  getThread(threadId: string): Promise<ThreadResponse> {
    return request(`/threads/${encodeURIComponent(threadId)}`)
  },

  createThread(characterSlug: string): Promise<ThreadResponse> {
    return request('/threads', {
      method: 'POST',
      body: JSON.stringify({ character_slug: characterSlug }),
    })
  },

  deleteThread(threadId: string): Promise<DeleteThreadResponse> {
    return request(`/threads/${encodeURIComponent(threadId)}`, {
      method: 'DELETE',
    })
  },

  getMessages(threadId: string): Promise<ChatMessage[]> {
    return request(`/threads/${encodeURIComponent(threadId)}/messages`)
  },

  sendMessage(threadId: string, message: string): Promise<SendMessageResponse> {
    return request(`/threads/${encodeURIComponent(threadId)}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    })
  },
}

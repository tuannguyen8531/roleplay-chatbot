import type {
  CharacterDetail,
  CharacterSummary,
  ChatMessage,
  CreateCharacterRequest,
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
      const body = (await response.json()) as {
        detail?: string | Array<{ loc?: unknown[]; msg?: string }>
      }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        detail = body.detail
      } else if (Array.isArray(body.detail) && body.detail.length > 0) {
        const first = body.detail[0]
        if (first?.msg) {
          const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1] ?? '') : ''
          detail = field ? `${field}: ${first.msg}` : first.msg
        }
      }
    } catch {
      // Fall back to HTTP status text when response is not JSON.
    }
    throw new ApiError(response.status, detail)
  }

  if (response.status === 204) {
    return undefined as T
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

  createCharacter(payload: CreateCharacterRequest): Promise<CharacterDetail> {
    return request('/characters', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  deleteCharacter(slug: string): Promise<void> {
    return request(`/characters/${encodeURIComponent(slug)}`, {
      method: 'DELETE',
    })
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

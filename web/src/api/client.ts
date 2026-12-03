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
const STREAM_MEDIA_TYPE = 'application/x-ndjson'

type ChatEvent =
  | { type: 'delta'; text: string }
  | { type: 'done'; result: SendMessageResponse }
  | { type: 'error'; message: string }

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function fetchResponse(path: string, init?: RequestInit): Promise<Response> {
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

  return response
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetchResponse(path, init)
  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}

async function readChatStream(response: Response, onDelta: (text: string) => void): Promise<SendMessageResponse> {
  if (!response.body) throw new Error('The reply stream is unavailable.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) throw new Error('The reply stream ended before completion.')
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line) as ChatEvent
        if (event.type === 'delta') onDelta(event.text)
        if (event.type === 'done') return event.result
        if (event.type === 'error') throw new Error(event.message)
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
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

  async sendMessage(threadId: string, message: string, onDelta?: (text: string) => void): Promise<SendMessageResponse> {
    const response = await fetchResponse(`/threads/${encodeURIComponent(threadId)}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message }),
      ...(onDelta ? { headers: { Accept: STREAM_MEDIA_TYPE } } : {}),
    })
    if (onDelta && response.headers.get('content-type')?.startsWith(STREAM_MEDIA_TYPE)) {
      return readChatStream(response, onDelta)
    }
    return response.json() as Promise<SendMessageResponse>
  },
}

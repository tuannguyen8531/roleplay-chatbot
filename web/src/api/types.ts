export interface HealthResponse {
  status: string
  mongo: string
  qdrant: string
  provider: string
}

export interface CharacterSummary {
  slug: string
  name: string
  background: string
}

export interface CharacterDetail extends CharacterSummary {
  persona: string
  greeting: string
  traits: string[]
  speech_style: string
}

export interface CreateCharacterRequest {
  name: string
  persona: string
  background: string
  greeting: string
  traits: string[]
  speech_style?: string
}

export interface ThreadResponse {
  thread_id: string
  character_slug: string
  character_name: string
  greeting?: string | null
  provider?: string | null
  model?: string | null
  turn_count: number
  message_count: number
  conversation_summary: string
  created_at?: string | null
  updated_at?: string | null
}

export interface ChatMessage {
  role: string
  content: string
}

export interface SendMessageResponse {
  thread_id: string
  character_slug: string
  character_name: string
  response: string
  turn_count: number
}

export interface DeleteThreadResponse {
  thread_id: string
  deleted: boolean
  mongo_records_deleted: number
  qdrant_deleted: boolean
}

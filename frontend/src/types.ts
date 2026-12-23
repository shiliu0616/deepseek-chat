export interface User {
  id: number
  email: string
  display_name: string
  created_at: string
}

export type ModelKey = 'flash' | 'v4pro'

export interface Conversation {
  id: number
  title: string
  last_model: ModelKey | null
  created_at: string
  updated_at: string
}

export interface Source {
  index: number
  title: string
  url: string
  snippet: string
}

export interface Usage {
  prompt_tokens: number
  completion_tokens: number
  reasoning_tokens: number
  total_tokens: number
}

export type MessageStatus = 'streaming' | 'completed' | 'stopped' | 'failed'

export interface ChatMessage {
  id: number
  conversation_id: number
  request_id: string
  role: 'user' | 'assistant'
  content: string
  reasoning_content: string | null
  status: MessageStatus
  model: ModelKey | null
  thinking_enabled: boolean
  web_search_enabled: boolean
  sources: Source[] | null
  usage: Usage | null
  finish_reason: string | null
  error_message: string | null
  created_at: string
  updated_at: string
}

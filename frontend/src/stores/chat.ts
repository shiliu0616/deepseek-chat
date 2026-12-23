import { create } from 'zustand'
import { ApiError, apiFetch } from '../lib/api'
import type { ChatMessage, Conversation, ModelKey } from '../types'

function sortConversations(list: Conversation[]): Conversation[] {
  return [...list].sort((a, b) => {
    const diff = new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    if (diff !== 0) return diff
    return b.id - a.id
  })
}

function replaceConversation(list: Conversation[], updated: Conversation): Conversation[] {
  return sortConversations(list.map((c) => (c.id === updated.id ? updated : c)))
}

interface StreamState {
  requestId: string
  assistantMessageId: number | null
  content: string
  reasoning: string
  sources: import('../types').Source[]
  searchStage: 'searching' | 'completed' | 'failed' | null
  searchQuery: string | null
  status: 'streaming' | 'completed' | 'stopped' | 'failed'
  error: string | null
}

export interface SendOptions {
  model: ModelKey
  thinking: boolean
  web_search: boolean
}

interface ChatState {
  conversations: Conversation[]
  nextCursor: string | null
  hasMoreConversations: boolean
  listLoading: boolean
  activeId: number | null
  messages: Record<number, ChatMessage[]>
  messageHasMore: Record<number, boolean>
  messageLoading: Record<number, boolean>
  streams: Record<number, StreamState>

  loadConversations: (reset?: boolean) => Promise<void>
  loadMoreConversations: () => Promise<void>
  createConversation: () => Promise<Conversation>
  addConversation: (conversation: Conversation) => void
  setActive: (id: number | null) => void
  loadMessages: (conversationId: number) => Promise<void>
  loadOlderMessages: (conversationId: number) => Promise<void>
  renameConversation: (id: number, title: string) => Promise<void>
  deleteConversation: (id: number) => Promise<void>
  reset: () => void
}

interface ConversationListResponse {
  items: Conversation[]
  next_cursor: string | null
  has_more: boolean
}

interface MessageListResponse {
  items: ChatMessage[]
  has_more: boolean
  next_before_id: number | null
}

const initialState = {
  conversations: [] as Conversation[],
  nextCursor: null as string | null,
  hasMoreConversations: false,
  listLoading: false,
  activeId: null as number | null,
  messages: {} as Record<number, ChatMessage[]>,
  messageHasMore: {} as Record<number, boolean>,
  messageLoading: {} as Record<number, boolean>,
  streams: {} as Record<number, StreamState>,
}

export const useChatStore = create<ChatState>((set, get) => ({
  ...initialState,

  loadConversations: async (reset = true) => {
    if (get().listLoading) return
    if (!reset && !get().hasMoreConversations) return
    set({ listLoading: true })
    try {
      const cursor = reset ? '' : `?cursor=${encodeURIComponent(get().nextCursor ?? '')}`
      const data = await apiFetch<ConversationListResponse>(`/conversations${cursor}`)
      set((state) => ({
        conversations: reset
          ? sortConversations(data.items)
          : sortConversations([...state.conversations, ...data.items]),
        nextCursor: data.next_cursor,
        hasMoreConversations: data.has_more,
        listLoading: false,
      }))
    } catch {
      set({ listLoading: false })
    }
  },

  loadMoreConversations: async () => {
    if (get().listLoading || !get().hasMoreConversations || !get().nextCursor) return
    set({ listLoading: true })
    try {
      const data = await apiFetch<ConversationListResponse>(
        `/conversations?cursor=${encodeURIComponent(get().nextCursor!)}`,
      )
      const existing = new Set(get().conversations.map((c) => c.id))
      set((state) => ({
        conversations: sortConversations([
          ...state.conversations,
          ...data.items.filter((c) => !existing.has(c.id)),
        ]),
        nextCursor: data.next_cursor,
        hasMoreConversations: data.has_more,
        listLoading: false,
      }))
    } catch {
      set({ listLoading: false })
    }
  },

  createConversation: async () => {
    const conversation = await apiFetch<Conversation>('/conversations', {
      method: 'POST',
      body: {},
    })
    set((state) => ({
      conversations: sortConversations([conversation, ...state.conversations]),
      activeId: conversation.id,
    }))
    return conversation
  },

  addConversation: (conversation) => {
    set((state) => {
      const exists = state.conversations.some((c) => c.id === conversation.id)
      return {
        conversations: exists
          ? replaceConversation(state.conversations, conversation)
          : sortConversations([conversation, ...state.conversations]),
      }
    })
  },

  setActive: (id) => set({ activeId: id }),

  loadMessages: async (conversationId) => {
    if (get().messageLoading[conversationId]) return
    if (get().messages[conversationId] && !get().streams[conversationId]) {
      // 已有缓存：刷新页面后会重新加载；流式进行中不覆盖
      return
    }
    set((state) => ({
      messageLoading: { ...state.messageLoading, [conversationId]: true },
    }))
    try {
      const data = await apiFetch<MessageListResponse>(
        `/conversations/${conversationId}/messages?limit=30`,
      )
      set((state) => ({
        messages: { ...state.messages, [conversationId]: data.items },
        messageHasMore: { ...state.messageHasMore, [conversationId]: data.has_more },
        messageLoading: { ...state.messageLoading, [conversationId]: false },
      }))
    } catch (err) {
      set((state) => ({
        messageLoading: { ...state.messageLoading, [conversationId]: false },
      }))
      if (err instanceof ApiError && err.status === 404) {
        set((state) => ({
          conversations: state.conversations.filter((c) => c.id !== conversationId),
          activeId: state.activeId === conversationId ? null : state.activeId,
        }))
      }
      throw err
    }
  },

  loadOlderMessages: async (conversationId) => {
    if (get().messageLoading[conversationId]) return
    if (!get().messageHasMore[conversationId]) return
    const current = get().messages[conversationId] ?? []
    if (current.length === 0) return
    set((state) => ({
      messageLoading: { ...state.messageLoading, [conversationId]: true },
    }))
    try {
      const data = await apiFetch<MessageListResponse>(
        `/conversations/${conversationId}/messages?limit=30&before_id=${current[0].id}`,
      )
      set((state) => ({
        messages: {
          ...state.messages,
          [conversationId]: [...data.items, ...(state.messages[conversationId] ?? [])],
        },
        messageHasMore: { ...state.messageHasMore, [conversationId]: data.has_more },
        messageLoading: { ...state.messageLoading, [conversationId]: false },
      }))
    } catch {
      set((state) => ({
        messageLoading: { ...state.messageLoading, [conversationId]: false },
      }))
    }
  },

  renameConversation: async (id, title) => {
    const previous = get().conversations
    const optimistic: Conversation[] = previous.map((c) =>
      c.id === id ? { ...c, title, updated_at: new Date().toISOString() } : c,
    )
    set({ conversations: sortConversations(optimistic) })
    try {
      const updated = await apiFetch<Conversation>(`/conversations/${id}`, {
        method: 'PATCH',
        body: { title },
      })
      set((state) => ({
        conversations: replaceConversation(state.conversations, updated),
      }))
    } catch (err) {
      set({ conversations: previous })
      throw err
    }
  },

  deleteConversation: async (id) => {
    const previous = get().conversations
    set((state) => ({
      conversations: state.conversations.filter((c) => c.id !== id),
      activeId: state.activeId === id ? null : state.activeId,
    }))
    try {
      await apiFetch<void>(`/conversations/${id}`, { method: 'DELETE' })
      set((state) => {
        const messages = { ...state.messages }
        const messageHasMore = { ...state.messageHasMore }
        const streams = { ...state.streams }
        delete messages[id]
        delete messageHasMore[id]
        delete streams[id]
        return { messages, messageHasMore, streams }
      })
    } catch (err) {
      set({ conversations: previous })
      throw err
    }
  },

  reset: () => set({ ...initialState }),
}))

import { create } from 'zustand'
import { ApiError, apiFetch } from '../lib/api'
import { streamChatRequest } from '../lib/sse'
import type { ChatMessage, Conversation, ModelKey, Source, Usage } from '../types'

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

function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `req-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export interface StreamState {
  requestId: string
  assistantMessageId: number | null
  content: string
  reasoning: string
  sources: Source[]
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

interface ActiveRequest {
  controller: AbortController
  pendingContent: string
  pendingReasoning: string
  rafId: number | null
  stopTimer: number | null
}

const activeRequests = new Map<number, ActiveRequest>()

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
  sendMessage: (
    conversationId: number | null,
    content: string,
    options: SendOptions,
  ) => Promise<number | null>
  stopStreaming: (conversationId: number) => Promise<void>
  retryAssistant: (conversationId: number, assistantMessageId: number) => Promise<void>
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

export const useChatStore = create<ChatState>((set, get) => {
  const flushPending = (conversationId: number) => {
    const req = activeRequests.get(conversationId)
    if (!req) return
    req.rafId = null
    const deltaContent = req.pendingContent
    const deltaReasoning = req.pendingReasoning
    if (!deltaContent && !deltaReasoning) return
    req.pendingContent = ''
    req.pendingReasoning = ''
    set((state) => {
      const stream = state.streams[conversationId]
      if (!stream) return state
      return {
        streams: {
          ...state.streams,
          [conversationId]: {
            ...stream,
            content: stream.content + deltaContent,
            reasoning: stream.reasoning + deltaReasoning,
          },
        },
      }
    })
  }

  const scheduleFlush = (conversationId: number) => {
    const req = activeRequests.get(conversationId)
    if (!req || req.rafId !== null) return
    req.rafId = window.requestAnimationFrame(() => flushPending(conversationId))
  }

  const finishStream = (
    conversationId: number,
    requestId: string,
    status: 'completed' | 'stopped' | 'failed',
    data: {
      assistantMessageId?: number
      usage?: Usage | null
      finishReason?: string | null
      errorMessage?: string | null
      model?: ModelKey
    } = {},
  ) => {
    const stream = get().streams[conversationId]
    if (!stream || stream.requestId !== requestId) return
    const req = activeRequests.get(conversationId)
    if (req?.rafId != null) {
      window.cancelAnimationFrame(req.rafId)
      req.rafId = null
    }
    const finalContent = stream.content + (req?.pendingContent ?? '')
    const finalReasoning = stream.reasoning + (req?.pendingReasoning ?? '')
    if (req) {
      req.pendingContent = ''
      req.pendingReasoning = ''
      if (req.stopTimer) {
        window.clearTimeout(req.stopTimer)
        req.stopTimer = null
      }
    }
    const now = new Date().toISOString()
    set((state) => {
      const list = state.messages[conversationId] ?? []
      const updatedList = list.map((m) => {
        if (!(m.role === 'assistant' && m.request_id === requestId)) return m
        return {
          ...m,
          id: data.assistantMessageId ?? stream.assistantMessageId ?? m.id,
          content: finalContent,
          reasoning_content: finalReasoning || null,
          status,
          sources: stream.sources.length > 0 ? stream.sources : null,
          usage: data.usage ?? null,
          finish_reason:
            data.finishReason ??
            (status === 'stopped' ? 'stopped' : status === 'failed' ? 'error' : 'stop'),
          error_message: data.errorMessage ?? null,
          updated_at: now,
        }
      })
      const streams = { ...state.streams }
      delete streams[conversationId]
      const conversations = sortConversations(
        state.conversations.map((c) =>
          c.id === conversationId
            ? { ...c, updated_at: now, last_model: data.model ?? c.last_model }
            : c,
        ),
      )
      return {
        messages: { ...state.messages, [conversationId]: updatedList },
        streams,
        conversations,
      }
    })
  }

  const executeStream = async (
    conversationId: number,
    requestId: string,
    content: string,
    options: SendOptions,
  ) => {
    const req = activeRequests.get(conversationId)
    if (!req) return
    let sawTerminal = false

    try {
      await streamChatRequest(
        conversationId,
        {
          content,
          model: options.model,
          thinking: options.thinking,
          web_search: options.web_search,
          client_request_id: requestId,
        },
        req.controller.signal,
        (event, data) => {
          const currentStream = get().streams[conversationId]
          if (!currentStream || currentStream.requestId !== requestId) return

          if (event === 'meta') {
            set((state) => {
              const stream = state.streams[conversationId]
              if (!stream) return state
              const list = (state.messages[conversationId] ?? []).map((m) => {
                if (m.request_id !== requestId) return m
                return {
                  ...m,
                  id: m.role === 'user' ? data.user_message_id : data.assistant_message_id,
                }
              })
              return {
                streams: {
                  ...state.streams,
                  [conversationId]: {
                    ...stream,
                    assistantMessageId: data.assistant_message_id,
                  },
                },
                messages: { ...state.messages, [conversationId]: list },
              }
            })
          } else if (event === 'title') {
            set((state) => ({
              conversations: sortConversations(
                state.conversations.map((c) =>
                  c.id === data.conversation_id
                    ? { ...c, title: data.title, updated_at: new Date().toISOString() }
                    : c,
                ),
              ),
            }))
          } else if (event === 'search_status') {
            set((state) => {
              const stream = state.streams[conversationId]
              if (!stream) return state
              return {
                streams: {
                  ...state.streams,
                  [conversationId]: {
                    ...stream,
                    searchStage: data.stage,
                    searchQuery: data.query ?? stream.searchQuery,
                  },
                },
              }
            })
          } else if (event === 'search_results') {
            set((state) => {
              const stream = state.streams[conversationId]
              if (!stream) return state
              return {
                streams: {
                  ...state.streams,
                  [conversationId]: {
                    ...stream,
                    sources: Array.isArray(data.results) ? data.results : [],
                  },
                },
              }
            })
          } else if (event === 'reasoning') {
            const active = activeRequests.get(conversationId)
            if (active && typeof data.delta === 'string') {
              active.pendingReasoning += data.delta
              scheduleFlush(conversationId)
            }
          } else if (event === 'content') {
            const active = activeRequests.get(conversationId)
            if (active && typeof data.delta === 'string') {
              active.pendingContent += data.delta
              scheduleFlush(conversationId)
            }
          } else if (event === 'done') {
            sawTerminal = true
            finishStream(conversationId, requestId, data.status === 'stopped' ? 'stopped' : 'completed', {
              assistantMessageId: data.assistant_message_id,
              usage: data.usage ?? null,
              finishReason: data.finish_reason ?? null,
              model: options.model,
            })
          } else if (event === 'error') {
            sawTerminal = true
            finishStream(conversationId, requestId, 'failed', {
              assistantMessageId: data.assistant_message_id,
              errorMessage: data.message || '回答生成失败，请稍后重试',
              finishReason: 'error',
              model: options.model,
            })
          }
        },
      )

      if (!sawTerminal && get().streams[conversationId]?.requestId === requestId) {
        finishStream(conversationId, requestId, 'failed', {
          errorMessage: '连接意外中断，请重试',
          finishReason: 'error',
          model: options.model,
        })
      }
    } catch (err) {
      if (get().streams[conversationId]?.requestId === requestId) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          finishStream(conversationId, requestId, 'stopped', {
            finishReason: 'stopped',
            model: options.model,
          })
        } else if (err instanceof ApiError) {
          finishStream(conversationId, requestId, 'failed', {
            errorMessage: err.message,
            finishReason: 'error',
            model: options.model,
          })
        } else {
          finishStream(conversationId, requestId, 'failed', {
            errorMessage: '网络异常，请检查网络后重试',
            finishReason: 'error',
            model: options.model,
          })
        }
      }
    } finally {
      const current = activeRequests.get(conversationId)
      if (current === req) activeRequests.delete(conversationId)
      if (req.rafId !== null) window.cancelAnimationFrame(req.rafId)
      if (req.stopTimer) window.clearTimeout(req.stopTimer)
    }
  }

  return {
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
      if (get().messages[conversationId]) return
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
      const active = activeRequests.get(id)
      if (active) {
        active.controller.abort()
        activeRequests.delete(id)
      }
      const previous = get().conversations
      set((state) => {
        const messages = { ...state.messages }
        const messageHasMore = { ...state.messageHasMore }
        const streams = { ...state.streams }
        delete messages[id]
        delete messageHasMore[id]
        delete streams[id]
        return {
          conversations: state.conversations.filter((c) => c.id !== id),
          activeId: state.activeId === id ? null : state.activeId,
          messages,
          messageHasMore,
          streams,
        }
      })
      try {
        await apiFetch<void>(`/conversations/${id}`, { method: 'DELETE' })
      } catch (err) {
        set({ conversations: previous })
        throw err
      }
    },

    sendMessage: async (conversationId, rawContent, options) => {
      const content = rawContent.trim()
      if (!content) return conversationId
      if (conversationId !== null && get().streams[conversationId]) return conversationId

      let convId = conversationId
      if (convId === null) {
        const conversation = await get().createConversation()
        convId = conversation.id
      }
      if (!get().messages[convId]) {
        try {
          await get().loadMessages(convId)
        } catch {
          set((state) => ({ messages: { ...state.messages, [convId!]: [] } }))
        }
      }
      if (get().streams[convId]) return convId

      const requestId = newRequestId()
      const now = new Date().toISOString()
      const userMessage: ChatMessage = {
        id: -Date.now(),
        conversation_id: convId,
        request_id: requestId,
        role: 'user',
        content,
        reasoning_content: null,
        status: 'completed',
        model: null,
        thinking_enabled: false,
        web_search_enabled: false,
        sources: null,
        usage: null,
        finish_reason: null,
        error_message: null,
        created_at: now,
        updated_at: now,
      }
      const assistantMessage: ChatMessage = {
        id: -Date.now() - 1,
        conversation_id: convId,
        request_id: requestId,
        role: 'assistant',
        content: '',
        reasoning_content: null,
        status: 'streaming',
        model: options.model,
        thinking_enabled: options.thinking,
        web_search_enabled: options.web_search,
        sources: null,
        usage: null,
        finish_reason: null,
        error_message: null,
        created_at: now,
        updated_at: now,
      }
      const stream: StreamState = {
        requestId,
        assistantMessageId: null,
        content: '',
        reasoning: '',
        sources: [],
        searchStage: options.web_search ? 'searching' : null,
        searchQuery: null,
        status: 'streaming',
        error: null,
      }
      const controller = new AbortController()
      const req: ActiveRequest = {
        controller,
        pendingContent: '',
        pendingReasoning: '',
        rafId: null,
        stopTimer: null,
      }
      activeRequests.set(convId, req)

      set((state) => ({
        activeId: convId,
        messages: {
          ...state.messages,
          [convId!]: [...(state.messages[convId!] ?? []), userMessage, assistantMessage],
        },
        streams: { ...state.streams, [convId!]: stream },
        messageHasMore: {
          ...state.messageHasMore,
          [convId!]: state.messageHasMore[convId!] ?? false,
        },
        messageLoading: { ...state.messageLoading, [convId!]: false },
      }))

      void executeStream(convId, requestId, content, options)
      return convId
    },

    stopStreaming: async (conversationId) => {
      const stream = get().streams[conversationId]
      const req = activeRequests.get(conversationId)
      if (!stream || !req) return

      const abortLater = (delay: number) => {
        if (req.stopTimer) window.clearTimeout(req.stopTimer)
        req.stopTimer = window.setTimeout(() => {
          req.stopTimer = null
          try {
            req.controller.abort()
          } catch {
            // ignore
          }
        }, delay)
      }

      if (!stream.assistantMessageId) {
        abortLater(500)
        return
      }
      abortLater(3000)
      try {
        await apiFetch(`/conversations/${conversationId}/messages/${stream.assistantMessageId}/stop`, {
          method: 'POST',
        })
      } catch (err) {
        if (err instanceof ApiError && err.code === 'STREAM_NOT_ACTIVE') {
          // 流可能刚好结束，等待 done 事件或超时 abort
        }
      }
    },

    retryAssistant: async (conversationId, assistantMessageId) => {
      const list = get().messages[conversationId] ?? []
      const index = list.findIndex((m) => m.id === assistantMessageId && m.role === 'assistant')
      if (index <= 0) return
      const failed = list[index]
      let userContent = ''
      for (let i = index - 1; i >= 0; i -= 1) {
        if (list[i].role === 'user') {
          userContent = list[i].content
          break
        }
      }
      if (!userContent) return
      await get().sendMessage(conversationId, userContent, {
        model: failed.model === 'v4pro' ? 'v4pro' : 'flash',
        thinking: failed.thinking_enabled,
        web_search: failed.web_search_enabled,
      })
    },

    reset: () => {
      for (const req of activeRequests.values()) {
        try {
          req.controller.abort()
        } catch {
          // ignore
        }
        if (req.rafId !== null) window.cancelAnimationFrame(req.rafId)
        if (req.stopTimer) window.clearTimeout(req.stopTimer)
      }
      activeRequests.clear()
      set({ ...initialState })
    },
  }
})

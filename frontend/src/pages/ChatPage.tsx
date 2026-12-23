import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowDown,
  Code2,
  GraduationCap,
  Lightbulb,
  Loader2,
  Menu,
  PenLine,
  Sparkles,
} from 'lucide-react'
import Sidebar from '../components/Sidebar'
import Composer from '../components/Composer'
import MessageItem from '../components/MessageItem'
import { useChatStore, type SendOptions } from '../stores/chat'

const suggestions = [
  { icon: Lightbulb, title: '解释一个概念', text: '用通俗的语言解释什么是 SSE 流式输出' },
  { icon: Code2, title: '写一段代码', text: '用 Python 写一个快速排序并解释思路' },
  { icon: PenLine, title: '润色文字', text: '帮我润色一段项目周报，让表达更专业' },
  { icon: GraduationCap, title: '制定学习计划', text: '帮我制定一个两周掌握 FastAPI 的学习计划' },
]

export default function ChatPage() {
  const navigate = useNavigate()
  const { conversationId } = useParams()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [prefill, setPrefill] = useState<{ text: string; id: number } | null>(null)
  const [atBottom, setAtBottom] = useState(true)

  const conversations = useChatStore((s) => s.conversations)
  const activeId = useChatStore((s) => s.activeId)
  const setActive = useChatStore((s) => s.setActive)
  const loadConversations = useChatStore((s) => s.loadConversations)
  const loadMessages = useChatStore((s) => s.loadMessages)
  const loadOlderMessages = useChatStore((s) => s.loadOlderMessages)
  const sendMessage = useChatStore((s) => s.sendMessage)
  const stopStreaming = useChatStore((s) => s.stopStreaming)
  const retryAssistant = useChatStore((s) => s.retryAssistant)
  const messagesMap = useChatStore((s) => s.messages)
  const messageHasMore = useChatStore((s) => s.messageHasMore)
  const streams = useChatStore((s) => s.streams)

  const scrollRef = useRef<HTMLDivElement>(null)
  const stickToBottomRef = useRef(true)

  useEffect(() => {
    void loadConversations(true)
  }, [loadConversations])

  useEffect(() => {
    if (!conversationId) {
      setActive(null)
      return
    }
    const id = Number(conversationId)
    if (!Number.isInteger(id) || id <= 0) {
      navigate('/chat', { replace: true })
      return
    }
    setActive(id)
    void loadMessages(id).catch(() => {
      navigate('/chat', { replace: true })
    })
  }, [conversationId, setActive, loadMessages, navigate])

  const activeConversation = conversations.find((c) => c.id === activeId) ?? null
  const messages = activeId ? messagesMap[activeId] : undefined
  const stream = activeId ? streams[activeId] : undefined
  const loadingMessages = activeId !== null && messages === undefined
  const messageList = messages ?? []

  const scrollToBottom = (behavior: ScrollBehavior = 'auto') => {
    const el = scrollRef.current
    if (!el) return
    if (behavior === 'smooth') {
      el.scrollTo({ top: el.scrollHeight, behavior })
    } else {
      el.scrollTop = el.scrollHeight
    }
  }

  useEffect(() => {
    stickToBottomRef.current = true
    setAtBottom(true)
    window.requestAnimationFrame(() => scrollToBottom('auto'))
  }, [activeId])

  useEffect(() => {
    if (stickToBottomRef.current) {
      window.requestAnimationFrame(() => scrollToBottom('auto'))
    }
  }, [
    messageList.length,
    stream?.content,
    stream?.reasoning,
    stream?.searchStage,
    stream?.sources.length,
  ])

  const handleScroll = () => {
    const el = scrollRef.current
    if (!el) return
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80
    stickToBottomRef.current = nearBottom
    setAtBottom(nearBottom)
  }

  const handleScrollToBottom = () => {
    stickToBottomRef.current = true
    setAtBottom(true)
    scrollToBottom('smooth')
  }

  const handleLoadOlder = async () => {
    if (!activeId) return
    const el = scrollRef.current
    const previousHeight = el?.scrollHeight ?? 0
    const previousTop = el?.scrollTop ?? 0
    stickToBottomRef.current = false
    await loadOlderMessages(activeId)
    window.requestAnimationFrame(() => {
      if (!el) return
      el.scrollTop = el.scrollHeight - previousHeight + previousTop
    })
  }

  const handleSend = async (content: string, options: SendOptions) => {
    const previousId = activeId
    stickToBottomRef.current = true
    setAtBottom(true)
    const convId = await sendMessage(previousId, content, options)
    if (convId && convId !== previousId) {
      navigate(`/chat/${convId}`)
    }
  }

  const handleRetry = (assistantMessageId: number) => {
    if (!activeId) return
    stickToBottomRef.current = true
    setAtBottom(true)
    void retryAssistant(activeId, assistantMessageId)
  }

  const handleSuggestion = (text: string) => {
    setPrefill({ text, id: Date.now() })
  }

  return (
    <div className="chat-shell">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <main className="chat-main">
        <header className="chat-header">
          <button
            className="icon-button mobile-menu"
            onClick={() => setSidebarOpen(true)}
            aria-label="打开侧栏"
          >
            <Menu size={20} />
          </button>
          <div className="chat-header-title">
            {activeConversation ? activeConversation.title : '新对话'}
          </div>
        </header>

        {messageList.length === 0 && !loadingMessages ? (
          <section className="empty-state">
            <div className="empty-logo">
              <Sparkles size={28} />
            </div>
            <h1>你好，我是 DeepSeek</h1>
            <p>有什么可以帮你的？选择下面的示例，或直接在下方输入你的问题。</p>
            <div className="suggestion-grid">
              {suggestions.map((item) => {
                const Icon = item.icon
                return (
                  <button
                    type="button"
                    className="suggestion-card"
                    key={item.title}
                    onClick={() => handleSuggestion(item.text)}
                  >
                    <div className="suggestion-head">
                      <Icon size={16} />
                      <span>{item.title}</span>
                    </div>
                    <p>{item.text}</p>
                  </button>
                )
              })}
            </div>
          </section>
        ) : (
          <section className="message-scroll" ref={scrollRef} onScroll={handleScroll}>
            <div className="message-list">
              {activeId && messageHasMore[activeId] && (
                <div className="load-older-wrap">
                  <button type="button" className="load-older-button" onClick={() => void handleLoadOlder()}>
                    加载更早的消息
                  </button>
                </div>
              )}
              {loadingMessages && (
                <div className="messages-loading">
                  <Loader2 size={18} className="spin" />
                  正在加载历史消息…
                </div>
              )}
              {messageList.map((message) => (
                <MessageItem
                  key={`${message.request_id}-${message.role}`}
                  message={message}
                  stream={stream && stream.requestId === message.request_id ? stream : null}
                  onRetry={
                    message.role === 'assistant' && message.status === 'failed' && !stream
                      ? () => handleRetry(message.id)
                      : undefined
                  }
                />
              ))}
              <div className="messages-bottom-anchor" />
            </div>
          </section>
        )}

        {!atBottom && messageList.length > 0 && (
          <button type="button" className="scroll-bottom-button" onClick={handleScrollToBottom}>
            <ArrowDown size={15} />
            回到底部
          </button>
        )}

        <Composer
          streaming={Boolean(stream)}
          disabled={loadingMessages}
          prefill={prefill}
          onSend={handleSend}
          onStop={() => {
            if (activeId) void stopStreaming(activeId)
          }}
        />
      </main>
    </div>
  )
}

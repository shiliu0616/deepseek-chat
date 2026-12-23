import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Code2, GraduationCap, Lightbulb, Menu, PenLine, Send, Sparkles } from 'lucide-react'
import Sidebar from '../components/Sidebar'
import { useChatStore } from '../stores/chat'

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

  const conversations = useChatStore((s) => s.conversations)
  const activeId = useChatStore((s) => s.activeId)
  const setActive = useChatStore((s) => s.setActive)
  const loadConversations = useChatStore((s) => s.loadConversations)
  const loadMessages = useChatStore((s) => s.loadMessages)
  const messagesMap = useChatStore((s) => s.messages)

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
  const messages = activeId ? messagesMap[activeId] ?? [] : []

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

        {messages.length === 0 ? (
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
                  <div className="suggestion-card" key={item.title}>
                    <div className="suggestion-head">
                      <Icon size={16} />
                      <span>{item.title}</span>
                    </div>
                    <p>{item.text}</p>
                  </div>
                )
              })}
            </div>
          </section>
        ) : (
          <section className="message-scroll">
            <div className="message-list">
              {messages.map((message) => (
                <div key={message.id} className={`message-row ${message.role}`}>
                  <div className="message-bubble">
                    <div className="message-plain">{message.content}</div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        <div className="composer-wrap">
          <div className="composer disabled">
            <textarea
              className="composer-input"
              rows={1}
              placeholder="对话功能即将上线…"
              disabled
            />
            <div className="composer-toolbar">
              <div className="composer-tools" />
              <button className="send-button" disabled aria-label="发送">
                <Send size={18} />
              </button>
            </div>
          </div>
        </div>
      </main>
    </div>
  )
}

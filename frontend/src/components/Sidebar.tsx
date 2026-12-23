import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Check,
  LogOut,
  MessageSquare,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react'
import { useAuthStore } from '../stores/auth'
import { useChatStore } from '../stores/chat'
import type { Conversation } from '../types'

interface SidebarProps {
  open: boolean
  onClose: () => void
}

export default function Sidebar({ open, onClose }: SidebarProps) {
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)

  const conversations = useChatStore((s) => s.conversations)
  const activeId = useChatStore((s) => s.activeId)
  const hasMore = useChatStore((s) => s.hasMoreConversations)
  const listLoading = useChatStore((s) => s.listLoading)
  const loadMore = useChatStore((s) => s.loadMoreConversations)
  const setActive = useChatStore((s) => s.setActive)
  const renameConversation = useChatStore((s) => s.renameConversation)
  const deleteConversation = useChatStore((s) => s.deleteConversation)
  const resetChat = useChatStore((s) => s.reset)

  const [editingId, setEditingId] = useState<number | null>(null)
  const [draftTitle, setDraftTitle] = useState('')
  const [pendingDelete, setPendingDelete] = useState<Conversation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const editInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (editingId !== null) {
      editInputRef.current?.focus()
      editInputRef.current?.select()
    }
  }, [editingId])

  const startEditing = (conversation: Conversation) => {
    setError(null)
    setEditingId(conversation.id)
    setDraftTitle(conversation.title)
  }

  const cancelEditing = () => {
    setEditingId(null)
    setDraftTitle('')
  }

  const submitRename = async (conversation: Conversation) => {
    const title = draftTitle.trim()
    if (!title) {
      setError('标题不能为空')
      return
    }
    if (title.length > 100) {
      setError('标题不能超过 100 个字符')
      return
    }
    if (title === conversation.title) {
      cancelEditing()
      return
    }
    try {
      await renameConversation(conversation.id, title)
      cancelEditing()
    } catch {
      setError('重命名失败，请稍后重试')
    }
  }

  const handleRenameSubmit = (e: FormEvent, conversation: Conversation) => {
    e.preventDefault()
    void submitRename(conversation)
  }

  const openConversation = (id: number) => {
    setActive(id)
    navigate(`/chat/${id}`)
    onClose()
  }

  const handleNewChat = () => {
    setActive(null)
    navigate('/chat')
    onClose()
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    setBusy(true)
    setError(null)
    try {
      const wasActive = activeId === pendingDelete.id
      await deleteConversation(pendingDelete.id)
      setPendingDelete(null)
      if (wasActive) navigate('/chat')
    } catch {
      setError('删除失败，请稍后重试')
    } finally {
      setBusy(false)
    }
  }

  const handleLogout = async () => {
    await logout()
    resetChat()
    navigate('/login')
  }

  return (
    <>
      {open && <div className="sidebar-backdrop" onClick={onClose} />}
      <aside className={`sidebar ${open ? 'open' : ''}`}>
        <div className="sidebar-head">
          <div className="sidebar-brand">
            <div className="brand-mark">
              <Sparkles size={18} />
            </div>
            <span>DeepSeek Chat</span>
          </div>
          <button className="icon-button sidebar-close" onClick={onClose} aria-label="关闭侧栏">
            <X size={18} />
          </button>
        </div>

        <button className="new-chat-button" onClick={handleNewChat}>
          <Plus size={17} />
          <span>新建会话</span>
        </button>

        <div className="sidebar-label">会话列表</div>

        <div className="conversation-list">
          {conversations.length === 0 && !listLoading && (
            <div className="conversation-empty">
              <MessageSquare size={18} />
              <span>还没有会话，开始你的第一次对话吧</span>
            </div>
          )}

          {conversations.map((conversation) => {
            const isEditing = editingId === conversation.id
            return (
              <div
                key={conversation.id}
                className={`conversation-item ${activeId === conversation.id ? 'active' : ''}`}
              >
                {isEditing ? (
                  <form
                    className="rename-form"
                    onSubmit={(e) => handleRenameSubmit(e, conversation)}
                  >
                    <input
                      ref={editInputRef}
                      value={draftTitle}
                      maxLength={100}
                      onChange={(e) => setDraftTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          e.preventDefault()
                          cancelEditing()
                        }
                      }}
                      aria-label="会话标题"
                    />
                    <button type="submit" className="mini-button" aria-label="保存标题">
                      <Check size={15} />
                    </button>
                    <button
                      type="button"
                      className="mini-button"
                      onClick={cancelEditing}
                      aria-label="取消重命名"
                    >
                      <X size={15} />
                    </button>
                  </form>
                ) : (
                  <>
                    <button
                      className="conversation-main"
                      onClick={() => openConversation(conversation.id)}
                      onDoubleClick={() => startEditing(conversation)}
                      title={conversation.title}
                    >
                      <MessageSquare size={15} className="conversation-icon" />
                      <span className="conversation-title">{conversation.title}</span>
                    </button>
                    <div className="conversation-actions">
                      <button
                        className="mini-button"
                        title="重命名"
                        aria-label="重命名会话"
                        onClick={() => startEditing(conversation)}
                      >
                        <Pencil size={14} />
                      </button>
                      <button
                        className="mini-button danger"
                        title="删除"
                        aria-label="删除会话"
                        onClick={() => {
                          setError(null)
                          setPendingDelete(conversation)
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </>
                )}
              </div>
            )
          })}

          {hasMore && (
            <button className="load-more-button" onClick={() => void loadMore()} disabled={listLoading}>
              {listLoading ? '加载中…' : '加载更多'}
            </button>
          )}
        </div>

        <div className="sidebar-footer">
          <div className="user-chip">
            <div className="avatar">{user?.display_name?.slice(0, 1).toUpperCase() || 'U'}</div>
            <div className="user-meta">
              <span className="user-name">{user?.display_name}</span>
              <span className="user-email">{user?.email}</span>
            </div>
          </div>
          <button className="icon-button" onClick={() => void handleLogout()} title="退出登录" aria-label="退出登录">
            <LogOut size={17} />
          </button>
        </div>
      </aside>

      {pendingDelete && (
        <div className="modal-backdrop" onClick={() => !busy && setPendingDelete(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-icon danger">
              <Trash2 size={20} />
            </div>
            <h3>删除会话</h3>
            <p>
              确定要删除「{pendingDelete.title}」吗？该会话中的所有消息将被永久删除，无法恢复。
            </p>
            {error && <div className="form-error">{error}</div>}
            <div className="modal-actions">
              <button className="ghost-button" onClick={() => setPendingDelete(null)} disabled={busy}>
                取消
              </button>
              <button className="danger-button" onClick={() => void confirmDelete()} disabled={busy}>
                {busy ? '删除中…' : '确认删除'}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

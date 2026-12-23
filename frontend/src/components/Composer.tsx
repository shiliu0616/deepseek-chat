import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Brain, Globe, Send, Square } from 'lucide-react'
import type { ModelKey } from '../types'
import type { SendOptions } from '../stores/chat'

interface ComposerProps {
  streaming: boolean
  disabled?: boolean
  prefill?: { text: string; id: number } | null
  onSend: (content: string, options: SendOptions) => Promise<void>
  onStop: () => void
}

function readPref<T extends string | boolean>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === null) return fallback
    if (typeof fallback === 'boolean') return (raw === 'true') as T
    return raw as T
  } catch {
    return fallback
  }
}

function writePref(key: string, value: string | boolean): void {
  try {
    window.localStorage.setItem(key, String(value))
  } catch {
    // ignore
  }
}

export default function Composer({ streaming, disabled = false, prefill, onSend, onStop }: ComposerProps) {
  const [text, setText] = useState('')
  const [model, setModel] = useState<ModelKey>(() => {
    const saved = readPref<string>('ds-chat:model', 'flash')
    return saved === 'v4pro' ? 'v4pro' : 'flash'
  })
  const [thinking, setThinking] = useState<boolean>(() => readPref('ds-chat:thinking', false))
  const [webSearch, setWebSearch] = useState<boolean>(() => readPref('ds-chat:web-search', false))
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (!prefill) return
    setText(prefill.text)
    window.requestAnimationFrame(() => {
      const el = textareaRef.current
      if (!el) return
      el.focus()
      el.setSelectionRange(el.value.length, el.value.length)
    })
  }, [prefill])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }, [text])

  const submit = async () => {
    const content = text.trim()
    if (!content || streaming || sending || disabled) return
    setSending(true)
    setError(null)
    try {
      await onSend(content, { model, thinking, web_search: webSearch })
      setText('')
    } catch (err) {
      setError(err instanceof Error ? err.message : '发送失败，请稍后重试')
    } finally {
      setSending(false)
    }
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      const native = e.nativeEvent as unknown as { isComposing?: boolean; keyCode?: number }
      if (native.isComposing || native.keyCode === 229) return
      e.preventDefault()
      void submit()
    }
  }

  const toggleThinking = () => {
    setThinking((prev) => {
      writePref('ds-chat:thinking', !prev)
      return !prev
    })
  }

  const toggleSearch = () => {
    setWebSearch((prev) => {
      writePref('ds-chat:web-search', !prev)
      return !prev
    })
  }

  const changeModel = (value: ModelKey) => {
    setModel(value)
    writePref('ds-chat:model', value)
  }

  const canSend = text.trim().length > 0 && !disabled && !sending

  return (
    <div className="composer-wrap">
      <div className="composer">
        <textarea
          ref={textareaRef}
          className="composer-input"
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={disabled ? '正在加载会话…' : '给 DeepSeek 发送消息，Enter 发送，Shift + Enter 换行'}
          disabled={disabled}
          maxLength={16000}
        />

        {error && <div className="composer-error">{error}</div>}

        <div className="composer-toolbar">
          <div className="composer-tools">
            <button
              type="button"
              className={`tool-toggle ${thinking ? 'active' : ''}`}
              onClick={toggleThinking}
              title="开启后展示模型的思考过程"
              aria-pressed={thinking}
            >
              <Brain size={15} />
              <span>深度思考</span>
            </button>
            <button
              type="button"
              className={`tool-toggle ${webSearch ? 'active' : ''}`}
              onClick={toggleSearch}
              title="开启后先联网搜索再回答"
              aria-pressed={webSearch}
            >
              <Globe size={15} />
              <span>联网搜索</span>
            </button>
            <select
              className="model-select"
              value={model}
              onChange={(e) => changeModel(e.target.value as ModelKey)}
              aria-label="选择模型"
              title="切换模型（仅影响下一条消息）"
            >
              <option value="flash">DeepSeek Flash</option>
              <option value="v4pro">DeepSeek V4 Pro</option>
            </select>
          </div>

          {streaming ? (
            <button type="button" className="send-button stop" onClick={onStop} aria-label="停止生成" title="停止生成">
              <Square size={15} fill="currentColor" />
            </button>
          ) : (
            <button
              type="button"
              className="send-button"
              onClick={() => void submit()}
              disabled={!canSend}
              aria-label="发送"
              title="发送"
            >
              <Send size={17} />
            </button>
          )}
        </div>
      </div>
      <p className="composer-tip">内容由 AI 生成，请仔细甄别重要信息</p>
    </div>
  )
}

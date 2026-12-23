import { useState } from 'react'
import {
  AlertCircle,
  Brain,
  ChevronDown,
  ChevronUp,
  Globe,
  Loader2,
  RotateCcw,
  Sparkles,
} from 'lucide-react'
import MarkdownRenderer from './MarkdownRenderer'
import type { ChatMessage, Source } from '../types'
import type { StreamState } from '../stores/chat'

interface MessageItemProps {
  message: ChatMessage
  stream?: StreamState | null
  onRetry?: () => void
}

function modelLabel(model: string | null): string {
  if (model === 'v4pro') return 'DeepSeek V4 Pro'
  return 'DeepSeek Flash'
}

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function SourcesPanel({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null
  return (
    <div className="sources-panel">
      <div className="sources-title">
        <Globe size={14} />
        <span>参考来源（{sources.length}）</span>
      </div>
      <ol className="sources-list">
        {sources.map((source) => (
          <li key={`${source.index}-${source.url}`}>
            <span className="source-index">{source.index}</span>
            <a href={source.url} target="_blank" rel="noopener noreferrer" title={source.title}>
              <span className="source-title">{source.title}</span>
              <span className="source-host">{hostOf(source.url)}</span>
            </a>
          </li>
        ))}
      </ol>
    </div>
  )
}

function AssistantMessage({ message, stream, onRetry }: MessageItemProps) {
  const isStreaming =
    Boolean(stream) &&
    stream?.requestId === message.request_id &&
    stream?.status === 'streaming' &&
    message.role === 'assistant'

  const content = isStreaming ? stream!.content : message.content
  const reasoning = isStreaming ? stream!.reasoning : (message.reasoning_content ?? '')
  const sources = isStreaming ? stream!.sources : (message.sources ?? [])
  const status = isStreaming ? 'streaming' : message.status
  const errorMessage = isStreaming ? stream!.error : message.error_message
  const searchStage = isStreaming ? stream!.searchStage : null

  const [manualCollapse, setManualCollapse] = useState<boolean | null>(null)
  const defaultCollapsed = reasoning.length > 0 && (content.length > 0 || !isStreaming)
  const thinkingCollapsed = manualCollapse ?? defaultCollapsed
  const showThinking = message.thinking_enabled && (reasoning.length > 0 || isStreaming)

  return (
    <div className="assistant-message">
      <div className="assistant-avatar">
        <Sparkles size={16} />
      </div>
      <div className="assistant-body">
        <div className="message-meta">
          <span className="model-badge">{modelLabel(message.model)}</span>
          {message.thinking_enabled && (
            <span className="feature-badge">
              <Brain size={12} />
              深度思考
            </span>
          )}
          {message.web_search_enabled && (
            <span className="feature-badge">
              <Globe size={12} />
              联网搜索
            </span>
          )}
        </div>

        {showThinking && (
          <div className="thinking-panel">
            <button
              type="button"
              className="thinking-header"
              onClick={() => setManualCollapse(!thinkingCollapsed)}
              aria-expanded={!thinkingCollapsed}
            >
              <span className="thinking-title">
                <Brain size={14} />
                {isStreaming && !content ? '正在深度思考…' : '深度思考过程'}
                {isStreaming && !content && <Loader2 size={13} className="spin" />}
              </span>
              {thinkingCollapsed ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
            </button>
            {!thinkingCollapsed && (
              <div className="thinking-content">
                {reasoning ? reasoning : '模型正在分析问题…'}
              </div>
            )}
          </div>
        )}

        {message.web_search_enabled && searchStage === 'searching' && (
          <div className="search-status searching">
            <Loader2 size={13} className="spin" />
            正在联网搜索…
          </div>
        )}
        {message.web_search_enabled && searchStage === 'failed' && (
          <div className="search-status failed">
            <AlertCircle size={13} />
            联网搜索失败，已基于已有知识继续回答
          </div>
        )}
        {message.web_search_enabled && (
          <SourcesPanel sources={sources} />
        )}

        {content ? (
          <MarkdownRenderer content={content} streaming={isStreaming} />
        ) : (
          isStreaming && (
            <div className="typing-indicator" aria-label="正在生成">
              <span />
              <span />
              <span />
            </div>
          )
        )}

        {isStreaming && content && <span className="stream-cursor" />}

        {status === 'stopped' && (
          <div className="message-note">已停止生成</div>
        )}

        {status === 'failed' && (
          <div className="message-error">
            <AlertCircle size={15} />
            <span>{errorMessage || '回答生成失败，请稍后重试'}</span>
            {onRetry && (
              <button type="button" className="retry-button" onClick={onRetry}>
                <RotateCcw size={13} />
                重试
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

export default function MessageItem({ message, stream, onRetry }: MessageItemProps) {
  if (message.role === 'user') {
    return (
      <div className="message-row user">
        <div className="message-bubble user-bubble">
          <div className="message-plain">{message.content}</div>
        </div>
      </div>
    )
  }
  return (
    <div className="message-row assistant">
      <AssistantMessage message={message} stream={stream} onRetry={onRetry} />
    </div>
  )
}

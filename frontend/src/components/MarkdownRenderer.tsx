import { isValidElement, memo, useMemo, useRef, useState, type ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github-dark.css'
import { Check, Copy } from 'lucide-react'

/** 流式输出时为未闭合的代码围栏补齐结尾，仅作用于渲染副本。 */
export function completeStreamingMarkdown(markdown: string): string {
  const lines = markdown.split('\n')
  let openFence: { char: string; length: number } | null = null

  for (const line of lines) {
    const match = /^\s{0,3}(`{3,}|~{3,})/.exec(line)
    if (!match) continue
    const fence = match[1]
    const rest = line.trim().slice(fence.length)
    if (!openFence) {
      openFence = { char: fence[0], length: fence.length }
    } else if (fence[0] === openFence.char && fence.length >= openFence.length && rest.trim() === '') {
      openFence = null
    }
  }

  if (openFence) {
    return `${markdown}\n${openFence.char.repeat(openFence.length)}`
  }
  return markdown
}

function safeHref(href: string | undefined): string | undefined {
  if (!href) return undefined
  if (/^https?:\/\//i.test(href)) return href
  return undefined
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const preRef = useRef<HTMLPreElement>(null)
  const [copied, setCopied] = useState(false)

  let language = ''
  if (isValidElement(children)) {
    const className = ((children.props as { className?: string }).className ?? '') as string
    const match = className.match(/language-([\w+-]+)/)
    if (match) language = match[1]
  }

  const handleCopy = async () => {
    const text = preRef.current?.innerText ?? ''
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      // 剪贴板不可用时忽略
    }
  }

  return (
    <div className="code-block">
      <div className="code-header">
        <span className="code-lang">{language || 'code'}</span>
        <button type="button" className="code-copy" onClick={() => void handleCopy()}>
          {copied ? <Check size={13} /> : <Copy size={13} />}
          <span>{copied ? '已复制' : '复制'}</span>
        </button>
      </div>
      <pre ref={preRef}>{children}</pre>
    </div>
  )
}

const components: Components = {
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
  a: ({ href, children }) => {
    const safe = safeHref(href)
    if (!safe) {
      return <span className="markdown-link-disabled">{children}</span>
    }
    return (
      <a href={safe} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    )
  },
  table: ({ children }) => (
    <div className="table-wrap">
      <table>{children}</table>
    </div>
  ),
  img: ({ src, alt }) => {
    const safe = typeof src === 'string' && src.startsWith('https://') ? src : undefined
    if (!safe) return <span>{alt ?? ''}</span>
    return <img src={safe} alt={alt ?? ''} loading="lazy" />
  },
}

interface MarkdownRendererProps {
  content: string
  streaming?: boolean
}

function MarkdownRendererInner({ content, streaming = false }: MarkdownRendererProps) {
  const displayContent = useMemo(
    () => (streaming ? completeStreamingMarkdown(content) : content),
    [content, streaming],
  )
  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[[rehypeHighlight, { detect: false, ignoreMissing: true }]]}
        components={components}
      >
        {displayContent}
      </ReactMarkdown>
    </div>
  )
}

const MarkdownRenderer = memo(MarkdownRendererInner)
export default MarkdownRenderer

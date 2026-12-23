import { API_BASE, ApiError, getAccessToken, parseErrorResponse, refreshAccessToken } from './api'

export type SSEEventHandler = (event: string, data: any) => void

function handleFrame(rawFrame: string, onEvent: SSEEventHandler): void {
  if (!rawFrame.trim()) return
  let eventName = 'message'
  const dataLines: string[] = []
  for (const line of rawFrame.split(/\r?\n/)) {
    if (!line || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') eventName = value
    else if (field === 'data') dataLines.push(value)
  }
  if (dataLines.length === 0) return
  const rawData = dataLines.join('\n')
  let data: any = rawData
  try {
    data = JSON.parse(rawData)
  } catch {
    // 保留原始字符串，交给调用方按未知事件处理
  }
  onEvent(eventName, data)
}

/**
 * 使用 fetch + ReadableStream 读取 POST SSE（支持 Authorization 与 AbortSignal）。
 * 能正确处理任意分块边界、CRLF/LF、多行 data、注释心跳。
 */
export async function streamChatRequest(
  conversationId: number,
  body: Record<string, unknown>,
  signal: AbortSignal,
  onEvent: SSEEventHandler,
): Promise<void> {
  const doFetch = () => {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    }
    const token = getAccessToken()
    if (token) headers.Authorization = `Bearer ${token}`
    return fetch(`${API_BASE}/conversations/${conversationId}/messages/stream`, {
      method: 'POST',
      headers,
      credentials: 'include',
      body: JSON.stringify(body),
      signal,
    })
  }

  let res = await doFetch()
  if (res.status === 401) {
    const newToken = await refreshAccessToken()
    if (newToken) res = await doFetch()
  }
  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  if (!res.body) {
    throw new ApiError(500, 'NO_STREAM_BODY', '当前浏览器不支持流式响应')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const drainFrames = () => {
    while (true) {
      const match = /\r?\n\r?\n/.exec(buffer)
      if (!match || match.index === undefined) break
      const frame = buffer.slice(0, match.index)
      buffer = buffer.slice(match.index + match[0].length)
      handleFrame(frame, onEvent)
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    drainFrames()
  }
  buffer += decoder.decode()
  drainFrames()
  if (buffer.trim()) {
    handleFrame(buffer, onEvent)
  }
}

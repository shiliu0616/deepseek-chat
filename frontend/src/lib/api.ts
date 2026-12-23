export const API_BASE: string = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export class ApiError extends Error {
  status: number
  code: string
  details: unknown

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

let accessToken: string | null = null
let refreshPromise: Promise<string | null> | null = null

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export async function parseErrorResponse(res: Response): Promise<ApiError> {
  try {
    const data = await res.json()
    const err = data?.error
    return new ApiError(
      res.status,
      err?.code ?? 'HTTP_ERROR',
      err?.message ?? `请求失败（${res.status}）`,
      err?.details,
    )
  } catch {
    return new ApiError(res.status, 'HTTP_ERROR', `请求失败（${res.status}）`)
  }
}

function hasSessionIndicator(): boolean {
  if (typeof document === 'undefined') return false
  return document.cookie.split('; ').some((item) => item.startsWith('has_session='))
}

function clearSessionIndicator(): void {
  if (typeof document === 'undefined') return
  document.cookie = 'has_session=; Max-Age=0; path=/'
}

export async function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      if (!hasSessionIndicator()) {
        accessToken = null
        return null
      }
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
        })
        if (!res.ok) {
          accessToken = null
          clearSessionIndicator()
          return null
        }
        const data = await res.json()
        accessToken = data.access_token as string
        return accessToken
      } catch {
        accessToken = null
        return null
      } finally {
        refreshPromise = null
      }
    })()
  }
  return refreshPromise
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  skipAuthRefresh?: boolean
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, skipAuthRefresh, headers, ...rest } = options

  const doRequest = async (): Promise<Response> => {
    const finalHeaders = new Headers(headers)
    if (body !== undefined && !(body instanceof FormData)) {
      finalHeaders.set('Content-Type', 'application/json')
    }
    if (accessToken) {
      finalHeaders.set('Authorization', `Bearer ${accessToken}`)
    }
    return fetch(`${API_BASE}${path}`, {
      ...rest,
      headers: finalHeaders,
      credentials: 'include',
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    })
  }

  let res = await doRequest()
  if (res.status === 401 && !skipAuthRefresh) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      res = await doRequest()
    }
  }

  if (!res.ok) {
    throw await parseErrorResponse(res)
  }
  if (res.status === 204) {
    return undefined as T
  }
  return (await res.json()) as T
}

import { create } from 'zustand'
import { apiFetch, parseErrorResponse, refreshAccessToken, setAccessToken, API_BASE } from '../lib/api'
import type { User } from '../types'

type AuthStatus = 'loading' | 'authenticated' | 'guest'

interface AuthResponse {
  user: User
  access_token: string
  token_type: string
  expires_in: number
}

interface AuthState {
  user: User | null
  status: AuthStatus
  bootstrap: () => Promise<void>
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, displayName: string) => Promise<void>
  logout: () => Promise<void>
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  status: 'loading',

  bootstrap: async () => {
    const token = await refreshAccessToken()
    if (!token) {
      set({ user: null, status: 'guest' })
      return
    }
    try {
      const user = await apiFetch<User>('/auth/me')
      set({ user, status: 'authenticated' })
    } catch {
      setAccessToken(null)
      set({ user: null, status: 'guest' })
    }
  },

  login: async (email, password) => {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    })
    if (!res.ok) {
      throw await parseErrorResponse(res)
    }
    const data = (await res.json()) as AuthResponse
    setAccessToken(data.access_token)
    set({ user: data.user, status: 'authenticated' })
  },

  register: async (email, password, displayName) => {
    const res = await fetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email,
        password,
        display_name: displayName.trim() || null,
      }),
    })
    if (!res.ok) {
      throw await parseErrorResponse(res)
    }
    const data = (await res.json()) as AuthResponse
    setAccessToken(data.access_token)
    set({ user: data.user, status: 'authenticated' })
  },

  logout: async () => {
    try {
      await fetch(`${API_BASE}/auth/logout`, { method: 'POST', credentials: 'include' })
    } catch {
      // 忽略网络错误，本地状态仍然清理
    }
    setAccessToken(null)
    set({ user: null, status: 'guest' })
  },
}))

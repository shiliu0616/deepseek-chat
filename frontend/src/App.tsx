import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import AuthPage from './pages/AuthPage'
import { useAuthStore } from './stores/auth'

function LoadingScreen() {
  return (
    <div className="boot-screen">
      <div className="brand-mark big">
        <span>DS</span>
      </div>
      <p>正在加载…</p>
    </div>
  )
}

function Protected({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((s) => s.status)
  if (status === 'loading') return <LoadingScreen />
  if (status !== 'authenticated') return <Navigate to="/login" replace />
  return <>{children}</>
}

function GuestOnly({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((s) => s.status)
  if (status === 'loading') return <LoadingScreen />
  if (status === 'authenticated') return <Navigate to="/" replace />
  return <>{children}</>
}

function PlaceholderChat() {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()
  return (
    <div className="boot-screen">
      <h1>你好，{user?.display_name}</h1>
      <p>登录成功，聊天功能开发中…</p>
      <button
        className="primary-button"
        style={{ maxWidth: 160 }}
        onClick={async () => {
          await logout()
          navigate('/login')
        }}
      >
        退出登录
      </button>
    </div>
  )
}

export default function App() {
  const bootstrap = useAuthStore((s) => s.bootstrap)
  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={
            <GuestOnly>
              <AuthPage mode="login" />
            </GuestOnly>
          }
        />
        <Route
          path="/register"
          element={
            <GuestOnly>
              <AuthPage mode="register" />
            </GuestOnly>
          }
        />
        <Route
          path="/*"
          element={
            <Protected>
              <PlaceholderChat />
            </Protected>
          }
        />
      </Routes>
    </BrowserRouter>
  )
}

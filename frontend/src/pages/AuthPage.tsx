import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, Lock, Mail, Sparkles, User as UserIcon } from 'lucide-react'
import { useAuthStore } from '../stores/auth'
import { ApiError } from '../lib/api'

interface AuthPageProps {
  mode: 'login' | 'register'
}

export default function AuthPage({ mode }: AuthPageProps) {
  const navigate = useNavigate()
  const login = useAuthStore((s) => s.login)
  const register = useAuthStore((s) => s.register)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const isRegister = mode === 'register'

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!email.trim()) {
      setError('请输入邮箱')
      return
    }
    if (!password) {
      setError('请输入密码')
      return
    }
    if (isRegister) {
      if (password.length < 8) {
        setError('密码长度至少为 8 位')
        return
      }
      if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        setError('密码必须同时包含字母和数字')
        return
      }
    }

    setLoading(true)
    try {
      if (isRegister) {
        await register(email.trim(), password, displayName)
      } else {
        await login(email.trim(), password)
      }
      navigate('/', { replace: true })
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError('网络异常，请稍后重试')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-orb auth-orb-one" />
      <div className="auth-orb auth-orb-two" />

      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-mark">
            <Sparkles size={22} />
          </div>
          <span>DeepSeek Chat</span>
        </div>

        <div className="auth-heading">
          <h1>{isRegister ? '创建账号' : '欢迎回来'}</h1>
          <p>{isRegister ? '注册后即可开始与 DeepSeek 对话' : '登录以继续你的对话'}</p>
        </div>

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          {isRegister && (
            <label className="field">
              <span className="field-label">昵称</span>
              <div className="field-control">
                <UserIcon size={17} className="field-icon" />
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="可选，最多 30 个字符"
                  maxLength={30}
                  autoComplete="nickname"
                />
              </div>
            </label>
          )}

          <label className="field">
            <span className="field-label">邮箱</span>
            <div className="field-control">
              <Mail size={17} className="field-icon" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                autoComplete="email"
                required
              />
            </div>
          </label>

          <label className="field">
            <span className="field-label">密码</span>
            <div className="field-control">
              <Lock size={17} className="field-icon" />
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={isRegister ? '至少 8 位，包含字母和数字' : '请输入密码'}
                autoComplete={isRegister ? 'new-password' : 'current-password'}
                required
              />
              <button
                type="button"
                className="field-action"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? '隐藏密码' : '显示密码'}
              >
                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
              </button>
            </div>
          </label>

          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}

          <button type="submit" className="primary-button" disabled={loading}>
            {loading ? '请稍候…' : isRegister ? '注册并登录' : '登录'}
            {!loading && <ArrowRight size={17} />}
          </button>
        </form>

        <p className="auth-switch">
          {isRegister ? '已有账号？' : '还没有账号？'}
          <Link to={isRegister ? '/login' : '/register'}>
            {isRegister ? '去登录' : '立即注册'}
          </Link>
        </p>
      </div>
    </div>
  )
}

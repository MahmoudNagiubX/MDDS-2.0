import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { api, ApiError } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [onboardingPending, setOnboardingPending] = useState(false)

  useEffect(() => {
    let active = true
    api.get('/auth/me').then((result) => {
      if (active) setUser(result.user)
    }).catch((error) => {
      if (active && !(error instanceof ApiError && error.status === 401)) setUser(null)
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  const value = useMemo(() => ({
    user,
    loading,
    async register(details) {
      const result = await api.post('/auth/register', details)
      setOnboardingPending(true)
      return result
    },
    async login(identifier, password) {
      const result = await api.post('/auth/login', { identifier, password })
      api.clearCsrf()
      setUser(result.user)
      return result.user
    },
    async logout() {
      await api.post('/auth/logout', {})
      api.clearCsrf()
      setUser(null)
    },
    async refreshUser() {
      const result = await api.get('/auth/me')
      setUser(result.user)
      return result.user
    },
    completeOnboarding() { setOnboardingPending(false) },
    onboardingPending,
  }), [user, loading, onboardingPending])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}

import { createContext, useContext, useState, useEffect } from 'react'
import type { ReactNode } from 'react'
import type { User } from '../types'
import { me } from '../api/auth'

interface AuthCtx {
  user: User | null
  token: string | null
  setToken: (t: string | null) => void
  loading: boolean
}

const Ctx = createContext<AuthCtx>({ user: null, token: null, setToken: () => {}, loading: true })

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() => localStorage.getItem('lg_token'))
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const setToken = (t: string | null) => {
    if (t) localStorage.setItem('lg_token', t)
    else localStorage.removeItem('lg_token')
    setTokenState(t)
  }

  useEffect(() => {
    if (!token) { setLoading(false); return }
    me().then(setUser).catch(() => setToken(null)).finally(() => setLoading(false))
  }, [token])

  return <Ctx.Provider value={{ user, token, setToken, loading }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)

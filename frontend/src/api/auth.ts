import api from './client'
import type { TokenOut, User } from '../types'

export const register = (email: string, full_name: string, password: string) =>
  api.post<TokenOut>('/auth/register', { email, full_name, password }).then((r) => r.data)

export const login = (email: string, password: string) => {
  const form = new URLSearchParams({ username: email, password })
  return api.post<TokenOut>('/auth/login', form, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  }).then((r) => r.data)
}

export const me = () => api.get<User>('/auth/me').then((r) => r.data)

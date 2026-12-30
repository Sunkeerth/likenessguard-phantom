import { Outlet, Navigate } from 'react-router-dom'
import Sidebar from './Sidebar'
import ChatWidget from '../ui/ChatWidget'
import { useAuth } from '../../contexts/AuthContext'

export default function Layout() {
  const { token, loading } = useAuth()
  if (loading) return <div className="flex h-screen items-center justify-center"><div className="w-8 h-8 border-4 border-brand-500 border-t-transparent rounded-full animate-spin" /></div>
  if (!token) return <Navigate to="/login" replace />
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 ml-64 min-h-screen bg-slate-50">
        <Outlet />
      </main>
      <ChatWidget />
    </div>
  )
}

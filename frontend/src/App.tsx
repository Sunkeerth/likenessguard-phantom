import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Toaster } from 'react-hot-toast'
import { AuthProvider } from './contexts/AuthContext'
import Layout from './components/layout/Layout'
import Landing from './pages/Landing'
import Login from './pages/Login'
import Register from './pages/Register'
import Dashboard from './pages/Dashboard'
import Cases from './pages/Cases'
import CaseDetail from './pages/CaseDetail'
import Originals from './pages/Originals'
import ScanUpload from './pages/ScanUpload'
import Partners from './pages/Partners'
import Protect from './pages/Protect'
import AIRequests from './pages/AIRequests'
import UsageRequests from './pages/UsageRequests'
import Agent from './pages/Agent'
import Admin from './pages/Admin'

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 30_000 } } })

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route element={<Layout />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/cases" element={<Cases />} />
              <Route path="/cases/:id" element={<CaseDetail />} />
              <Route path="/originals" element={<Originals />} />
              <Route path="/scan" element={<ScanUpload />} />
              <Route path="/protect" element={<Protect />} />
              <Route path="/partners" element={<Partners />} />
              <Route path="/ai-requests" element={<AIRequests />} />
              <Route path="/usage-requests" element={<UsageRequests />} />
              <Route path="/agent" element={<Agent />} />
              <Route path="/admin" element={<Admin />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
        <Toaster position="top-right" toastOptions={{ style: { fontSize: '14px' } }} />
      </AuthProvider>
    </QueryClientProvider>
  )
}

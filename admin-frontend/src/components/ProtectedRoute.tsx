import { Spin } from 'antd'
import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.tsx'

export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, mustChangePassword, loading } = useAuth()

  if (loading) {
    return (
      <div className="auth-screen">
        <Spin size="large" />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  if (mustChangePassword) {
    return <Navigate to="/change-password" replace />
  }

  return children
}

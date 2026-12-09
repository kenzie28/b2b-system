import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  ApiError,
  changePasswordRequest,
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
  type B2bUser,
} from './api.ts'

interface AuthContextValue {
  user: B2bUser | null
  loading: boolean
  isAuthenticated: boolean
  mustChangePassword: boolean
  login: (karyawanId: string, password: string) => Promise<void>
  changePassword: (newPassword: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<B2bUser | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    fetchCurrentUser()
      .then((current) => {
        if (!cancelled) {
          setUser(current)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setUser(null)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(async (karyawanId: string, password: string) => {
    const current = await loginRequest(karyawanId, password)
    setUser(current)
  }, [])

  const changePassword = useCallback(async (newPassword: string) => {
    try {
      const current = await changePasswordRequest(newPassword)
      setUser(current)
    } catch (error: unknown) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        setUser(null)
      }
      throw error
    }
  }, [])

  const logout = useCallback(async () => {
    await logoutRequest()
    setUser(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      isAuthenticated: user !== null,
      mustChangePassword: user?.must_change_password ?? false,
      login,
      changePassword,
      logout,
    }),
    [user, loading, login, changePassword, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}

import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { authApi } from '../api/api'

const AuthContext = createContext(null)

export const ROLE_HOME = {
  CUSTOMER: '/restaurants',
  RESTAURANT_ADMIN: '/restaurant',
  DELIVERY_PARTNER: '/delivery',
  SYSTEM_ADMIN: '/admin',
}

export const ROLE_LABEL = {
  CUSTOMER: 'Customer',
  RESTAURANT_ADMIN: 'Restaurant',
  DELIVERY_PARTNER: 'Delivery partner',
  SYSTEM_ADMIN: 'Administrator',
}

function readUser() {
  try {
    return JSON.parse(localStorage.getItem('ff_user'))
  } catch {
    return null
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readUser)
  const [token, setToken] = useState(() => localStorage.getItem('ff_token'))

  const login = useCallback(async (email, password) => {
    const res = await authApi.login(email, password)
    localStorage.setItem('ff_token', res.access_token)
    localStorage.setItem('ff_user', JSON.stringify(res.user))
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('ff_token')
    localStorage.removeItem('ff_user')
    setToken(null)
    setUser(null)
  }, [])

  const updateUser = useCallback((u) => {
    localStorage.setItem('ff_user', JSON.stringify(u))
    setUser(u)
  }, [])

  const value = useMemo(() => ({ user, token, isAuthenticated: !!token, login, logout, updateUser }), [user, token, login, logout, updateUser])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)

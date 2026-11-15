import axios from 'axios'

// Every request goes to the Nginx API Gateway (same origin, /api/...).
const client = axios.create({ baseURL: '/api', timeout: 30000 })

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('ff_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

client.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401 && localStorage.getItem('ff_token')) {
      localStorage.removeItem('ff_token')
      localStorage.removeItem('ff_user')
      if (!window.location.pathname.includes('login')) window.location.href = '/login?expired=1'
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error, fallback = 'Something went wrong') {
  const data = error?.response?.data
  if (!data) return error?.message === 'Network Error' ? 'Cannot reach the server' : fallback
  const d = data.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((e) => `${e.loc?.slice(-1)[0] ?? ''}: ${e.msg}`).join(', ')
  if (d && typeof d === 'object') return d.message || d.detail || JSON.stringify(d)
  return fallback
}

export default client

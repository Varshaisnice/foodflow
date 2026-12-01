// Auth is kept per tab (sessionStorage) so several roles can be logged in at
// once in different tabs without overwriting each other's token. localStorage
// holds the most recent login so a freshly opened tab starts logged in.
const KEYS = ['ff_token', 'ff_user']

// A new tab has an empty sessionStorage: adopt the last login once, then keep it.
for (const k of KEYS) {
  const v = localStorage.getItem(k)
  if (sessionStorage.getItem(k) === null && v !== null) sessionStorage.setItem(k, v)
}

export const getAuth = (key) => sessionStorage.getItem(key)

export function setAuth(key, value) {
  sessionStorage.setItem(key, value)
  localStorage.setItem(key, value)
}

export function clearAuth() {
  for (const k of KEYS) {
    sessionStorage.removeItem(k)
    localStorage.removeItem(k)
  }
}

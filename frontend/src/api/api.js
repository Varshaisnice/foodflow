import client from './client'

const data = (p) => p.then((r) => r.data)

export const authApi = {
  register: (body) => data(client.post('/auth/register', body)),
  login: (email, password) => data(client.post('/auth/login', { email, password })),
  me: () => data(client.get('/auth/me')),
}

export const usersApi = {
  profile: () => data(client.get('/users/me/profile')),
  updateProfile: (body) => data(client.put('/users/me/profile', body)),
  addresses: () => data(client.get('/users/me/addresses')),
  addAddress: (body) => data(client.post('/users/me/addresses', body)),
  updateAddress: (id, body) => data(client.put(`/users/me/addresses/${id}`, body)),
  deleteAddress: (id) => data(client.delete(`/users/me/addresses/${id}`)),
  list: (params) => data(client.get('/users', { params })),
  setStatus: (id, is_active) => data(client.patch(`/users/${id}/status`, { is_active })),
  stats: () => data(client.get('/users/stats')),
}

export const restaurantsApi = {
  list: (params) => data(client.get('/restaurants', { params })),
  cuisines: () => data(client.get('/restaurants/cuisines')),
  get: (id) => data(client.get(`/restaurants/${id}`)),
  menu: (id, includeUnavailable = false) => data(client.get(`/restaurants/${id}/menu`, { params: { include_unavailable: includeUnavailable } })),
  mine: () => data(client.get('/restaurants/mine')),
  create: (body) => data(client.post('/restaurants', body)),
  update: (id, body) => data(client.put(`/restaurants/${id}`, body)),
  setOpen: (id, is_open) => data(client.patch(`/restaurants/${id}/operating-status`, { is_open })),
  setActive: (id, is_active) => data(client.patch(`/restaurants/${id}/active`, { is_active })),
  adminAll: () => data(client.get('/restaurants/admin/all')),
  adminStats: () => data(client.get('/restaurants/admin/stats')),
  categories: (id) => data(client.get(`/restaurants/${id}/categories`)),
  addCategory: (id, body) => data(client.post(`/restaurants/${id}/categories`, body)),
  deleteCategory: (id, cid) => data(client.delete(`/restaurants/${id}/categories/${cid}`)),
  addItem: (id, body) => data(client.post(`/restaurants/${id}/menu`, body)),
  updateItem: (id, itemId, body) => data(client.put(`/restaurants/${id}/menu/${itemId}`, body)),
  setItemAvailability: (id, itemId, is_available) => data(client.patch(`/restaurants/${id}/menu/${itemId}/availability`, { is_available })),
  deleteItem: (id, itemId) => data(client.delete(`/restaurants/${id}/menu/${itemId}`)),
}

export const inventoryApi = {
  forRestaurant: (id) => data(client.get(`/inventory/restaurant/${id}`)),
  manage: (id) => data(client.get(`/inventory/manage/restaurant/${id}`)),
  setStock: (menuItemId, quantity_available, low_stock_threshold = 5) =>
    data(client.put(`/inventory/items/${menuItemId}`, { quantity_available, low_stock_threshold })),
}

export const ordersApi = {
  create: (body) => data(client.post('/orders', body)),
  my: () => data(client.get('/orders/my')),
  get: (id) => data(client.get(`/orders/${id}`)),
  pay: (id, body) => data(client.post(`/orders/${id}/pay`, body)),
  cancel: (id, reason) => data(client.post(`/orders/${id}/cancel`, { reason })),
  review: (id, rating, review) => data(client.post(`/orders/${id}/review`, { rating, review })),
  incoming: (scope = 'active') => data(client.get('/orders/restaurant/incoming', { params: { scope } })),
  restaurantStats: () => data(client.get('/orders/restaurant/stats')),
  updateStatus: (id, status, note) => data(client.patch(`/orders/${id}/status`, { status, note })),
  adminAll: (status) => data(client.get('/orders/admin/all', { params: status ? { status } : {} })),
  adminStats: () => data(client.get('/orders/admin/stats')),
}

export const paymentsApi = {
  forOrder: (orderId) => data(client.get(`/payments/order/${orderId}`)),
  adminStats: () => data(client.get('/payments/admin/stats')),
}

export const deliveriesApi = {
  me: () => data(client.get('/deliveries/partners/me')),
  updateMe: (body) => data(client.put('/deliveries/partners/me', body)),
  setAvailability: (is_available) => data(client.patch('/deliveries/partners/me/availability', { is_available })),
  assigned: () => data(client.get('/deliveries/assigned')),
  history: () => data(client.get('/deliveries/history')),
  updateStatus: (id, status) => data(client.patch(`/deliveries/${id}/status`, { status })),
  decline: (id) => data(client.post(`/deliveries/${id}/decline`)),
  forOrder: (orderId) => data(client.get(`/deliveries/order/${orderId}`)),
  adminPartners: () => data(client.get('/deliveries/admin/partners')),
  setPartnerActive: (id, is_active) => data(client.patch(`/deliveries/admin/partners/${id}/active`, { is_active })),
  adminStats: () => data(client.get('/deliveries/admin/stats')),
}

export const notificationsApi = {
  list: (unreadOnly = false) => data(client.get('/notifications', { params: { unread_only: unreadOnly } })),
  unreadCount: () => data(client.get('/notifications/unread-count')),
  markRead: (id) => data(client.patch(`/notifications/${id}/read`)),
  readAll: () => data(client.post('/notifications/read-all')),
  preferences: () => data(client.get('/notifications/preferences')),
  setPreferences: (body) => data(client.put('/notifications/preferences', body)),
}

import { createContext, useContext, useEffect, useMemo, useState } from 'react'

const CartContext = createContext(null)
const EMPTY = { restaurant: null, items: {} }

function load() {
  try {
    return JSON.parse(localStorage.getItem('ff_cart')) || EMPTY
  } catch {
    return EMPTY
  }
}

export function CartProvider({ children }) {
  const [cart, setCart] = useState(load)

  useEffect(() => localStorage.setItem('ff_cart', JSON.stringify(cart)), [cart])

  const value = useMemo(() => {
    const lines = Object.values(cart.items)
    const count = lines.reduce((n, l) => n + l.quantity, 0)
    const subtotal = lines.reduce((s, l) => s + Number(l.item.price) * l.quantity, 0)

    /** Returns false if the item is from another restaurant and the user declined to switch. */
    const add = (restaurant, item) => {
      if (cart.restaurant && cart.restaurant.id !== restaurant.id) {
        if (!window.confirm(`Your cart has items from ${cart.restaurant.name}. Start a new cart from ${restaurant.name}?`)) return false
        setCart({ restaurant: pick(restaurant), items: { [item.id]: { item, quantity: 1 } } })
        return true
      }
      setCart((c) => {
        const existing = c.items[item.id]
        return { restaurant: pick(restaurant), items: { ...c.items, [item.id]: { item, quantity: (existing?.quantity || 0) + 1 } } }
      })
      return true
    }
    const setQuantity = (itemId, quantity) =>
      setCart((c) => {
        const items = { ...c.items }
        if (quantity <= 0) delete items[itemId]
        else items[itemId] = { ...items[itemId], quantity }
        return Object.keys(items).length ? { ...c, items } : EMPTY
      })
    const clear = () => setCart(EMPTY)
    const quantityOf = (itemId) => cart.items[itemId]?.quantity || 0

    return { restaurant: cart.restaurant, lines, count, subtotal, add, setQuantity, clear, quantityOf }
  }, [cart])

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>
}

const pick = (r) => ({ id: r.id, name: r.name, delivery_fee: Number(r.delivery_fee), is_open: r.is_open })

export const useCart = () => useContext(CartContext)

import { Link, useNavigate } from 'react-router-dom'
import { Empty, PageHeader, inr } from '../../components/ui'
import { useCart } from '../../context/CartContext'

export default function Cart() {
  const cart = useCart()
  const navigate = useNavigate()
  if (cart.count === 0) return <Empty icon="🛒" title="Your cart is empty"><Link to="/restaurants" className="btn-primary mt-4">Browse restaurants</Link></Empty>

  const fee = cart.restaurant?.delivery_fee || 0
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Your cart" subtitle={`From ${cart.restaurant.name}`} actions={<button className="btn-ghost" onClick={cart.clear}>Clear cart</button>} />
      <div className="card divide-y divide-ink-100">
        {cart.lines.map(({ item, quantity }) => (
          <div key={item.id} className="flex items-center gap-4 p-4">
            <div className="flex-1">
              <div className="font-semibold">{item.name}</div>
              <div className="text-sm text-ink-500">{inr(item.price)} each</div>
            </div>
            <div className="flex items-center rounded-xl border border-ink-300">
              <button className="px-3 py-1.5 font-bold" onClick={() => cart.setQuantity(item.id, quantity - 1)}>−</button>
              <span className="w-6 text-center text-sm font-bold">{quantity}</span>
              <button className="px-3 py-1.5 font-bold" onClick={() => cart.setQuantity(item.id, quantity + 1)}>+</button>
            </div>
            <div className="w-24 text-right font-semibold">{inr(item.price * quantity)}</div>
          </div>
        ))}
      </div>
      <div className="card mt-6 space-y-2 p-5 text-sm">
        <div className="flex justify-between"><span>Subtotal</span><span>{inr(cart.subtotal)}</span></div>
        <div className="flex justify-between"><span>Delivery fee</span><span>{inr(fee)}</span></div>
        <div className="flex justify-between text-ink-500"><span>Taxes</span><span>calculated at checkout</span></div>
        <button className="btn-primary mt-3 w-full py-3 text-base" onClick={() => navigate('/checkout')}>Proceed to checkout</button>
      </div>
    </div>
  )
}

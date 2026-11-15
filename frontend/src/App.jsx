import { Link, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import Landing from './pages/Landing'
import Login from './pages/Login'
import Register from './pages/Register'
import Notifications from './pages/Notifications'
import Restaurants from './pages/customer/Restaurants'
import RestaurantDetail from './pages/customer/RestaurantDetail'
import Cart from './pages/customer/Cart'
import Checkout from './pages/customer/Checkout'
import Payment from './pages/customer/Payment'
import OrderTracking from './pages/customer/OrderTracking'
import OrderHistory from './pages/customer/OrderHistory'
import Profile from './pages/customer/Profile'
import RestaurantOverview from './pages/restaurant/Overview'
import MenuManagement from './pages/restaurant/MenuManagement'
import IncomingOrders from './pages/restaurant/IncomingOrders'
import RestaurantHistory from './pages/restaurant/History'
import DeliveryAssigned from './pages/delivery/Assigned'
import DeliveryCompleted from './pages/delivery/Completed'
import DeliveryProfile from './pages/delivery/Profile'
import AdminOverview from './pages/admin/Overview'
import AdminUsers from './pages/admin/Users'
import AdminRestaurants from './pages/admin/Restaurants'
import AdminPartners from './pages/admin/Partners'
import AdminOrders from './pages/admin/Orders'

const C = ['CUSTOMER']
const R = ['RESTAURANT_ADMIN']
const D = ['DELIVERY_PARTNER']
const A = ['SYSTEM_ADMIN']

const guard = (roles, el) => <ProtectedRoute roles={roles}>{el}</ProtectedRoute>

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/restaurant/login" element={<Login portal="RESTAURANT_ADMIN" />} />
        <Route path="/delivery/login" element={<Login portal="DELIVERY_PARTNER" />} />
        <Route path="/admin/login" element={<Login portal="SYSTEM_ADMIN" />} />
        <Route path="/register" element={<Register />} />

        {/* Customer */}
        <Route path="/restaurants" element={<Restaurants />} />
        <Route path="/restaurants/:id" element={<RestaurantDetail />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={guard(C, <Checkout />)} />
        <Route path="/orders" element={guard(C, <OrderHistory />)} />
        <Route path="/orders/:id" element={guard(C, <OrderTracking />)} />
        <Route path="/orders/:id/pay" element={guard(C, <Payment />)} />
        <Route path="/profile" element={guard(C, <Profile />)} />

        {/* Restaurant */}
        <Route path="/restaurant" element={guard(R, <RestaurantOverview />)} />
        <Route path="/restaurant/menu" element={guard(R, <MenuManagement />)} />
        <Route path="/restaurant/orders" element={guard(R, <IncomingOrders />)} />
        <Route path="/restaurant/history" element={guard(R, <RestaurantHistory />)} />

        {/* Delivery partner */}
        <Route path="/delivery" element={guard(D, <DeliveryAssigned />)} />
        <Route path="/delivery/completed" element={guard(D, <DeliveryCompleted />)} />
        <Route path="/delivery/profile" element={guard(D, <DeliveryProfile />)} />

        {/* System admin */}
        <Route path="/admin" element={guard(A, <AdminOverview />)} />
        <Route path="/admin/users" element={guard(A, <AdminUsers />)} />
        <Route path="/admin/restaurants" element={guard(A, <AdminRestaurants />)} />
        <Route path="/admin/partners" element={guard(A, <AdminPartners />)} />
        <Route path="/admin/orders" element={guard(A, <AdminOrders />)} />

        <Route path="/notifications" element={guard(null, <Notifications />)} />
        <Route path="/unauthorized" element={<Message icon="🔒" title="Not allowed" text="Your role does not have access to that dashboard." />} />
        <Route path="*" element={<Message icon="🧭" title="Page not found" text="That page does not exist." />} />
      </Route>
    </Routes>
  )
}

function Message({ icon, title, text }) {
  return (
    <div className="card mx-auto max-w-md px-6 py-14 text-center">
      <div className="text-5xl">{icon}</div>
      <h1 className="mt-4 text-xl font-bold">{title}</h1>
      <p className="mt-1 text-sm text-ink-500">{text}</p>
      <Link to="/" className="btn-primary mt-6">Go home</Link>
    </div>
  )
}

import { useCallback, useEffect, useMemo, useState } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api'
import { AuthContext, useAuth } from './auth'
import Admin from './pages/Admin'
import Bookings from './pages/Bookings'
import Face from './pages/Face'
import Home from './pages/Home'
import { Login, Register, Verify } from './pages/Login'
import Pay from './pages/Pay'
import PayCheck from './pages/PayCheck'
import PiAdmin from './pages/PiAdmin'
import Rooms from './pages/Rooms'
import Icon from './ui/Icon'
import IdleGuard from './ui/IdleGuard'
import { Skeleton } from './ui/parts'
import UiProvider from './ui/UiProvider'

const LINKS = [['/', 'home', 'Home'], ['/book', 'book', 'Book'], ['/bookings', 'list', 'My bookings'], ['/face', 'face', 'My face']]

function Layout() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const links = user?.is_admin ? [...LINKS, ['/admin', 'admin', 'Admin']] : LINKS
  return (
    <>
      <a className="skip" href="#content">Skip to the content</a>
      <header className="top">
        <Link to="/" className="brand">
          <img src="/upm-logo.webp" alt="Universiti Putra Malaysia" width="523" height="240" />
          <span>Discussion Rooms</span>
        </Link>
        {user && (
          <>
            <nav aria-label="Main">
              {links.map(([to, icon, text]) => (
                <NavLink key={to} to={to} end={to === '/'}><Icon name={icon} size={22} /><span>{text}</span></NavLink>
              ))}
            </nav>
            <button className="logout" onClick={() => logout()}><Icon name="logout" /><span>Log out</span></button>
          </>
        )}
      </header>
      <main id="content" key={pathname} className={user ? 'with-menu' : ''}><Outlet /></main>
      {user && <IdleGuard />}
    </>
  )
}

function Private({ admin = false, needsFace = false }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />
  if (admin && !user.is_admin) return <Navigate to="/" replace />
  if (needsFace && !user.has_face) return <Navigate to="/face" replace />
  return <Outlet />
}

export default function App() {
  const [user, setUser] = useState(undefined)
  const [offline, setOffline] = useState(false)
  const start = useCallback(() => {
    api.get('/auth/csrf/').then(
      (response) => { setOffline(false); setUser(response.data.user) },
      () => setOffline(true),
    )
  }, [])
  useEffect(start, [start])

  // Why the login page is shown, if the user did not ask for it
  const [reason, setReason] = useState('')
  const logout = useCallback((why = '') => {
    api.post('/auth/logout/').catch(() => {}).finally(() => { setReason(why); setUser(null) })
  }, [])
  useEffect(() => {
    // 401 = the server ended the login
    const id = api.interceptors.response.use(null, (error) => {
      if (error.response?.status === 401) {
        setReason((old) => old || 'Your login has ended. Please log in again.')
        setUser(null)
      }
      return Promise.reject(error)
    })
    return () => api.interceptors.response.eject(id)
  }, [])
  const auth = useMemo(() => ({ user, setUser, logout, reason, setReason }), [user, logout, reason])

  if (user === undefined) {
    return (
      <main>
        {offline ? (
          <div className="empty">
            <Icon name="alert" size={36} />
            <h1>The server does not answer</h1>
            <p>Check your internet connection, then try again.</p>
            <button onClick={start}>Try again</button>
          </div>
        ) : <Skeleton />}
      </main>
    )
  }
  return (
    <AuthContext value={auth}>
      <UiProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
              <Route path="/verify" element={<Verify />} />
              <Route element={<Private />}>
                <Route path="/" element={<Home />} />
                <Route path="/face" element={<Face />} />
                <Route path="/bookings" element={<Bookings />} />
                <Route path="/pay/check/:payment" element={<PayCheck />} />
                <Route path="/pay/:reference" element={<Pay />} />
              </Route>
              <Route element={<Private needsFace />}>
                <Route path="/book" element={<Rooms />} />
              </Route>
              <Route element={<Private admin />}>
                <Route path="/admin" element={<Admin />} />
                <Route path="/admin/pi/:room" element={<PiAdmin />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </UiProvider>
    </AuthContext>
  )
}

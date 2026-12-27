import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api, errorText } from './api'
import { AuthContext, useAuth } from './auth'
import Admin from './pages/Admin'
import Bookings from './pages/Bookings'
import Face from './pages/Face'
import { Login, Register, Verify } from './pages/Login'
import Pay from './pages/Pay'
import Rooms from './pages/Rooms'

function Layout() {
  const { user, setUser } = useAuth()
  const logout = () => api.post('/auth/logout/').finally(() => setUser(null))
  return (
    <>
      <header className="top">
        <Link to="/" className="brand">Discussion Rooms</Link>
        {user && (
          <nav>
            <NavLink to="/" end>Book</NavLink>
            <NavLink to="/bookings">My bookings</NavLink>
            <NavLink to="/face">My face</NavLink>
            {user.is_admin && <NavLink to="/admin">Admin</NavLink>}
            <button className="link" onClick={logout}>Log out</button>
          </nav>
        )}
      </header>
      <main><Outlet /></main>
    </>
  )
}

/** Pages for logged-in users. First-time students must scan their face before anything else. */
function Private({ admin = false, needsFace = false }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (admin && !user.is_admin) return <Navigate to="/" replace />
  if (needsFace && !user.has_face) return <Navigate to={user.is_admin ? '/admin' : '/face'} replace />
  return <Outlet />
}

export default function App() {
  const [user, setUser] = useState(undefined)
  const [error, setError] = useState('')
  const start = useCallback(() => {
    api.get('/auth/csrf/').then(
      (response) => { setError(''); setUser(response.data.user) },
      (reason) => setError(errorText(reason)),
    )
  }, [])
  useEffect(start, [start])

  if (user === undefined) {
    return (
      <main>
        {error ? <><p className="error" role="alert">{error}</p><button onClick={start}>Try again</button></> : <p>Loading…</p>}
      </main>
    )
  }
  return (
    <AuthContext value={{ user, setUser }}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/verify" element={<Verify />} />
            <Route element={<Private />}>
              <Route path="/face" element={<Face />} />
              <Route path="/bookings" element={<Bookings />} />
              <Route path="/pay/:reference" element={<Pay />} />
            </Route>
            <Route element={<Private needsFace />}>
              <Route path="/" element={<Rooms />} />
            </Route>
            <Route element={<Private admin />}>
              <Route path="/admin" element={<Admin />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthContext>
  )
}

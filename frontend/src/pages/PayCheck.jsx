import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, errorText } from '../api'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { usePay } from '../usePay'

const TRIES = 8 // then stop waiting and show the buttons

/** The student comes back here from GrabPay. Django asks Stripe whether the deposit is really paid. */
export default function PayCheck() {
  const { payment } = useParams()
  const navigate = useNavigate()
  const pay = usePay()
  const { toast } = useUi()
  const [round, setRound] = useState(0)
  const [state, setState] = useState(null)
  const [waiting, setWaiting] = useState(true)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let timer
    let active = true
    const ask = async (left) => {
      try {
        const { data } = await api.post(`/payments/${payment}/check/`)
        if (!active) return
        setProblem('')
        if (data.status === 'SUCCESS') {
          toast('Paid. Your room is booked.')
          navigate('/', { replace: true })
          return
        }
        setState(data)
        if (data.status !== 'PENDING') left = 0
      } catch (reason) {
        if (!active) return
        setProblem(errorText(reason))
        if (reason.response?.status === 404) left = 0
      }
      if (left > 0) timer = setTimeout(ask, 2500, left - 1)
      else setWaiting(false)
    }
    ask(TRIES)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [payment, round, navigate, toast])

  const again = async () => {
    setBusy(true)
    try {
      await pay(state.booking)
    } catch (reason) {
      setProblem(errorText(reason))
      setBusy(false)
    }
  }
  const check = () => {
    setWaiting(true)
    setRound(round + 1)
  }

  if (waiting) {
    return (
      <div className="card stack narrow">
        <title>Checking your payment – Discussion Rooms</title>
        <h1>Checking your payment</h1>
        <p role="status">This takes a few seconds. Please keep this page open.</p>
        <div className="skeleton" />
      </div>
    )
  }
  const open = state?.booking_status === 'PENDING_PAYMENT'
  const returned = ['REFUND_PENDING', 'REFUNDED', 'REFUND_FAILED'].includes(state?.status)
  const [title, text] = !state ? ['We could not check your payment', 'If you paid, your booking is confirmed by itself in a moment.']
    : returned ? ['The payment came too late', 'The room is no longer kept for you. Your deposit goes back to your GrabPay wallet.']
    : !open ? ['This booking is closed', 'You were not charged. Book again to get a room.']
    : state.status === 'PENDING' ? ['We have not received your payment', 'If you did not finish in GrabPay, pay again. The room is still kept for you for a few minutes.']
    : ['You did not pay', 'GrabPay did not take any money. The room is still kept for you for a few minutes.']
  return (
    <div className="card stack narrow">
      <title>{`${title} – Discussion Rooms`}</title>
      <h1>{title}</h1>
      <p role="status">{text}</p>
      {problem && <p className="error" role="alert"><Icon name="alert" />{problem}</p>}
      {open && <button onClick={again} disabled={busy}>{busy ? 'Opening GrabPay…' : 'Try again'}</button>}
      {(!state || state.status === 'PENDING') && <button className="quiet" onClick={check} disabled={busy}>Check again</button>}
      {state && !open && <Link className="button" to="/book">Book a room</Link>}
      <Link className="button quiet" to="/bookings">Go to my bookings</Link>
    </div>
  )
}

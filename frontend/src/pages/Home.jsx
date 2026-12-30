import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorText } from '../api'
import { useAuth } from '../auth'
import { clock, day, money, range } from '../format'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { Countdown, Door, ErrorNote, Skeleton } from '../ui/parts'
import { useNow } from '../ui/useNow'
import { useLoad } from '../useLoad'
import { usePay } from '../usePay'

const ACTIVE = ['PENDING_PAYMENT', 'CONFIRMED', 'CHECKED_IN']

/** What the student should know and do right now. */
function moment(booking, now) {
  const { status, opens_at: opens, pay_before: payBefore, end_time: end } = booking
  if (status === 'PENDING_PAYMENT') {
    return { title: 'Pay to keep this room', to: payBefore, label: 'Time left to pay', pay: true,
      text: `${money(booking.room.deposit_amount)} deposit. You get it back if you leave the room clean.` }
  }
  if (status === 'CHECKED_IN') {
    return { title: 'You are checked in', to: end, label: 'Time left', open: true,
      text: 'Take your rubbish with you. The room is checked after you leave.' }
  }
  if (now >= new Date(opens)) {
    return { title: 'You can go in now', to: end, label: 'Your booking ends in', open: true,
      text: `Look at the door camera and blink. Check in before ${clock(end)}, or your deposit is not refundable.` }
  }
  return { title: 'Your next room', to: opens, label: 'The door opens for you in',
    text: `Come from ${clock(opens)}. If you cannot come, cancel before ${clock(booking.start_time)} to get your deposit back.` }
}

function Pass({ booking, reload }) {
  const now = useNow()
  const pay = usePay()
  const { toast } = useUi()
  const [busy, setBusy] = useState(false)
  const info = moment(booking, now)
  const over = now >= new Date(info.to)

  // The countdown reached zero: ask the server what happens next
  useEffect(() => {
    if (over) reload()
  }, [over, reload])

  const startPayment = async () => {
    setBusy(true)
    try {
      await pay(booking.id)
    } catch (reason) {
      toast(errorText(reason), 'bad')
      setBusy(false)
      reload()
    }
  }
  return (
    <section className="pass">
      <Door open={info.open} />
      <div className="pass-main">
        <h2>{info.title}</h2>
        <p className="pass-room">{booking.room.name}</p>
        <p>{day(booking.start_time)}, {range(booking.start_time, booking.end_time)} · {booking.room.location}</p>
        <p>{info.text}</p>
      </div>
      <div className="pass-side">
        <p>{info.label}</p>
        <Countdown to={info.to} />
        {info.pay
          ? <button onClick={startPayment} disabled={busy || over}>Pay with GrabPay</button>
          : <Link className="button quiet" to="/bookings">View booking</Link>}
      </div>
    </section>
  )
}

function FirstSteps({ hasFace }) {
  const steps = [['Create your account', true], ['Scan your face', hasFace], ['Book your first room', false]]
  const current = steps.findIndex(([, done]) => !done)
  return (
    <section className="first">
      <h2>{hasFace ? 'One step left' : 'Two steps to your first room'}</h2>
      <ol className="steps">
        {steps.map(([text, done], i) => (
          <li key={text} className={done ? 'done' : ''} aria-current={i === current ? 'step' : undefined}>
            <span className="dot">{done ? <Icon name="check" size={16} /> : i + 1}</span>{text}
          </li>
        ))}
      </ol>
      <Link className="button" to={hasFace ? '/book' : '/face'}>{hasFace ? 'Book a room' : 'Scan my face'}</Link>
    </section>
  )
}

export default function Home() {
  const { user } = useAuth()
  const now = useNow(15000)
  const { data: bookings, error, reload } = useLoad('/bookings/', 15000)
  const next = bookings?.filter((b) => ACTIVE.includes(b.status) && new Date(b.end_time) > now)
    .sort((a, b) => new Date(a.start_time) - new Date(b.start_time))[0]
  const isNew = !user.has_face || bookings?.length === 0

  return (
    <>
      <title>Home – Discussion Rooms</title>
      <h1>Hello, {user.name}</h1>
      <ErrorNote>{error}</ErrorNote>
      {!bookings && !error && <Skeleton rows={1} />}
      {next && <Pass key={`${next.id}-${next.status}`} booking={next} reload={reload} />}
      {bookings && isNew && <FirstSteps hasFace={user.has_face} />}
      {bookings && !next && !isNew && (
        <section className="first">
          <h2>No room booked</h2>
          <p>Rooms are open every day from 08:00 to 22:00.</p>
          <Link className="button" to="/book">Book a room</Link>
        </section>
      )}
      <section>
        <h2>At the door</h2>
        <ul className="tips">
          <li><Icon name="clock" size={26} /><div><strong>Come up to 10 minutes early</strong><p>If somebody is still inside, the door opens for you when their time is over.</p></div></li>
          <li><Icon name="eye" size={26} /><div><strong>Look and blink</strong><p>Stand about 50 cm from the camera, take off your mask, and close both eyes for a moment.</p></div></li>
          <li><Icon name="check" size={26} /><div><strong>Leave it clean</strong><p>The room is photographed before and after your booking. A clean room returns your deposit. No check-in, no refund.</p></div></li>
        </ul>
      </section>
    </>
  )
}

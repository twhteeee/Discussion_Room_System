import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorText } from '../api'
import { clock, day, isoDate, money, range } from '../format'
import { useLoad } from '../useLoad'

const MAX_HOURS = 3
const DAYS = Array.from({ length: 15 }, (_, i) => i)

function RoomRow({ room, date, picked, onPick }) {
  const { data: slots, error } = useLoad(`/rooms/${room.id}/slots/?date=${date}`, 30000)

  // First click picks an hour, a click next to it makes the booking longer
  const click = (index) => {
    if (picked) {
      const first = Math.min(picked.first, index)
      const last = Math.max(picked.last, index)
      const grows = index < picked.first || index > picked.last
      if (grows && last - first < MAX_HOURS && slots.slice(first, last + 1).every((slot) => slot.available)) {
        onPick({ room, first, last, start: slots[first].start, end: slots[last].end })
        return
      }
      if (picked.first === index && picked.last === index) {
        onPick(null)
        return
      }
    }
    onPick({ room, first: index, last: index, start: slots[index].start, end: slots[index].end })
  }

  return (
    <section className="room">
      <div>
        <h2>{room.name}</h2>
        <p>{room.location} · up to {room.capacity} people · {money(room.deposit_amount)} deposit</p>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="hours">
        {slots?.map((slot, index) => {
          const chosen = Boolean(picked) && index >= picked.first && index <= picked.last
          return (
            <button key={slot.start} type="button" disabled={!slot.available} aria-pressed={chosen}
              aria-label={`${room.name}, ${range(slot.start, slot.end)}`} onClick={() => click(index)}>
              {clock(slot.start)}
            </button>
          )
        })}
      </div>
    </section>
  )
}

export default function Rooms() {
  const navigate = useNavigate()
  const { data: rooms, error } = useLoad('/rooms/')
  const [date, setDate] = useState(isoDate())
  const [picked, setPicked] = useState(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const pick = (value) => { setPicked(value); setProblem('') }

  const book = async () => {
    setBusy(true)
    setProblem('')
    try {
      const booking = await api.post('/bookings/', { room: picked.room.id, start_time: picked.start, end_time: picked.end })
      const payment = await api.post(`/bookings/${booking.data.id}/pay/`)
      if (payment.data.url.startsWith('/')) navigate(payment.data.url)
      else window.location.assign(payment.data.url)
    } catch (reason) {
      setProblem(errorText(reason))
      setBusy(false)
    }
  }

  return (
    <>
      <h1>Book a room</h1>
      <div className="days" role="group" aria-label="Date">
        {DAYS.map((i) => {
          const value = isoDate(i)
          return (
            <button key={value} type="button" aria-pressed={value === date}
              onClick={() => { setDate(value); pick(null) }}>
              {i === 0 ? 'Today' : day(`${value}T12:00:00+08:00`)}
            </button>
          )
        })}
      </div>
      {error && <p className="error">{error}</p>}
      {rooms?.length === 0 && <p>No rooms are open for booking yet.</p>}
      {rooms?.map((room) => (
        <RoomRow key={room.id} room={room} date={date} onPick={pick} picked={picked?.room.id === room.id ? picked : null} />
      ))}
      {picked && (
        <div className="bar">
          <div>
            <strong>{picked.room.name}, {day(picked.start)}, {range(picked.start, picked.end)}</strong>
            <p>{problem
              ? <span className="error" role="alert">{problem}</span>
              : `${money(picked.room.deposit_amount)} deposit, returned if you leave the room clean`}</p>
          </div>
          <button onClick={book} disabled={busy}>Book and pay</button>
        </div>
      )}
    </>
  )
}

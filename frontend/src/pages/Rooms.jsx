import { useEffect, useState } from 'react'
import { api, errorText } from '../api'
import { clock, day, isoDate, money, range } from '../format'
import Icon from '../ui/Icon'
import { useUi } from '../ui/context'
import { Empty, ErrorNote, Skeleton } from '../ui/parts'
import { useNow } from '../ui/useNow'
import { useLoad } from '../useLoad'
import { usePay } from '../usePay'

const MAX_HOURS = 3
const LAST_START = '21:00'
const DAYS = Array.from({ length: 15 }, (_, i) => i)

function RoomRow({ room, date, picked, onPick, onLost }) {
  const now = useNow(30000)
  const { data: slots, error } = useLoad(`/rooms/${room.id}/slots/?date=${date}`, 10000)
  const lost = Boolean(picked && slots?.slice(picked.first, picked.last + 1).some((slot) => !slot.available))
  useEffect(() => {
    if (lost) onLost()
  }, [lost, onLost])

  // The first tap picks an hour, a tap next to it makes the booking longer
  const click = (index) => {
    if (picked) {
      if (index >= picked.first && index <= picked.last) {
        const [first, last] = index === picked.first ? [index + 1, picked.last] : [picked.first, index - 1]
        onPick(first > last ? null : { room, first, last, start: slots[first].start, end: slots[last].end })
        return
      }
      const [first, last] = [Math.min(picked.first, index), Math.max(picked.last, index)]
      if (last - first < MAX_HOURS && slots.slice(first, last + 1).every((slot) => slot.available)) {
        onPick({ room, first, last, start: slots[first].start, end: slots[last].end })
        return
      }
    }
    onPick({ room, first: index, last: index, start: slots[index].start, end: slots[index].end })
  }

  const coming = slots?.map((slot, index) => ({ ...slot, index })).filter((slot) => new Date(slot.start) > now)
  const free = coming?.filter((slot) => slot.available).length
  return (
    <section className={picked ? 'card room chosen' : 'card room'}>
      <div className="room-head">
        <h2>{room.name}</h2>
        {coming && <p className={free ? 'free' : ''}>{free ? `${free} ${free === 1 ? 'hour' : 'hours'} free` : 'Full'}</p>}
        <ul className="facts">
          <li><Icon name="pin" size={17} />{room.location}</li>
          <li><Icon name="people" size={17} />Up to {room.capacity}</li>
          <li>{money(room.deposit_amount)} deposit</li>
        </ul>
        {room.description && <p>{room.description}</p>}
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!slots && !error && <Skeleton rows={1} />}
      {coming?.length === 0 && <p>No hours left on this day. Choose another day.</p>}
      <div className="hours">
        {coming?.map((slot) => {
          const chosen = Boolean(picked) && slot.index >= picked.first && slot.index <= picked.last
          return (
            <button key={slot.start} type="button" disabled={!slot.available} aria-pressed={chosen}
              aria-label={`${range(slot.start, slot.end)}${slot.available ? '' : ', taken'}`} onClick={() => click(slot.index)}>
              <span>{clock(slot.start)}</span>
              <small>{chosen ? <><Icon name="check" size={13} />Picked</> : slot.available ? 'Free' : 'Taken'}</small>
            </button>
          )
        })}
      </div>
    </section>
  )
}

export default function Rooms() {
  const pay = usePay()
  const { toast } = useUi()
  const { data: rooms, error } = useLoad('/rooms/', 60000)
  // After the last hour of today has started, begin with tomorrow
  const [date, setDate] = useState(() => isoDate(clock(Date.now()) >= LAST_START ? 1 : 0))
  const [people, setPeople] = useState(1)
  const [picked, setPicked] = useState(null)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const pick = (value) => { setPicked(value); setProblem('') }
  const [lose] = useState(() => () => {
    setPicked(null)
    toast('Somebody just booked that time. Please choose another.', 'bad')
  })

  const largest = Math.max(1, ...(rooms ?? []).map((room) => room.capacity))
  const fitting = rooms?.filter((room) => room.capacity >= people)
  const changePeople = (value) => {
    setPeople(value)
    if (picked && picked.room.capacity < value) pick(null)
  }

  const book = async () => {
    setBusy(true)
    setProblem('')
    try {
      const booking = await api.post('/bookings/', { room: picked.room.id, start_time: picked.start, end_time: picked.end })
      await pay(booking.data.id)
    } catch (reason) {
      setProblem(errorText(reason))
      setBusy(false)
    }
  }

  const hours = picked && picked.last - picked.first + 1
  return (
    <>
      <title>Book a room – Discussion Rooms</title>
      <h1>Book a room</h1>
      <div className="days" role="group" aria-label="Day">
        {DAYS.map((i) => {
          const value = isoDate(i)
          const [weekday, ...rest] = day(`${value}T12:00:00+08:00`).split(' ')
          return (
            <button key={value} type="button" aria-pressed={value === date} onClick={() => { setDate(value); pick(null) }}>
              <small>{i === 0 ? 'Today' : weekday.replace(',', '')}</small>{rest.join(' ')}
            </button>
          )
        })}
      </div>
      <div className="people">
        <span id="people">How many people?</span>
        <div className="stepper" role="group" aria-labelledby="people">
          <button type="button" aria-label="Fewer people" disabled={people <= 1} onClick={() => changePeople(people - 1)}><Icon name="minus" /></button>
          <output aria-live="polite">{people}</output>
          <button type="button" aria-label="More people" disabled={people >= largest} onClick={() => changePeople(people + 1)}><Icon name="plus" /></button>
        </div>
        <p>Tap up to {MAX_HOURS} hours next to each other.</p>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!rooms && !error && <Skeleton />}
      {rooms?.length === 0 && <Empty icon="door" title="No rooms yet"><p>An admin has not opened any rooms for booking.</p></Empty>}
      {fitting?.map((room) => (
        <RoomRow key={`${room.id}-${date}`} room={room} date={date} onPick={pick} onLost={lose}
          picked={picked?.room.id === room.id ? picked : null} />
      ))}
      {picked && (
        <div className="bar">
          <div>
            <strong>{picked.room.name}, {range(picked.start, picked.end)}</strong>
            {problem ? <ErrorNote>{problem}</ErrorNote>
              : <p>{day(picked.start)}, {hours} {hours === 1 ? 'hour' : 'hours'} · {money(picked.room.deposit_amount)} deposit, returned if the room is clean. If you do not check in or cancel before {clock(picked.start)}, it is not refundable.</p>}
          </div>
          <button onClick={book} disabled={busy}>{busy ? 'Booking…' : 'Book and pay'}</button>
        </div>
      )}
    </>
  )
}

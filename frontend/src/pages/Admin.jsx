import { useState } from 'react'
import { api, errorText } from '../api'
import { clock, clockSeconds, day, range } from '../format'
import { useLoad } from '../useLoad'

const DOOR = { OPENED: ['Opened', 'good'], FAILED: ['Lock failed', 'bad'], NOT_OPENED: ['Not opened', ''] }
const RESULT = { PENDING: ['Waiting', ''], CLEAN: ['Clean', 'good'], DIRTY: ['Rubbish', 'bad'], UNSURE: ['Needs review', 'wait'] }

function Tag({ value }) {
  return <span className={`tag ${value[1]}`}>{value[0]}</span>
}

function Pager({ data, setPage }) {
  if (!data || data.pages < 2) return null
  return (
    <div className="pager">
      <button disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Newer</button>
      <span>Page {data.page} of {data.pages}</span>
      <button disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Older</button>
    </div>
  )
}

function Scans({ rooms }) {
  const [filters, setFilters] = useState({ room: '', camera: '', door: '', date: '' })
  const [page, setPage] = useState(1)
  const { data, error } = useLoad(`/admin/access-logs/?${new URLSearchParams({ ...filters, page })}`, 5000)
  const set = (name) => (event) => {
    const value = event.target.value
    setFilters((old) => ({ ...old, [name]: value, ...(name === 'room' && { camera: '' }) }))
    setPage(1)
  }
  const cameras = (rooms ?? []).filter((room) => !filters.room || String(room.id) === filters.room)
    .flatMap((room) => room.cameras.filter((camera) => camera.kind === 'DOOR')
      .map((camera) => ({ ...camera, label: `${room.code} ${camera.name}` })))

  return (
    <>
      <div className="filters">
        <label>Room<select value={filters.room} onChange={set('room')}>
          <option value="">All rooms</option>
          {rooms?.map((room) => <option key={room.id} value={room.id}>{room.name}</option>)}
        </select></label>
        <label>Camera<select value={filters.camera} onChange={set('camera')}>
          <option value="">All cameras</option>
          {cameras.map((camera) => <option key={camera.id} value={camera.id}>{camera.label}</option>)}
        </select></label>
        <label>Door<select value={filters.door} onChange={set('door')}>
          <option value="">All</option>
          {Object.entries(DOOR).map(([value, [text]]) => <option key={value} value={value}>{text}</option>)}
        </select></label>
        <label>Date<input type="date" value={filters.date} onChange={set('date')} /></label>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="table">
        <table>
          <thead><tr><th>Face</th><th>Name</th><th>Student ID</th><th>Room and camera</th><th>Time</th><th>Door</th><th>Reason</th></tr></thead>
          <tbody>
            {data?.results.map((scan) => (
              <tr key={scan.id}>
                <td>{scan.has_photo
                  ? <img className="face" src={`/api/admin/access-logs/${scan.id}/photo/`} alt="Scanned face" loading="lazy" />
                  : <span className="face" />}</td>
                <td>{scan.person?.name ?? 'Unknown'}</td>
                <td>{scan.person?.matric_no || '–'}</td>
                <td>{scan.room}<small>{scan.camera ?? 'Unknown camera'}</small></td>
                <td>{clockSeconds(scan.scanned_at)}<small>{day(scan.scanned_at)}</small></td>
                <td><Tag value={DOOR[scan.door]} /></td>
                <td>{scan.reason}{scan.confidence != null && <small>match {Math.round(scan.confidence * 100)}%</small>}</td>
              </tr>
            ))}
            {data?.results.length === 0 && <tr><td colSpan={7}>No scans match these filters.</td></tr>}
          </tbody>
        </table>
      </div>
      <Pager data={data} setPage={setPage} />
    </>
  )
}

function Checks() {
  const [result, setResult] = useState('UNSURE')
  const [page, setPage] = useState(1)
  const [problem, setProblem] = useState('')
  const { data, error, reload } = useLoad(`/admin/inspections/?${new URLSearchParams({ result, page })}`, 15000)

  const review = async (item, clean) => {
    if (!window.confirm(clean ? 'Return the deposit to the student?' : 'Keep the deposit?')) return
    setProblem('')
    try {
      await api.post(`/admin/inspections/${item.id}/review/`, { clean })
    } catch (reason) {
      setProblem(errorText(reason))
    }
    reload()
  }

  return (
    <>
      <div className="filters">
        <label>Result<select value={result} onChange={(event) => { setResult(event.target.value); setPage(1) }}>
          <option value="">All</option>
          {Object.entries(RESULT).map(([value, [text]]) => <option key={value} value={value}>{text}</option>)}
        </select></label>
      </div>
      {(problem || error) && <p className="error" role="alert">{problem || error}</p>}
      {data?.results.length === 0 && <p>{result === 'UNSURE' ? 'Nothing needs a review.' : 'No room checks here.'}</p>}
      {data?.results.map((item) => (
        <section key={item.id} className="inspection">
          <div className="photos">
            {['before', 'after'].map((moment) => (
              <figure key={moment}>
                {item[`has_${moment}`]
                  ? <img src={`/api/admin/inspections/${item.id}/photo/${moment}/`} alt={`Room ${moment} the session`} loading="lazy" />
                  : <div className="missing">No photo</div>}
                <figcaption>{moment === 'before' ? 'Before' : 'After'}</figcaption>
              </figure>
            ))}
          </div>
          <div>
            <Tag value={RESULT[item.result]} />
            <h2>{item.booking.room.name}, {day(item.booking.start_time)}, {range(item.booking.start_time, item.booking.end_time)}</h2>
            <p>{item.person.name} ({item.person.matric_no || 'no student ID'})</p>
            <p>{item.note}{item.reviewed_by && ` Decided by ${item.reviewed_by}.`}</p>
            {item.can_review && (
              <div className="actions">
                <button onClick={() => review(item, true)}>Clean, return deposit</button>
                {item.booking.deposit_status !== 'FORFEITED' &&
                  <button className="link danger" onClick={() => review(item, false)}>Rubbish, keep deposit</button>}
              </div>
            )}
          </div>
        </section>
      ))}
      <Pager data={data} setPage={setPage} />
    </>
  )
}

function RoomStatus({ rooms }) {
  const [now] = useState(Date.now)
  return (
    <div className="table">
      <table>
        <thead><tr><th>Room</th><th>Code</th><th>Cameras</th><th>Raspberry Pi</th></tr></thead>
        <tbody>
          {rooms?.map((room) => {
            const online = room.last_seen && now - new Date(room.last_seen) < 3 * 60 * 1000
            return (
              <tr key={room.id}>
                <td>{room.name}</td>
                <td>{room.code}</td>
                <td>{room.cameras.map((camera) => camera.name).join(', ') || 'None'}</td>
                <td><Tag value={online ? ['Online', 'good'] : ['Offline', 'bad']} />
                  <small>{room.last_seen ? `last seen ${day(room.last_seen)}, ${clock(room.last_seen)}` : 'never connected'}</small></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const TABS = { scans: 'Door scans', checks: 'Room checks', rooms: 'Rooms' }

export default function Admin() {
  const [tab, setTab] = useState('scans')
  const { data: rooms, error } = useLoad('/admin/rooms/', 30000)
  return (
    <>
      <h1>Admin</h1>
      <div className="days" role="group" aria-label="Section">
        {Object.entries(TABS).map(([key, text]) => (
          <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{text}</button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      {tab === 'scans' && <Scans rooms={rooms} />}
      {tab === 'checks' && <Checks />}
      {tab === 'rooms' && <RoomStatus key={rooms?.map((r) => r.last_seen).join()} rooms={rooms} />}
    </>
  )
}

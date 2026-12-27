const TZ = 'Asia/Kuala_Lumpur'
const dayFormat = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, weekday: 'short', day: 'numeric', month: 'short' })
const dateFormat = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, day: 'numeric', month: 'long', year: 'numeric' })
const timeFormat = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit' })
const secondsFormat = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', second: '2-digit' })

export const day = (value) => dayFormat.format(new Date(value))
export const fullDate = (value) => dateFormat.format(new Date(value))
export const clock = (value) => timeFormat.format(new Date(value))
export const clockSeconds = (value) => secondsFormat.format(new Date(value))
export const range = (start, end) => `${clock(start)} – ${clock(end)}`
export const money = (value) => `RM ${Number(value).toFixed(2)}`

/** Today plus some days in Malaysia, as 2026-12-31. */
export function isoDate(plus = 0) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(new Date(Date.now() + plus * 86400000))
}

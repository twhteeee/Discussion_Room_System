import { useNavigate } from 'react-router-dom'
import { api } from './api'

/** Send the student to the payment page of a booking: our test page, or the real gateway. */
export function usePay() {
  const navigate = useNavigate()
  return async (bookingId) => {
    const { url } = (await api.post(`/bookings/${bookingId}/pay/`)).data
    if (url.startsWith('/')) navigate(url)
    else {
      // The browser may show the old page again after "Back", with its buttons still disabled
      window.addEventListener('pageshow', (event) => event.persisted && window.location.reload(), { once: true })
      window.location.assign(url)
    }
  }
}

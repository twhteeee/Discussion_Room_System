import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

/** The first readable message in an error from the API. */
export function errorText(error) {
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  if (error.response.status === 429) return 'Too many attempts. Wait a while and try again.'
  if (error.response.status >= 500 && !error.response.data?.detail) return 'Something went wrong on the server. Please try again later.'
  let data = error.response.data
  while (data && typeof data === 'object') data = Object.values(data)[0]
  return data ? String(data) : 'Something went wrong. Please try again.'
}

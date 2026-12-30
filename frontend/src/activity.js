// Tells the server when somebody really uses the website. The automatic refresh of a page does not count as use.
// The times are in localStorage, so all open tabs agree.
import { api } from './api'

const SEND_EVERY = 60_000
const read = (name) => Number(localStorage.getItem(name) ?? 0)
const write = (name) => localStorage.setItem(name, Date.now())

export const markUse = () => write('lastUse')
export const lastUse = () => read('lastUse')
export const useNotSent = () => lastUse() > read('lastSent') && Date.now() - read('lastSent') > SEND_EVERY

markUse()                                                   // opening or reloading the website is use
for (const event of ['pointerdown', 'keydown', 'wheel', 'touchmove']) {
  window.addEventListener(event, markUse, { passive: true, capture: true })
}

api.interceptors.request.use((config) => {
  if (useNotSent()) {
    config.headers['X-Active'] = '1'
    write('lastSent')
  }
  return config
})

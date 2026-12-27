import basicSsl from '@vitejs/plugin-basic-ssl'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// npm run dev        http://localhost:5173, for this computer
// npm run dev:phone  https://<your laptop's IP>:5173, because phones only allow the camera on HTTPS
export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === 'phone' ? [basicSsl()] : [])],
  server: {
    host: mode === 'phone',
    proxy: {
      // The website and the API share one address, so the login cookie simply works
      '/api': { target: 'http://127.0.0.1:8000', xfwd: true },
    },
  },
}))

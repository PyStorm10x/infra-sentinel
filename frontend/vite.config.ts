import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // Загружаем переменные из корня проекта и из папки frontend.
  //
  // ВАЖНО: используется loadEnv, а не import.meta.env. Всё, к чему обращаются
  // как import.meta.VITE_*, попадает в клиентский бандл и видно в DevTools.
  // Значения, прочитанные здесь, остаются на стороне dev-сервера и в браузер
  // не уходят — на этом и держится вся схема с ключом.
  const env = loadEnv(mode, process.cwd(), '')
  const apiKey = env.ADMIN_API_KEY ?? ''
  const apiTarget = env.API_TARGET ?? 'http://localhost:8000'

  return {
    plugins: [react()],
    server: {
      proxy: {
        // /health проксируется отдельно: в FastAPI он объявлен без префикса.
        '/health': {
          target: apiTarget,
          changeOrigin: true,
        },
        '/api': {
          target: apiTarget,
          changeOrigin: true,
          // Прокси подставляет ключ на своей стороне. Браузер об этом
          // заголовке не знает, и в собранном бандле его нет.
          configure: (proxy) => {
            proxy.on('proxyReq', (proxyReq) => {
              if (apiKey) {
                proxyReq.setHeader('X-API-Key', apiKey)
              }
            })
          },
        },
      },
    },
  }
})

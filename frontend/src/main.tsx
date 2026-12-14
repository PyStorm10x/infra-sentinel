import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './index.css'
import App from './App.tsx'

// Клиент React Query — то, без чего useQuery не работает.
//
// Аналогия с Django: это приложение-конфигуратор, созданное один раз при
// старте и переданное всему дереву компонентов. queryClientOptions внутри
// задают поведение по умолчанию для всех запросов.
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Данные считаются свежими 30 секунд: за это время повторные переходы
      // между страницами не будут дёргать API заново.
      staleTime: 30_000,
      // Одна повторная попытка при сбое. Больше — и упавший бэкенд
      // заставит интерфейс висеть в ожидании.
      retry: 1,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* BrowserRouter даёт приложению маршруты: без него react-router-dom
        не заработает, а <Outlet /> в MainLayout останется пустым. */}
    <BrowserRouter>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </BrowserRouter>
  </StrictMode>,
)

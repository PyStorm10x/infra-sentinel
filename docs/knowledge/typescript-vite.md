# TypeScript и Vite

## TypeScript: минимум

TypeScript добавляет к JavaScript статическую типизацию. Проверка типов
выполняется при сборке (`tsc -b`), а не в браузере.

```ts
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type DocsEngine = 'gigachat' | 'local'

interface DocsAnswer {
  answer: string
  sources: string[]
  engine?: DocsEngine
}

const askDocs = async (question: string, engine: DocsEngine = 'gigachat'): Promise<DocsAnswer> => {
  const resp = await api.post<DocsAnswer>('/docs/ask', { question, engine })
  return resp.data
}
```

- `type`/`interface` описывают форму данных; типы стираются при сборке.
- `?` — необязательное поле, `|` — объединение допустимых значений.
- `??` подставляет значение при `null`/`undefined` (но сохраняет пустую строку),
  `||` — при любом falsy.
- Типы не валидируют входящий JSON в рантайме: сервер может вернуть другую
  форму. Для строгой проверки нужны схемы (zod и т. п.).
- `import type { Incident } from '...'` — импорт только типа.

## Vite

Vite — сборщик и dev-сервер. В проекте:

- `npm run dev` — dev-сервер с горячей заменой модулей (HMR).
- `npm run build` — `tsc -b && vite build` → статические файлы в `dist/`.
- `npm run preview` — локальный просмотр собранной версии.
- `npm run lint` — oxlint.

### Прокси в dev-режиме

`frontend/vite.config.ts`:

```ts
server: {
  proxy: {
    '/health': { target: apiTarget, changeOrigin: true },
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      configure: (proxy) => {
        proxy.on('proxyReq', (req) => { if (apiKey) req.setHeader('X-API-Key', apiKey) })
      },
    },
  },
}
```

- `loadEnv(mode, process.cwd(), '')` читает переменные из текущего каталога
  (корневой `.env` автоматически не подхватывается при запуске из `frontend/`).
- `ADMIN_API_KEY` подставляется прокси на стороне dev-сервера и не попадает в
  браузерный бандл.
- `API_TARGET` — адрес API **без** `/api/v1` (иначе префикс задвоится).
- Всё, что начинается с `VITE_`, попадает в клиентский бандл и видно в
  DevTools — **не храните секреты в `VITE_*`**.

## Сборка в Docker

`frontend/Dockerfile`:

1. `node:20-alpine`: `npm ci` → `npm run build`.
2. `nginx:alpine`: копирует `dist/` и `nginx.conf` в
   `/etc/nginx/templates/default.conf.template`.

Итог — статика SPA и прокси `/api/` на `api:8000` внутри контейнера.

## Структура фронтенда

```
frontend/src/
├── App.tsx              # маршруты
├── main.tsx             # createRoot, QueryClientProvider
├── pages.ts             # PAGES для меню
├── pages/               # DashboardPage, IncidentsPage, ..., AboutPage
├── components/          # layout, common, ui
├── hooks/               # useIncidentStream и др.
├── services/api.ts      # Axios + типы
├── i18n/strings.ts      # русские строки UI
└── styles/              # CSS Modules, tokens.css
```

## Частые ошибки

- `npm run dev` не ловит ошибки типов — перед коммитом запускайте `npm run build`.
- Не редактируйте `dist/` вручную: следующая сборка перезапишет.
- Забытый `changeOrigin: true` в прокси — неверный `Host` на API.
- Импорт из `dist`/`node_modules` напрямую — ломает сборку.
- Не используйте `any` без причины: теряется смысл типизации.

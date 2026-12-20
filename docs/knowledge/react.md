# React 19 и TanStack Query

## Основы

React — библиотека для построения интерфейса из компонентов. Компонент —
функция, возвращающая JSX (разметку внутри кода). При изменении состояния
React перерисовывает нужную часть DOM.

```tsx
function IncidentTitle({ title, count }: { title: string; count: number }) {
  return <h2>{title}: {count}</h2>
}
```

- `props` — входные параметры компонента.
- `{count}` в JSX вставляет значение выражения.
- `key` в списках должен быть стабильным (`incident.id`, а не индекс массива).

## Хуки

| Хук | Назначение |
|---|---|
| `useState` | локальное состояние компонента |
| `useEffect` | побочные эффекты (подписки, таймеры) |
| `useMemo` | мемоизация вычисления |
| `useCallback` | мемоизация функции |
| `useRef` | ссылка на DOM/значение без перерисовки |
| `useContext` | доступ к контексту |

Правило: хуки вызываются на верхнем уровне компонента, до условных `return`,
в одинаковом порядке.

## Маршрутизация

`react-router-dom`: маршруты в `App.tsx` внутри `MainLayout` (`Outlet` — место
для страницы). Неизвестный путь перенаправляется на `/dashboard`.
`useParams()` читает `:id`, `useSearchParams()` — query-параметры
(например, `?tab=semantic`).

## Данные: TanStack Query

```tsx
const { data, isLoading, error } = useQuery({
  queryKey: ['incidents', severity, status],
  queryFn: async () => (await api.get<Incident[]>('/incidents', { params })).data,
  refetchInterval: 30_000,
})
```

- `queryKey` — ключ кэша; все параметры запроса должны входить в ключ.
- `queryFn` — функция загрузки; `response.data` — JSON.
- `staleTime` — сколько данные считаются свежими (в проекте 30 с).
- `refetchInterval` — периодическое обновление открытой страницы.
- `retry` — число повторов при ошибке.

### Мутации

```tsx
const ack = useMutation({
  mutationFn: (id: number) => api.post(`/incidents/${id}/acknowledge`, { acknowledged_by: 'web-ui' }),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ['incidents'] }),
})
```

- `useMutation` — изменения по действию пользователя.
- `invalidateQueries` помечает кэш устаревшим и перезагружает активные запросы.

## SSE и live-обновления

`useIncidentStream` открывает `EventSource` на `/api/v1/incidents/stream`:

```tsx
const es = new EventSource(`${API_BASE}/incidents/stream`)
es.addEventListener('incident', (e) => onIncident(JSON.parse(e.data)))
return () => es.close()
```

При новом инциденте страница инвалидирует кэш `['incidents']` или показывает
уведомление. `EventSource` автоматически переподключается.

## Формы и модалки

- Контролируемое поле: `value={q}` + `onChange={(e) => setQ(e.target.value)}`.
- Модалка: условный рендер `{modal && <Modal onClose={...} />}`, закрытие по
  клику на backdrop и `Escape`.
- Кнопка с `disabled={isPending || !query.trim()}` защищает от пустых запросов.

## Стили

- CSS Modules (`app.module.css`) — классы локальны для компонента.
- `tokens.css` — CSS-переменные темы (светлая/тёмная), переключатель
  `ThemeToggle` сохраняет выбор в `localStorage`.
- Инлайновые стили — для точечных отступов; не дублируйте ими глобальные правила.

## Частые ошибки

- Запрос в теле рендера — утечки и лишние вызовы; используйте `useQuery`/`useEffect`.
- Не все параметры в `queryKey` — разные выборки делят один кэш.
- Изменение объекта/массива в состоянии мутацией — создавайте новый объект.
- Забытый `cleanup` в `useEffect` (закрытие `EventSource`, таймеров).
- `StrictMode` в dev вызывает эффекты дважды — это нормально.

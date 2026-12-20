// Плоский словарь строк. Технические термины/разделы — EN, действия и подсказки — RU.
export const S = {
  appTitle: 'Infra-Sentinel',
  appSubtitle: 'SOC-мониторинг инфраструктуры с AI-анализом инцидентов',

  navDashboard: 'Dashboard',
  navIncidents: 'Incidents',
  navMetrics: 'Metrics',
  navEvents: 'Events',
  navHealth: 'Health',
  navAbout: 'About',

  pageDashboard: 'Dashboard',
  pageIncidents: 'Incidents',
  pageIncident: 'Incident',
  pageMetrics: 'Metrics',
  pageEvents: 'Events',
  pageHealth: 'System Health',
  pageAbout: 'About',

  colId: 'ID',
  colTime: 'Time',
  colTitle: 'Title',
  colSeverity: 'Severity',
  colStatus: 'Status',
  colMitre: 'MITRE',
  colHost: 'Host',
  colSourceIp: 'Source IP',
  colEventType: 'Event type',
  colLlmFallback: 'LLM fallback',
  colLlm: 'LLM',
  colUser: 'User',
  colValue: 'Value',
  colMetric: 'Metric',
  colActions: 'Actions',
  colEvent: 'Event',

  chartCpu: 'CPU Usage',
  // {n} подставляется числом ядер или словом «всем», если ядра неизвестны.
  cpuScaleHint: 'Среднее по {n} ядрам (0–100%)',
  cpuLoadAvg: 'Load avg (1m)',
  cpuCoresLabel: 'ядер занято',
  chartMemory: 'Memory Usage',
  chartSeverity: 'Incidents by Severity',
  chartEventsByType: 'Security Events by Type',
  chartTopIps: 'Top Source IPs',

  kpiOpen: 'Open incidents',
  kpiCritical: 'Critical (24h)',
  kpiAnomalies: 'Anomalies (24h)',
  kpiHosts: 'Hosts (24h)',

  btnAcknowledge: 'Подтвердить инцидент',
  btnFalsePositive: 'Ложное срабатывание',
  btnAddComment: 'Добавить комментарий',
  btnExportCsv: 'Экспорт CSV',
  btnSimulate: 'Симулировать инцидент',
  btnRefresh: 'Обновить',
  btnRetry: 'Повторить',
  btnRetryRequest: 'Повторить запрос',
  btnSearch: 'Поиск по инцидентам…',
  btnSemanticSearch: 'Семантический поиск',
  btnSelectAll: 'Выбрать все',
  btnClearSelection: 'Снять выделение',
  btnShowMore: 'Показать ещё',
  btnBulkAck: 'Подтвердить выбранные',
  btnSaveKey: 'Подтвердить',

  range1h: '1 час',
  range6h: '6 часов',
  range24h: '24 часа',
  range7d: '7 дней',

  emptyIncidents: 'Пока нет инцидентов',
  emptyRange: 'Нет данных за выбранный период',
  emptyEvents: 'Событий не найдено',
  emptyDefault: 'Нет данных',
  emptyHint: 'Попробуйте изменить фильтры или обновить данные.',

  errorLoad: 'Не удалось загрузить данные',
  loading: 'Загрузка…',

  demoBanner: 'Демо-режим. Данные сгенерированы.',
  apiKeyTitle: 'Введите API-ключ',
  apiKeySaved: 'Ключ сохранён локально',
  apiKeyHint: 'Для этого действия требуется административный ключ',
  demoKeyPrefix: 'Демо-ключ: ',
  apiKeyMissing: 'Ключ не задан',
  apiKeySet: 'API-ключ сохранён',

  toastSimulated: 'Инцидент создан, следите за лентой',
  toastAck: 'Инцидент подтверждён',
  toastFalsePositive: 'Инцидент помечен как ложное срабатывание',
  toastComment: 'Комментарий добавлен',
  toastBulk: 'Выбранные инциденты подтверждены',

  llmAnalysis: 'LLM analysis',
  llmFallbackBadge: 'Fallback analysis (LLM unavailable)',
  explanation: 'Explanation',
  recommendedAction: 'Recommended action',
  mitreCard: 'MITRE ATT&CK',
  technique: 'Technique',
  tactic: 'Tactic',
  relatedMetrics: 'Related metrics',
  relatedEvents: 'Related events',
  timeline: 'Timeline',
  comments: 'Comments',
  commentPlaceholder: 'Текст комментария…',
  created: 'Created',
  acknowledged: 'Acknowledged',
  resolved: 'Resolved',
  falsePositive: 'False positive',

  statusOk: 'Работает',
  statusDegraded: 'Деградация',
  statusFail: 'Недоступно',
  statusDisabled: 'Отключено',

  healthPostgres: 'PostgreSQL',
  healthRedis: 'Redis',
  healthChroma: 'ChromaDB',
  healthLlm: 'GigaChat',
  healthTelegram: 'Telegram',
  healthCollector: 'Collector (data freshness)',

  aboutTech: 'Технологии',
  aboutLinks: 'Ссылки',
  aboutRepo: 'Репозиторий',
  aboutDocs: 'Swagger /docs',
  aboutGrafana: 'Grafana /grafana/',
  aboutDescription:
    'Infra-Sentinel — SOC-мониторинг инфраструктуры с AI-анализом инцидентов. Сбор метрик и событий безопасности, детектирование аномалий, разбор инцидентов средствами LLM в соответствии с MITRE ATT&CK, алертинг в Telegram, RAG-поиск по базе знаний. FastAPI + React + TimescaleDB + Redis + ChromaDB, полностью контейнеризовано, CI/CD.',

  filterSeverity: 'Severity',
  filterStatus: 'Status',
  filterHost: 'Host',
  filterLlm: 'LLM fallback',
  filterSearch: 'Поиск по инцидентам…',
  filterEventType: 'Event type',
  filterSourceIp: 'Source IP',
  filterAny: 'any',
  filterTrue: 'true',
  filterFalse: 'false',
  filterAll: 'Все',
  filterAllTypes: 'Все типы',

  metricsHost: 'Host',
  metricsMetric: 'Metric',
  recentIncidents: 'Recent incidents',
  topSourceIps: 'Top Source IPs',
  semanticSearchPlaceholder: 'Опишите инцидент, например: ssh brute force',
  semanticSearchEmpty: 'Введите запрос для семантического поиска',
  noComments: 'Комментариев пока нет',
  noEvents: 'Событий не найдено',
  noMetrics: 'Нет данных за выбранный период',
  noRelatedMetrics: 'Нет связанных метрик',
  noRelatedEvents: 'Нет связанных событий',
  loadingIncident: 'Загрузка инцидента…',
  page: 'Страница',
  total: 'Всего',
  prev: 'Назад',
  next: 'Вперёд',
  author: 'Автор',
  commentText: 'Комментарий',
  from: 'с',
  to: 'по',
  yes: 'Да',
  no: 'Нет',
  close: 'Закрыть',
  saved: 'Сохранено',

  // ─── Health Page: описания компонентов ───
  healthEmbedder: 'Embedding Provider',
  healthEmbedderDetail: 'Провайдер векторных эмбеддингов',
  componentDescriptionPostgres:
    'Основная база данных. Хранит метрики, события, инциденты и аномалии. PostgreSQL + TimescaleDB для временных рядов.',
  componentDescriptionRedis:
    'Кэш и шина сообщений. Используется для Pub/Sub между сервисами (уведомления о новых инцидентах) и кэширования.',
  componentDescriptionChroma:
    'Векторное хранилище для RAG-поиска. Хранит эмбеддинги инцидентов и техник MITRE ATT&CK для семантического поиска.',
  componentDescriptionLlm:
    'LLM-провайдер для анализа инцидентов. GigaChat классифицирует события и выбирает техники MITRE ATT&CK.',
  componentDescriptionTelegram:
    'Канал алертов. Уведомления об инцидентах HIGH/CRITICAL отправляются в Telegram-чат.',
  componentDescriptionCollector:
    'Сборщик метрик и событий. Опрос системы каждые 10 сек, парсинг /var/log/auth.log.',

  // ─── Health Page: расшифровка статусов ───
  statusOkDetail: 'Компонент работает штатно. Все проверки пройдены.',
  statusDegradedDetail:
    'Компонент работает, но с ограничениями. Возможны задержки или частичная недоступность функций.',
  statusFailDetail: 'Компонент недоступен. Связанные функции не работают.',
  statusDisabledDetail:
    'Компонент намеренно отключён в конфигурации. Функции недоступны, но это не ошибка.',

  // ─── Health Page: статусы для Embedding Provider ───
  embedderGigachat: '☁️ GigaChat (облако)',
  embedderLocal: '🏠 Local (sentence-transformers)',
  embedderSwitchToGigachat: 'GigaChat',
  embedderSwitchToLocal: 'Local',
  embedderModel: 'Модель',
  embedderDimension: 'Размерность',
  embedderSwitchedLocal: 'Переключено на локальные эмбеддинги',
  embedderSwitchedGigachat: 'Переключено на GigaChat',
  embedderSwitchFailed: 'Не удалось переключить провайдер',

  // ─── Health Page: модалка компонента ───
  componentDetails: 'Подробности',
  componentClose: 'Закрыть',
  componentStatusHistory: 'История статусов',
  componentLastCheck: 'Последняя проверка',

  // ─── About: hero (текстовый, без метрик) ───
  aboutHeroLead:
    'SOC-платформа: собирает метрики и события безопасности, находит аномалии без размеченных данных, разбирает инциденты по MITRE ATT&CK.',
  aboutHeroPoint1:
    'Полный цикл: сбор → детекция → LLM-разбор → алерты → интерфейс аналитика',
  aboutHeroPoint2:
    'Полностью контейнеризовано: 13 сервисов, деплой через GitHub Actions за минуты',
  aboutHeroPoint3:
    'AI не блокирует систему: при отказе LLM инциденты создаются через fallback',
  aboutAskGigachat: '💬 Спросить GigaChat о проекте',
  aboutAskLocal: '💬 Спросить локальную модель',
  aboutAskHint: 'Ответит на основе документации: архитектура, ADR, фичи',
  aboutAskLocalHint: 'Локальная LLM (Qwen2.5-0.5B) на CPU: первый ответ дольше',

  // ─── About: чат ───
  aboutAskTitle: 'Ассистент по документации',
  aboutAskTitleGigachat: 'Ассистент по документации · GigaChat',
  aboutAskTitleLocal: 'Ассистент по документации · локальная модель',
  aboutAskLocalNote:
    'Отвечает локальная модель Qwen2.5-0.5B на CPU: первый запрос загружает модель и может занять до минуты.',
  aboutAskPlaceholder: 'Например: как устроена агрегация SSH-событий?',
  aboutAskSend: 'Спросить',
  aboutAskThinking: 'Думаю…',
  aboutAskError: 'Не удалось получить ответ. Попробуйте ещё раз.',
  aboutAskSources: 'Источники',
  aboutAskEmpty:
    'Задайте вопрос — я отвечу на основе документации проекта (ADR, архитектура, фичи).',

  // ─── About: возможности (карточки → модалка) ───
  aboutFeatures: 'Возможности',
  aboutFeaturesHint: 'Нажмите на карточку — что она даёт',
  featHealthTitle: 'System Health',
  featHealthShort: 'Статус всех сервисов',
  featHealthDetail:
    'Отдельная страница показывает жив ли каждый компонент (БД, Redis, ChromaDB, GigaChat, Telegram, Collector) и что означает его статус — включая расшифровку ДЕГРАДАЦИИ.',
  featSseTitle: 'Live-лента',
  featSseShort: 'Инциденты в реальном времени',
  featSseDetail:
    'Новые инциденты прилетают в интерфейс мгновенно через SSE (Server-Sent Events) — без опроса сервера и без перезагрузки страницы.',
  featFpTitle: 'Ложные срабатывания',
  featFpShort: 'Один клик — шум помечен',
  featFpDetail:
    'Одна кнопка «Ложное срабатывание» фиксирует, что алерт шумит. История решений аналитика видна в аудите — модель можно переобучить на реальных метках.',
  featBulkTitle: 'Массовое подтверждение',
  featBulkShort: 'Десятки алертов одной галочкой',
  featBulkDetail:
    'Однотипные SSH-атаки подтверждаются и закрываются группой через чекбоксы в таблице — не по одной кнопке на каждый инцидент.',
  featCommentsTitle: 'Комментарии и аудит',
  featCommentsShort: 'Разбор остаётся в карточке',
  featCommentsDetail:
    'К каждому инциденту можно оставить комментарий с автором и временем: разбор не теряется в переписке, остаётся в карточке инцидента.',
  featSimTitle: 'Симуляция инцидента',
  featSimShort: 'Инцидент через весь пайплайн',
  featSimDetail:
    'Кнопка «Симулировать» создаёт событие, которое проходит весь реальный путь: collector → analyzer → LLM → инцидент. Удобно для демо и проверки алертов.',
  featCsvTitle: 'Экспорт в CSV',
  featCsvShort: 'Отчёт за смену за секунды',
  featCsvDetail:
    'Отфильтрованная таблица инцидентов выгружается в CSV — готовый отчёт для смены или руководства без ручной сборки.',
  featSemTitle: 'Семантический поиск',
  featSemShort: 'Поиск по смыслу, не по словам',
  featSemDetail:
    'Запрос «брутфорс по ssh» находит инциденты без точного совпадения слов — через векторы в ChromaDB. Работает на русском благодаря мультиязычным эмбеддингам.',

  // ─── About: tech layers ───
  aboutTechLayers: 'Технологический стек',
  layerBackend: 'Backend',
  layerData: 'Data & Storage',
  layerAi: 'AI / ML',
  layerObservability: 'Observability',
  layerFrontend: 'Frontend',
  layerInfra: 'Infra & Delivery',
  techRoleTitle: 'Роль в проекте',

  // ─── About: ADR (карточки → модалка Контекст/Решение/Что даёт) ───
  aboutAdr: 'Архитектурные решения',
  aboutAdrHint: 'Ключевые решения проекта. Нажмите на карточку — почему и что это даёт',
  adr001Title: 'Стек',
  adr001Ctx:
    'Нужен стек, в котором уверенно работаю и который легко показать в портфолио.',
  adr001Sol: 'Python 3.11 + FastAPI + SQLAlchemy async на бэкенде, React + Vite на фронте.',
  adr001Gain:
    'Асинхронность из коробки, автодокументация API, один язык для всей логики.',
  adr002Title: 'Конфигурация',
  adr002Ctx: 'Вложенные конфиги плодят баги и усложняют деплой.',
  adr002Sol: 'Один плоский класс Settings, все значения — из переменных окружения с дефолтами.',
  adr002Gain: 'Любой конфиг виден в одном .env, нет «магии» на этапе сборки.',
  adr003Title: 'Хранение рядов',
  adr003Ctx:
    'TimescaleDB партиционирует таблицы по времени; внешние ключи через партиции дороги и хрупки.',
  adr003Sol:
    'Связи инцидент→событие держим колонками id без FK, целостность — на уровне приложения.',
  adr003Gain:
    'Быстрые вставки в гипертаблицы, нет блокировок на FK при массовом сборе.',
  adr004Title: 'Детекция аномалий',
  adr004Ctx:
    'Размеченных данных об атаках нет, а аномалии в метриках нужны с первого дня.',
  adr004Sol: 'Isolation Forest (scikit-learn) на скользящем окне метрик.',
  adr004Gain:
    'Unsupervised-детекция без обучения: аномалии видны сразу после деплоя.',
  adr005Title: 'RAG для MITRE',
  adr005Ctx: 'LLM путает номера техник MITRE, если полагаться на память модели.',
  adr005Sol:
    'RAG: техники MITRE и инциденты в ChromaDB, релевантные выдержки подкладываются в промпт.',
  adr005Gain:
    'Классификация проверяема: видно, какие выдержки попали в контекст.',
  adr006Title: 'Отказоустойчивость',
  adr006Ctx: 'Сборщик метрик не должен умирать от временного сбоя БД.',
  adr006Sol:
    'restart: unless-stopped, graceful shutdown, цикл с try/except вокруг каждой итерации.',
  adr006Gain: 'Сервис переживает рестарты и сетевые микросбои без потери данных.',
  adr007Title: 'Безопасный ключ',
  adr007Ctx: 'Сравнение API-ключа «наивным» == уязвимо к timing-атакам.',
  adr007Sol: 'Сверка ключа через hmac.compare_digest (constant-time).',
  adr007Gain: 'Длина совпадения не утекает по времени ответа.',
  adr008Title: 'Graceful AI',
  adr008Ctx: 'Внешний AI — слабое звено: квоты, таймауты, платёжные ошибки.',
  adr008Sol:
    'При отказе LLM инцидент создаётся по правилу FALLBACK с меткой llm_fallback.',
  adr008Gain:
    'Ни одно событие не теряется: LLM улучшает разбор, но не блокирует его.',
  adr009Title: 'Метрики',
  adr009Ctx:
    'Нужны метрики самого приложения для Grafana без самописного дашборда.',
  adr009Sol: 'prometheus-fastapi-instrumentator + Counter/Gauge в collector.',
  adr009Gain:
    'Стандартный pull-формат: Grafana и Prometheus видят приложение как любой exporter.',
  adr010Title: 'Схема БД',
  adr010Ctx:
    'Alembic-миграции для соло-проекта — лишний ритуал, а схема меняется часто.',
  adr010Sol:
    'Единственный источник истины — init-db.sql, применяется при первом старте тома.',
  adr010Gain:
    'Нулевая рассинхронизация схемы и кода; для прода — отдельный путь миграций.',
  adr011Title: 'SPA-фронт',
  adr011Ctx: 'Фронт должен жить независимо от API и деплоиться как статика.',
  adr011Sol: 'React SPA на Vite, отдаётся nginx-контейнером; API — только JSON.',
  adr011Gain: 'Мгновенная загрузка, кэширование статики, простой CI.',
  adr012Title: 'Доступ к API',
  adr012Ctx:
    'Демо должно быть открытым для интервьюеров, но запись нельзя отдавать всем.',
  adr012Sol:
    'Чтение — публично, запись — по X-API-Key; ключ в localStorage, 401 открывает окно ввода.',
  adr012Gain:
    'Портфолио-режим без регистрации и без риска испортить данные.',
  adr013Title: 'Единый вход',
  adr013Ctx:
    'Наружу торчит один порт 443, а сервисов много (API, Grafana, Swagger).',
  adr013Sol:
    'Traefik как edge-router: маршрутизация по пути/хосту, TLS от Let\u2019s Encrypt.',
  adr013Gain:
    'Никаких лишних открытых портов, единый домен, автопродление сертификатов.',

  // ─── About: links & footer ───
  aboutLinksTitle: 'Ресурсы',
  linkRepoDesc: 'Исходный код, CI/CD, Docker-образы',
  linkDocsDesc: 'Интерактивная спецификация API',
  linkGrafanaDesc: 'Дашборды мониторинга и логи',
  aboutFooterVersion: 'Версия',
  aboutFooterCommit: 'Commit',
  aboutFooterBuild: 'Сборка',

  // ─── Dashboard: тренды и аннотации ───
  kpiLoadLabel: 'Загрузка CPU',
  kpiLoadHint: '{load} из {cores} ядер',
  trendUp: '↑',
  trendDown: '↓',
  trendFlat: '→',
  trendVsPrev: 'vs пред. период',
  lastUpdated: 'Обновлено',
  autoRefreshOn: 'Авто',
  autoRefreshOff: 'Ручной',
  allIncidents: 'Все инциденты →',
  anomalyThreshold: 'Порог аномалии',
  eventsShare: 'доля',
  shortcutsHint: 'Клавиши: 1-4 период, R обновить, A авто-рефреш',
} as const

export type StringKey = keyof typeof S

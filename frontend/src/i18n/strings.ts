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
    'Infra-Sentinel — SOC-платформа полного цикла: собирает метрики серверов и события безопасности, находит аномалии без размеченных данных, агрегирует серии однотипных событий, разбирает инциденты детерминированными правилами и GigaChat с RAG по MITRE ATT&CK, а затем отдаёт аналитику единый интерфейс, алерты и наблюдаемость.',
  aboutHeroPoint1:
    'Полный цикл: Collector → детекция аномалий → агрегация и правила → LLM-разбор → алерты → SPA аналитика',
  aboutHeroPoint2:
    '13 сервисов в Docker Compose: API, Collector, Analyzer, PostgreSQL + TimescaleDB, Redis, ChromaDB, Prometheus, Loki, Grafana, Traefik',
  aboutHeroPoint3:
    'AI не блокирует систему: правила экономят ~70–80% токенов, при отказе LLM работает fallback, эмбеддинги переходят на локальную модель',
  aboutHeroPoint4:
    'Публичная витрина и RAG-чат по документации на /about: сравнение GigaChat-2 и локальной Qwen2.5-0.5B на одном контексте',
  aboutHowTo:
    'Нажмите на бейдж технологии, карточку возможности или ADR — откроется подробное описание. Внизу — ссылки на репозиторий, Swagger, Grafana и документацию.',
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
  aboutFeaturesHint: 'Нажмите на карточку — что это, как работает и что даёт',
  featDetailTitle: 'Что это',
  featHowTitle: 'Как работает',
  featBenefitTitle: 'Что даёт аналитику',
  featHealthTitle: 'System Health',
  featHealthShort: 'Статус всех сервисов и свежесть данных',
  featHealthDetail:
    'Отдельная страница /health показывает состояние PostgreSQL, Redis, ChromaDB, GigaChat, Telegram, Collector и Analyzer: ok, degraded, fail или disabled. Для Collector и Analyzer дополнительно видно, когда последний раз приходили данные.',
  featHealthHow:
    'GET /api/v1/status проверяет соединения и время последней активности; карточки открывают модалку с расшифровкой статуса и описанием компонента. Внизу — карточка текущего провайдера эмбеддингов с моделью и размерностью.',
  featHealthBenefit:
    'Аналитик сразу видит, какой компонент деградировал и что именно перестало работать, не заглядывая в логи контейнеров.',
  featSseTitle: 'Live-лента',
  featSseShort: 'Инциденты в реальном времени без polling',
  featSseDetail:
    'Новые инциденты прилетают в интерфейс мгновенно через Server-Sent Events: список и счётчики обновляются без перезагрузки страницы и без периодического опроса API.',
  featSseHow:
    'Analyzer публикует инцидент в Redis Pub/Sub (sentinel.incidents.new), API держит подписку и отдаёт поток GET /api/v1/incidents/stream с keep-alive каждые 15 секунд; фронтенд слушает EventSource через хук useIncidentStream.',
  featSseBenefit:
    'Дежурный видит атаку в момент её обнаружения, а не через интервал опроса; снижается нагрузка на API за счёт отсутствия polling.',
  featFpTitle: 'Ложные срабатывания',
  featFpShort: 'Один клик — шум помечен и остаётся в истории',
  featFpDetail:
    'Кнопка «Ложное срабатывание» переводит инцидент в статус FALSE_POSITIVE и сохраняет автора и время решения. История решений остаётся в базе и доступна для анализа.',
  featFpHow:
    'POST /api/v1/incidents/{id}/false-positive (под X-API-Key) обновляет статус, acknowledged_by и acknowledged_at; в списке инцидентов доступен фильтр по статусу, а в карточке — комментарии.',
  featFpBenefit:
    'Шум не копится в OPEN-очереди; по накопленным меткам можно настраивать пороги и правила, снижая число ложных алертов.',
  featBulkTitle: 'Массовое подтверждение',
  featBulkShort: 'Десятки однотипных алертов одной галочкой',
  featBulkDetail:
    'Однотипные инциденты (например, серия SSH-событий) можно выделить чекбоксами и подтвердить одной операцией, не нажимая кнопку для каждого.',
  featBulkHow:
    'POST /api/v1/incidents/bulk-acknowledge (admin) принимает список ids и acknowledged_by, возвращает обновлённые инциденты; на /incidents добавлена панель массовых действий.',
  featBulkBenefit:
    'Разбор серии занимает секунды; очередь OPEN быстро сокращается до действительно значимых инцидентов.',
  featCommentsTitle: 'Комментарии и аудит',
  featCommentsShort: 'Разбор и решения остаются в карточке инцидента',
  featCommentsDetail:
    'К каждому инциденту можно добавить комментарий с автором и временем: гипотезы, проверки, итог расследования. Комментарии хранятся в таблице incident_comments.',
  featCommentsHow:
    'GET /api/v1/incidents/{id}/comments публичный, POST — под X-API-Key; автор берётся из тела запроса или заголовка X-User; комментарии видны на странице /incidents/:id.',
  featCommentsBenefit:
    'Контекст расследования не теряется в чатах и тикетах; при передаче смены видно, что уже проверено и почему принято решение.',
  featSimTitle: 'Симуляция инцидента',
  featSimShort: 'Инцидент через весь пайплайн за несколько секунд',
  featSimDetail:
    'Кнопка «Симулировать инцидент» создаёт тестовое событие ssh_failed_login (HIGH) и всплеск CPU, чтобы проверить весь путь от сбора до уведомления.',
  featSimHow:
    'POST /api/v1/incidents/simulate (admin) пишет SecurityEvent и Metric в БД, публикует сообщение в Redis sentinel.events.new; Analyzer просыпается, разбирает событие и создаёт инцидент.',
  featSimBenefit:
    'Демо и проверка алертов занимают секунды и не требуют реальной атаки; видно работу правил, LLM, SSE и Telegram.',
  featCsvTitle: 'Экспорт в CSV',
  featCsvShort: 'Отчёт за смену за секунды',
  featCsvDetail:
    'Отфильтрованная таблица инцидентов выгружается в CSV одним запросом: готовый отчёт для смены, руководства или разбора.',
  featCsvHow:
    'GET /api/v1/incidents/export.csv поддерживает те же фильтры, что и список (severity, status, host, q); ответ отдаётся StreamingResponse с типом text/csv.',
  featCsvBenefit:
    'Не нужно собирать таблицу вручную; выгрузка совпадает с тем, что видит аналитик на экране.',
  featSemTitle: 'Семантический поиск',
  featSemShort: 'Поиск по смыслу, а не по точным словам',
  featSemDetail:
    'Запрос «брутфорс по ssh» находит инциденты без совпадения слов — через векторное сходство в ChromaDB. Дополнительно GigaChat может сформулировать краткий ответ по найденным инцидентам.',
  featSemHow:
    'POST /api/v1/incidents/search (публичный) строит эмбеддинг запроса через текущий embedder, ищет top-5 в коллекции incidents и при наличии ключа GigaChat формирует answer; при сбое LLM возвращается только список.',
  featSemBenefit:
    'Аналитик находит похожие случаи по описанию, даже если формулировка отличается; база знаний об инцидентах переиспользуется.',
  featAnomalyTitle: 'Детекция аномалий',
  featAnomalyShort: 'Isolation Forest без разметки и обучения',
  featAnomalyDetail:
    'Метрики CPU, памяти и сети анализируются моделью Isolation Forest: выбросы превращаются в записи Anomaly, которые затем становятся инцидентами с разбором.',
  featAnomalyHow:
    'Модель обучается на 24 часах истории (минимум 50 записей, contamination 0.03, 100 деревьев) и каждые 300 секунд проверяет последние 5 минут; при predict == -1 сохраняется score = abs(score_samples).',
  featAnomalyBenefit:
    'Аномалии видны с первого дня без размеченных данных; всплеск CPU или утечка памяти замечаются раньше, чем сработают ручные пороги.',
  featPatternsTitle: 'Умный разбор событий',
  featPatternsShort: 'Правила для типовых событий, LLM — для остальных',
  featPatternsDetail:
    'Известные типы событий (неудачный и успешный SSH-вход, sudo, сессия) разбираются детерминированными правилами KNOWN_PATTERNS: техника MITRE, severity и рекомендация уже заданы.',
  featPatternsHow:
    'Паттерн применяется без вызова LLM (llm_fallback=false), тривиальные INFO-события создают информационный инцидент; для нестандартных событий работает RAG по MITRE (top-2) и GigaChat-2 со строгим JSON. Управляется LLM_PATTERN_MATCHING_ENABLED.',
  featPatternsBenefit:
    'Экономия ~70–80% токенов и стабильный разбор одинаковых событий; LLM занимается только тем, что действительно требует анализа.',
  featAggregationTitle: 'Адаптивная агрегация',
  featAggregationShort: 'Один инцидент на серию, окно по интенсивности',
  featAggregationDetail:
    'Серия однотипных WARNING-событий объединяется в один инцидент с полным списком событий и IP, а не превращается в лавину карточек.',
  featAggregationHow:
    'Окно агрегации вычисляется по числу необработанных WARNING за 10 минут (≥20 → 5 мин, ≥5 → 15, ≥2 → 30, иначе 60). SQL группирует по event_type с ARRAY_AGG(DISTINCT source_ip) и ARRAY_AGG(id); инцидент хранит raw_event_ids с GIN-индексом.',
  featAggregationBenefit:
    'Число инцидентов и вызовов LLM не растёт линейно с числом событий; аналитик видит всю серию целиком и может подтвердить её одной операцией.',
  featRagChatTitle: 'RAG-чат по документации',
  featRagChatShort: 'Ответы по docs/ на GigaChat и локальной LLM',
  featRagChatDetail:
    'На странице /about две кнопки чата: «Спросить GigaChat о проекте» и «Спросить локальную модель». Обе отвечают только по содержимому docs/ и показывают источники фрагментов.',
  featRagChatHow:
    'Markdown из docs/ чанкуется (900 символов, перекрытие 100, границы по ##) и индексируется в project_docs. POST /api/v1/docs/ask ищет top-4 по эмбеддингу вопроса и генерирует ответ через GigaChat-2 или LocalLLM (Qwen2.5-0.5B на CPU).',
  featRagChatBenefit:
    'Публичная витрина проекта без административного ключа; можно сравнить облачную и локальную модель на одном контексте; документация переиндексируется автоматически.',
  featEmbedderTitle: 'Переключатель эмбеддингов',
  featEmbedderShort: 'Local e5, GigaChat или fallback-цепочка',
  featEmbedderDetail:
    'Провайдер эмбеддингов переключается в рантайме: локальная intfloat/multilingual-e5-large (офлайн), GigaChat или цепочка GigaChat → Local при сбое.',
  featEmbedderHow:
    'POST /api/v1/settings/embedding-provider (admin) меняет настройку, пересоздаёт embedder и запускает фоновую переиндексацию ChromaDB; коллекции хранят в метаданных идентификатор фактического провайдера и пересоздаются при смене модели.',
  featEmbedderBenefit:
    'RAG работает без GigaChat и квот; переключение не требует правки .env и не смешивает векторы разных моделей.',
  featObsTitle: 'Наблюдаемость и алерты',
  featObsShort: 'Prometheus, Grafana, Loki и Telegram',
  featObsDetail:
    'Метрики API, Collector и хоста идут в Prometheus, логи контейнеров — в Loki через Promtail, дашборды — в Grafana. Инциденты HIGH/CRITICAL уходят в Telegram.',
  featObsHow:
    'Prometheus опрашивает /metrics API, :9109 Collector и :9100 node-exporter; Promtail читает Docker API и извлекает из JSON-строк инцидентов метки severity, incident_type, status; Grafana провижинит datasources автоматически.',
  featObsBenefit:
    'Единая картина: графики, логи и алерты в одном месте; HIGH/CRITICAL приходят дежурному в Telegram, не дожидаясь открытия дашборда.',

  // ─── About: tech layers ───
  aboutTechLayers: 'Технологический стек',
  aboutTechHint: 'Нажмите на технологию — что это, её роль и как она используется',
  layerBackend: 'Backend',
  layerBackendHint: 'Сервисы на Python: API, Collector и Analyzer в одном пакете',
  layerData: 'Data & Storage',
  layerDataHint: 'Временные ряды, события и векторный поиск',
  layerAi: 'AI / ML',
  layerAiHint: 'Разбор инцидентов, эмбеддинги и детекция аномалий',
  layerObservability: 'Observability',
  layerObservabilityHint: 'Метрики, логи и дашборды',
  layerFrontend: 'Frontend',
  layerFrontendHint: 'SPA аналитика: дашборд, инциденты, health, about',
  layerInfra: 'Infra & Edge',
  layerInfraHint: 'Контейнеры, сеть и единая точка входа',
  layerDelivery: 'Delivery & Quality',
  layerDeliveryHint: 'CI/CD, образы, тесты и линтеры',
  techRoleTitle: 'Роль в проекте',
  techUsageTitle: 'Как используется',

  // ─── About: ADR (карточки → модалка Контекст/Решение/Что даёт) ───
  aboutAdr: 'Архитектурные решения',
  aboutAdrHint: 'Ключевые решения проекта. Нажмите на карточку — контекст, решение и что это даёт',
  adrCtxTitle: 'Контекст',
  adrSolTitle: 'Решение',
  adrGainTitle: 'Что это даёт',
  adr001Title: 'Стек',
  adr001Short: 'Python + FastAPI на бэкенде, React + Vite на фронте',
  adr001Ctx:
    'Проект создавался с нуля как монорепозиторий для мониторинга инфраструктуры с AI-анализом. Нужен стек, который сочетает асинхронность, скорость разработки и возможность показать проект в портфолио.',
  adr001Sol:
    'Python 3.11 + FastAPI + SQLAlchemy 2 async на бэкенде, PostgreSQL + TimescaleDB для временных рядов, Redis для Pub/Sub, ChromaDB для RAG, GigaChat для LLM, scikit-learn для аномалий, React + Vite на фронте, Docker Compose для запуска.',
  adr001Gain:
    'Асинхронность из коробки, автодокументация OpenAPI, один язык для Collector/API/Analyzer; все компоненты контейнеризованы и воспроизводимы.',
  adr002Title: 'Конфигурация',
  adr002Short: 'Один плоский Settings на pydantic-settings',
  adr002Ctx:
    'Вложенные конфиги и чтение os.getenv в разных местах усложняют деплой и приводят к расхождениям между окружениями.',
  adr002Sol:
    'Один плоский класс Settings на pydantic-settings: все переменные с алиасами и дефолтами, валидатор _reject_placeholder_secrets запрещает заглушки в production, доступ по группам через property-обёртки (database, chroma, telegram, gigachat).',
  adr002Gain:
    'Весь конфиг виден в одном .env; нет скрытой магии; приложение не стартует с дефолтными секретами в production; тесты могут передавать Settings напрямую.',
  adr003Title: 'Хранение рядов',
  adr003Short: 'Гипертаблицы TimescaleDB и связи без FK',
  adr003Ctx:
    'TimescaleDB партиционирует таблицу metrics по времени, поэтому обычный PK и внешние ключи на партиционированную таблицу не подходят — они дороги и хрупки.',
  adr003Sol:
    'Составной PK (id, timestamp), hypertable через create_hypertable, связи Incident → SecurityEvent и Anomaly → Metric хранятся как id-колонки (и массив raw_event_ids) без FK, целостность поддерживается на уровне приложения.',
  adr003Gain:
    'Быстрые вставки в гипертаблицу и отсутствие блокировок на FK при массовом сборе; агрегации time_bucket работают напрямую.',
  adr004Title: 'Детекция аномалий',
  adr004Short: 'Isolation Forest без разметки и обучения',
  adr004Ctx:
    'Размеченных данных об атаках нет, а аномалии в метриках нужны с первого дня; пороговые правила не учитывают сочетания признаков.',
  adr004Sol:
    'Isolation Forest (scikit-learn, contamination 0.03, 100 деревьев) обучается на 24 часах метрик (CPU, память, сеть), проверяет последние 5 минут каждые 300 секунд; при predict == -1 создаётся Anomaly со score = abs(score_samples).',
  adr004Gain:
    'Unsupervised-детекция без разметки и обучения; модель работает сразу после накопления 50 записей; аномалии становятся отдельным источником инцидентов.',
  adr005Title: 'RAG для MITRE',
  adr005Short: 'Техники MITRE и инциденты в ChromaDB',
  adr005Ctx:
    'LLM путает номера техник MITRE, если полагаться на память модели; нужен проверяемый источник контекста.',
  adr005Sol:
    'Техники MITRE ATT&CK и инциденты лежат в ChromaDB; описание события превращается в эмбеддинг, top-2 близких техники подкладываются в промпт, ответ модели валидируется схемой LLMAnalysisResult.',
  adr005Gain:
    'Классификация проверяема — видно, какие выдержки попали в контекст; техника и тактика привязаны к инциденту; RAG-контур переиспользуется для семантического поиска и чата по документации.',
  adr006Title: 'Отказоустойчивость',
  adr006Short: 'Изоляция фоновых задач и маркеры жизни',
  adr006Ctx:
    'Collector и Analyzer — фоновые процессы без HTTP API; у каждого несколько независимых задач (сбор метрик, парсинг логов, экспорт Prometheus, маркер жизни), и падение одной не должно останавливать остальные.',
  adr006Sol:
    'Задачи запускаются через asyncio.gather(..., return_exceptions=True), внутри каждой — свой try/except с логированием; маркер жизни /tmp/*-alive обновляется каждые 10 секунд для Docker healthcheck; при SIGTERM процессы корректно завершаются и удаляют маркер.',
  adr006Gain:
    'Изоляция отказов и отсутствие каскадных сбоев; healthcheck видит зависание; сервисы переживают сетевые микросбои и рестарты БД.',
  adr007Title: 'Безопасный ключ',
  adr007Short: 'Сравнение API-ключа через compare_digest',
  adr007Ctx:
    'ADMIN_API_KEY защищает мутации API и передаётся в заголовке X-API-Key. Обычное сравнение == завершается на первом несовпавшем символе, поэтому по времени ответа можно угадывать префикс ключа.',
  adr007Sol:
    'Зависимость verify_admin_key сравнивает ключ через secrets.compare_digest (constant-time); при отсутствии или несовпадении возвращается 401.',
  adr007Gain:
    'Длина совпадения не утекает по времени ответа; единая точка проверки для всех защищённых эндпоинтов.',
  adr008Title: 'Graceful AI',
  adr008Short: 'Fallback вместо отказа при сбое LLM',
  adr008Ctx:
    'Внешний AI — слабое звено: квоты, таймауты, платёжные ошибки и недоступность GigaChat не должны останавливать обработку событий.',
  adr008Sol:
    'При ошибке LLM инцидент создаётся по FALLBACK_INCIDENT (unclassified, MEDIUM, unknown) с меткой llm_fallback=true; эмбеддинги переходят на FallbackEmbedder (локальная модель), а для известных типов событий работает pattern matching без LLM.',
  adr008Gain:
    'Ни одно событие не теряется: LLM улучшает разбор, но не блокирует его; в интерфейсе видно, какие инциденты получены резервным путём.',
  adr009Title: 'Метрики',
  adr009Short: 'Prometheus-метрики API и Collector',
  adr009Ctx:
    'Нужны метрики самого приложения для Prometheus и Grafana без самописного дашборда и без зависимости Collector от FastAPI.',
  adr009Sol:
    'Collector использует prometheus_client с отдельным REGISTRY и синхронным HTTP-сервером на :9109; API отдаёт HTTP-метрики через prometheus-fastapi-instrumentator на /metrics; объявлены Gauge/Counter для метрик, событий, аномалий, инцидентов, агрегации и pattern matching.',
  adr009Gain:
    'Стандартный pull-формат: Prometheus и Grafana видят приложение как любой exporter; метрики Collector изолированы от метрик API.',
  adr010Title: 'Схема БД',
  adr010Short: 'init-db.sql как единственный источник истины',
  adr010Ctx:
    'Схема меняется часто, а Alembic-миграции для соло-проекта с TimescaleDB (hypertables, составные PK) — лишний ритуал и источник ошибок.',
  adr010Sol:
    'Единственный источник истины — deploy/init-db.sql с IF NOT EXISTS / ON CONFLICT DO NOTHING, применяется при первом старте пустого тома; для существующих баз — идемпотентные скрипты scripts/migrate_*.py (например, raw_event_ids) или SQL вручную после бэкапа.',
  adr010Gain:
    'Нулевая рассинхронизация схемы и кода для новой базы; схема читается одним файлом; TimescaleDB-операции (create_hypertable) проще в чистом SQL.',
  adr011Title: 'SPA-фронт',
  adr011Short: 'React SPA на Vite + nginx-статика',
  adr011Ctx:
    'Фронтенд должен жить независимо от API, отдаваться как статика и деплоиться отдельным образом.',
  adr011Sol:
    'React 19 + TypeScript + Vite собираются в статику, которая отдаётся nginx-контейнером; nginx проксирует /api/ и /health на api:8000; маршруты SPA (/dashboard, /incidents, /metrics, /events, /health, /about) обрабатываются try_files → index.html.',
  adr011Gain:
    'Мгновенная загрузка и кэширование статики; API — только JSON; фронтенд и бэкенд собираются и деплоятся независимо в одном CI.',
  adr012Title: 'Доступ к API',
  adr012Short: 'Публичное чтение, запись по X-API-Key',
  adr012Ctx:
    'Демо должно быть открытым для интервьюеров, но запись нельзя отдавать всем; полноценная аутентификация с сессиями и JWT для внутреннего инструмента избыточна.',
  adr012Sol:
    'Чтение (GET) публично, мутации (POST) требуют X-API-Key; ключ хранится в localStorage и подставляется Axios-интерцептором, при 401 открывается ApiKeyGate; POST /incidents/search и /docs/ask публичны.',
  adr012Gain:
    'Портфолио-режим без регистрации и без риска испортить данные; ключ не попадает в клиентский бандл; простая модель для расширения до JWT в будущем.',
  adr013Title: 'Единый вход',
  adr013Short: 'Traefik: один домен и TLS для всех сервисов',
  adr013Ctx:
    'Наружу должен торчать один порт 443, а сервисов много: SPA, API, Swagger, метрики, Grafana.',
  adr013Sol:
    'Traefik как edge-router в Docker-сети: Host + PathPrefix для SPA, /api со stripPrefix, отдельный роутер для /docs, /metrics, /health, /grafana/ без stripPrefix; TLS через certresolver; внутренний nginx остался только во frontend-образе.',
  adr013Gain:
    'Никаких лишних открытых портов, единый домен и автопродление сертификатов; SSE работает без буферизации; Grafana корректно работает под sub-path.',
  adr014Title: 'Абстракция эмбеддингов',
  adr014Short: 'GigaChat → локальная e5 без простоя',
  adr014Ctx:
    'Эмбеддинги считались только через GigaChat: квота 402, недоступность API или пустой ключ ломали RAG-поиск, а fallback возвращал нулевые векторы — поиск давал случайные результаты. Офлайн-демо без ключа было невозможно.',
  adr014Sol:
    'Введён BaseEmbedder с реализациями GigaChatEmbedder, LocalEmbedder (sentence-transformers, ленивая загрузка в потоке) и FallbackEmbedder (primary → fallback). Фабрика create_embedder выбирает local-only или цепочку GigaChat → Local; Analyzer при старте проверяет OAuth и переключает провайдера на local при 402/5xx/сети.',
  adr014Gain:
    'RAG и семантический поиск работают при недоступности GigaChat; офлайн-режим и демо без ключа; переключение провайдера в рантайме без изменения кода-потребителя.',
  adr015Title: 'Метаданные эмбеддера',
  adr015Short: 'Коллекции помнят, кто строил векторы',
  adr015Ctx:
    'После появления двух провайдеров коллекции ChromaDB могли содержать векторы из разных векторных пространств при одинаковой размерности 1024 — поиск возвращал нерелевантные результаты без ошибок. FallbackEmbedder мог фактически ответить другим провайдером, чем сконфигурировано.',
  adr015Sol:
    'В metadata коллекций пишется идентификатор фактического провайдера (embedder.last_identity). Коллекция считается актуальной, если stored_id входит в possible_identities() и совпадает число документов; иначе пересоздаётся. /docs/ask при расхождении ставит переиндексацию в BackgroundTasks.',
  adr015Gain:
    'Векторы разных моделей не смешиваются; переиндексация запускается только при реальной необходимости; старые коллекции без метаданных мигрируют автоматически.',
  adr016Title: 'Батчевая переиндексация',
  adr016Short: 'Тысячи инцидентов — пачками, без лишних токенов',
  adr016Ctx:
    'Полная переиндексация при каждом старте или смене провайдера на большой базе означала огромные списки в памяти, долгие последовательные запросы к GigaChat и блокировку ответа API.',
  adr016Sol:
    'Инциденты синхронизируются по множеству id (to_add / to_delete), GigaChat-эмбеддинги отправляются пачками по 32 текста, новые коллекции строятся батчами по 100 инцидентов. Смена провайдера запускает _reindex_after_switch в фоне под asyncio.Lock; при DimensionMismatchError коллекции пересоздаются.',
  adr016Gain:
    'Рестарт с актуальной коллекцией — быстрая проверка счётчиков; рост БД не приводит к огромным запросам; кнопка переключения провайдера отвечает мгновенно.',
  adr017Title: 'RAG-чат по документации',
  adr017Short: 'Ответы по docs/ на GigaChat и Qwen2.5',
  adr017Ctx:
    'На /about нужен публичный чат по документации, отвечающий только по содержимому docs/ и позволяющий сравнить облачную и локальную модель без смены глобальных настроек.',
  adr017Sol:
    'Markdown из docs/ чанкуется (900 символов, перекрытие 100, границы по ##) и индексируется в project_docs. POST /api/v1/docs/ask ищет top-4 по эмбеддингу вопроса и генерирует ответ через GigaChat-2 или LocalLLM (Qwen2.5-0.5B, transformers CPU, ленивая загрузка, жадный декодинг). Для 0.5B — короткий промпт с нумерованными фрагментами и повтором правил.',
  adr017Gain:
    'Публичная витрина RAG без административного ключа; ограниченный расход (top-4, короткие ответы); сравнение моделей на одном контексте; документация переиндексируется автоматически.',
  adr018Title: 'Паттерн-матчинг событий',
  adr018Short: 'Типовые SSH-события — без вызова LLM',
  adr018Ctx:
    'Каждое событие безопасности отправлялось в GigaChat, что давало сотни одинаковых запросов на типовых SSH-атаках и быстро расходовало квоту.',
  adr018Sol:
    'KNOWN_PATTERNS покрывают ssh_failed_login, ssh_invalid_user, ssh_accepted_login, sudo_command, session_opened (техника, severity, шаблон описания). При совпадении инцидент создаётся без LLM (llm_fallback=false); TRIVIAL_EVENTS создают информационный инцидент без LLM; для остальных работает RAG + GigaChat. Управляется LLM_PATTERN_MATCHING_ENABLED.',
  adr018Gain:
    'Экономия ~70–80% токенов; детерминированный разбор одинаковых событий; работа без GigaChat для известных паттернов; метрики pattern_matched / llm_called.',
  adr019Title: 'Адаптивная агрегация',
  adr019Short: 'Один инцидент на серию, окно по интенсивности',
  adr019Ctx:
    'При SSH brute-force за минуту появляются десятки событий: инцидент на каждое событие и вызов LLM на каждое нецелесообразны, а фиксированное окно плохо подходит при разной интенсивности.',
  adr019Sol:
    'Окно агрегации зависит от числа необработанных WARNING за 10 минут (≥20 → 5 мин, ≥5 → 15, ≥2 → 30, иначе 60). SQL группирует по event_type с ARRAY_AGG(DISTINCT source_ip) и ARRAY_AGG(id); инцидент хранит raw_event_ids (INTEGER[] с GIN-индексом), deprecated raw_event_id оставлен для совместимости.',
  adr019Gain:
    'Один инцидент на серию с полным списком IP и событий; число вызовов LLM не растёт линейно; окно и пороги настраиваются через AGGREGATION_*; миграция существующих данных — scripts/migrate_incident_events.py.',
  adr020Title: 'CA-бандл для SSL',
  adr020Short: 'GigaChat и HuggingFace с проверкой SSL',
  adr020Ctx:
    'GigaChat требует сертификаты Минцифры, а загрузка моделей с HuggingFace — системные CA. Указание SSL_CERT_FILE только на один сертификат ломало HTTPS-запросы к другому сервису.',
  adr020Sol:
    'entrypoint-ca.sh при старте контейнера собирает /tmp/ca-bundle.crt из системного ca-certificates.crt и всех /certs/*.crt. REQUESTS_CA_BUNDLE и SSL_CERT_FILE указывают на бандл, SSL_CERT_DIR=/certs; ANONYMIZED_TELEMETRY=False отключает шумную телеметрию ChromaDB.',
  adr020Gain:
    'GigaChat и HuggingFace работают одновременно с проверкой SSL; сертификаты не запекаются в образ; единый механизм для api и analyzer.',
  adr021Title: 'CI/CD',
  adr021Short: 'lint → test → build → publish → deploy',
  adr021Ctx:
    'Нужно автоматически проверять изменения, собирать образы всех сервисов и обновлять сервер при пуше в main, не собирая образы на сервере.',
  adr021Sol:
    'Workflow ci.yml: lint (ruff), test (pytest), docker-build (матрица api/collector/analyzer/frontend), publish в Docker Hub (latest + sha), SSH-деплой в /opt/infra-sentinel (git pull --ff-only, compose pull, up -d --no-build), Telegram-уведомления об успехе и ошибке.',
  adr021Gain:
    'Сломанный код или Dockerfile ловится до деплоя; сервер только тянет готовые образы; тег sha показывает, какой коммит в контейнере.',

  // ─── About: links & footer ───
  aboutLinksTitle: 'Ресурсы',
  linkRepoDesc: 'Исходный код, CI/CD, Docker-образы',
  linkDocsDesc: 'Интерактивная спецификация API',
  linkGrafanaDesc: 'Дашборды мониторинга и логи',
  aboutDocsProject: 'Документация проекта',
  linkDocsProjectDesc: 'Архитектура, ADR, база знаний по стеку и SOC-материалы',
  aboutFooterVersion: 'Версия',
  aboutFooterCommit: 'Commit',
  aboutFooterBuild: 'Сборка',

  // ─── AI-сводка ситуации (по запросу) ───
  aiOverviewTitle: 'AI Situation Summary',
  aiOverviewHint:
    'GigaChat проанализирует инциденты, события, аномалии и метрики за выбранный период. Запрос к LLM — только по нажатию.',
  aiMetricsTitle: 'AI Metrics Analysis',
  aiMetricsHint:
    'GigaChat оценит динамику метрик и найденные аномалии за выбранный период и предложит следующие шаги.',
  aiEventsTitle: 'AI Events Analysis',
  aiEventsHint:
    'GigaChat разберёт типы событий, активные Source IP и связанные инциденты за период.',
  aiAsk: 'Спросить AI',
  aiRefresh: 'Обновить анализ',
  aiThinking: 'Анализирую данные…',
  aiIdleHint:
    'Нажмите кнопку — AI изучит данные за период и даст краткую сводку с рекомендациями. Токены расходуются только по запросу.',
  aiError: 'AI-анализ недоступен: проверьте настройки GigaChat или попробуйте позже.',
  aiGenerated: 'Сформировано',
  aiSources: 'Источники',
  aiPeriod: 'Период',
  aiHours: 'ч',
  aiAskIncident: 'Спросить AI',
  aiIncidentTitle: 'AI-разбор инцидента',
  aiIncidentHint:
    'Детальный разбор: причина, оценка угрозы, MITRE и шаги реагирования. Запрос к LLM — только по нажатию.',
  colAi: 'AI',

  // ─── Metrics / Events: сводки и графики ───
  metricsAvgShort: 'среднее',
  metricsMaxShort: 'максимум',
  metricsTableTitle: 'Latest Metrics',
  eventsTotal: 'Events',
  eventsUniqueIps: 'Unique Source IPs',
  eventsHighCritical: 'HIGH / CRITICAL',
  eventsTopType: 'Top Event Type',
  eventsByTypeTitle: 'Security Events by Type',
  eventsOverTime: 'Events Over Time',
  eventsBySeverityTitle: 'Events by Severity',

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

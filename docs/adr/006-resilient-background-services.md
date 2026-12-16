# ADR 006: Устойчивые фоновые сервисы через asyncio.gather

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

Сервисы Collector и Analyzer — это фоновые процессы, которые не имеют HTTP API.
У каждого сервиса несколько независимых задач, которые должны работать
параллельно:

**Collector:**
- Сбор метрик (CPU, память, диск, сеть) → запись в БД
- Чтение security log → парсинг событий → запись в БД
- Экспорт метрик Prometheus → HTTP-сервер на порту 9109
- Файл-маркер жизни → Docker healthcheck

**Analyzer:**
- Детекция аномалий (Isolation Forest)
- Анализ инцидентов (LLM + RAG)
- Файл-маркер жизни → Docker healthcheck

Ключевой вопрос: что делать, если одна из задач падает?

### Рассмотренные варианты

1. **Запуск последовательно (одна после другой)**
   − Минус: если первая задача зависнет, остальные никогда не запустятся.

2. **`asyncio.create_task` без обработки ошибок**
   − Минус: исключение в задаче будет потеряно или приведёт к неясному поведению.

3. **`asyncio.gather(..., return_exceptions=True)` (выбрано)**
   − Каждая задача работает независимо.
   − Падение одной не останавливает остальные.
   − Исключения возвращаются в результат, а не выбрасываются.

### Принятое решение

Использовать `asyncio.gather` с `return_exceptions=True`:

```python
# infra_sentinel/collector/main.py


async def run_collectors():
    settings = Settings()
    metrics_collector = MetricsCollector(settings)
    security_collector = SecurityLogCollector(settings)

    await asyncio.gather(
        _touch_alive_marker(),
        metrics_collector.run(),
        security_collector.run(),
        return_exceptions=True,  # ← ключевой параметр
    )
```

Каждый сборщик имеет собственный `try/except` внутри цикла `run()`, поэтому
исключения не доходят до `gather` — они логируются на месте:

```python
async def run(self):
    while self._running:
        try:
            await self.collect_one_cycle()
        except Exception:
            logger.exception("Error during collection cycle")
        await asyncio.sleep(self.settings.collector.metrics_interval_seconds)
```

### Последствия

**Плюсы:**
- **Изоляция отказов:** если MetricsCollector упадёт из-за ошибки БД,
  SecurityLogCollector продолжит работу.
- **Нет каскадных сбоев:** падение одного компонента не уносит за собой другие.
- **Простая отладка:** исключения логируются с трассировкой, но не прерывают работу.

**Минусы:**
- `return_exceptions=True` означает, что `gather` **никогда** не выбросит
  исключение. Нужно явно проверять результаты, если это важно.
- В текущей реализации результаты `gather` не проверяются — исключения
  обрабатываются внутри каждой корутины.

### Файл-маркер жизни

Поскольку образы Collector и Analyzer не содержат `curl` или `wget`,
Docker healthcheck проверяет наличие файла `/tmp/*-alive`:

```python
ALIVE_MARKER = Path("/tmp/collector-alive")


async def _touch_alive_marker():
    while True:
        with suppress(OSError):
            ALIVE_MARKER.touch()
        await asyncio.sleep(10)
```

Файл обновляется каждые 10 секунд. При остановке процесса файл удаляется,
и healthcheck сразу показывает проблему.

### Связанные файлы

- `infra_sentinel/collector/main.py` — точка входа Collector
- `infra_sentinel/analyzer/main.py` — точка входа Analyzer
- `deploy/docker-compose.yml` — healthcheck контейнеров

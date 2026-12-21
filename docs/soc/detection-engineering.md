# Detection engineering: правила, корреляция и качество

Как превращать данные в детекции, которые не шумят и действительно ловят
атаки: жизненный цикл правила, Sigma, stateful-корреляция, метрики SOC,
тестирование и дорожная карта Infra-Sentinel.

## Что такое detection engineering

Detection engineering — дисциплина проектирования, тестирования и поддержки
правил обнаружения. Она отвечает на вопросы: какие угрозы мы ловим, на каких
данных, как правило себя ведёт, сколько ложных срабатываний даёт и как мы
узнаем, что оно перестало работать.

История:

- **1998 — Snort**: сигнатурные правила для сети, текстовый формат.
- **2013/2015 — MITRE ATT&CK**: общий язык для описания техник и покрытия.
- **2017 — Sigma** (Флориан Рот): YAML-правила, конвертируемые в разные
  SIEM. Появляется практика **detection as code** — правила в Git, ревью, CI.
- **2019+ — purple teaming и Atomic Red Team**: проверка детекций реальными
  техниками в контролируемой среде.
- **2020-е — detection-as-code платформы** (Panther, SigmaHQ, Elastic
  detection rules, Splunk ESCU) и метрики качества детекций.

## Жизненный цикл детекции

1. **Требование** — какую угрозу/технику ловим (например, T1110 Brute Force).
2. **Источник данных** — какие логи/события нужны и есть ли они.
3. **Правило** — логика: сигнатура, порог, последовательность, аномалия.
4. **Тест** — проверка на синтетике и реальных данных, оценка FP/FN.
5. **Деплой** — версионирование, ревью, раскатка.
6. **Тюнинг** — исключения, пороги, базовая линия по обратной связи.
7. **Измерение** — срабатывания, FP-rate, покрытие, время реакции.
8. **Пересмотр** — при изменении среды, новых техниках, инцидентах.

## Sigma-правила

Sigma — открытый формат описания детекций. Правило состоит из:

- `title`, `id`, `status`, `description`, `author`, `date`;
- `logsource` — источник (`product: linux`, `service: sshd`/`auth`);
- `detection` — `selection`/`filter`/`condition`;
- `falsepositives`, `level`, `tags` (например, `attack.t1110`).

Пример: brute-force SSH по `auth.log`.

```yaml
title: SSH Brute Force - Multiple Failed Logins
id: 6f8a3c2e-1b4d-4e7a-9c1f-sshbruteforce
status: experimental
description: Множественные неудачные попытки SSH-входа с одного IP
logsource:
  product: linux
  service: auth
detection:
  selection:
    EventType: ssh_failed_login
  timeframe: 5m
  condition: selection | count() by source_ip > 10
falsepositives:
  - Ошибка в скрипте с неверным ключом
  - Легитимный мониторинг доступности
level: medium
tags:
  - attack.credential_access
  - attack.t1110
```

Пример: успешный вход после серии неудач (stateful-корреляция).

```yaml
title: SSH Success After Multiple Failures
id: 2a9d1f7c-5e3b-4a8d-b6c2-sshsuccessafterfail
status: experimental
description: Успешный SSH-вход с того же IP после серии неудачных попыток
logsource:
  product: linux
  service: auth
detection:
  failures:
    EventType: ssh_failed_login
  success:
    EventType: ssh_accepted_login
  timeframe: 10m
  condition: failures | count() by source_ip > 5 and success
falsepositives:
  - Пользователь забыл пароль и затем ввёл верный
level: high
tags:
  - attack.credential_access
  - attack.initial_access
  - attack.t1110
  - attack.t1078
```

Sigma-правила можно конвертировать в Splunk, Elastic, QRadar, Microsoft
Sentinel через `pySigma` и соответствующие backend-плагины. В Infra-Sentinel
правила пока реализованы в коде (`KNOWN_PATTERNS`), но формат Sigma —
естественный следующий шаг.

## Корреляция: сигнатуры, пороги, последовательности

- **Сигнатура** — совпадение одного события с шаблоном (`Invalid user`).
- **Порог** — N событий за окно (10 неудачных входов за 5 минут).
- **Последовательность (stateful)** — событие B после события A в окне:
  успешный вход после серии неудач; `sudo` после входа с нового IP;
  создание пользователя после `sudo`.
- **Сущностная корреляция** — группировка по сущности: IP, пользователь,
  хост, процесс.
- **Аномалия** — отклонение от базовой линии (Isolation Forest, UEBA).
- **Отсутствие события** — «не пришло ожидаемое» (нет логов с хоста,
  остановился auditd) — тоже детекция.

## Качество алертов

Хороший алерт:

- **Actionable** — из него понятно, что делать.
- **Контекстный** — хост, пользователь, IP, время, ссылка на график/логи.
- **Точный** — минимум FP, но не в ущерб FN.
- **Дедуплицированный** — одна серия = один инцидент (агрегация).
- **Приоритизированный** — severity/risk, а не «всё критично».
- **Проверяемый** — есть тест и понятная логика.

Инструменты борьбы с шумом: пороги и `for:`, исключения (whitelist),
агрегация серий, suppression-правила на время работ, risk-based alerting,
обратная связь от аналитика (FP-разметка).

## Метрики SOC

| Метрика | Что означает | Как считать |
|---|---|---|
| MTTD (Mean Time To Detect) | среднее время от события до обнаружения | timestamp инцидента − timestamp события |
| MTTA (Mean Time To Acknowledge) | время до подтверждения | `acknowledged_at` − `created_at` |
| MTTR (Mean Time To Respond/Resolve) | время до закрытия/устранения | закрытие − обнаружение |
| FP rate | доля ложных срабатываний | FP / (TP + FP) |
| Precision / Recall | точность / полнота детекции | TP / (TP + FP), TP / (TP + FN) |
| Coverage | доля техник ATT&CK с детекцией | покрытые техники / целевые |
| Alert volume | алертов на аналитика в смену | журнал алертов |
| Dwell time | время присутствия атакующего до обнаружения | по инцидентам |

В Infra-Sentinel уже есть данные для части метрик: `acknowledged_at`,
`created_at`, статусы, `llm_fallback`, счётчики Prometheus
(`incidents_pattern_matched_total`, `incidents_llm_called_total`,
`incidents_aggregated_groups_total`). Нет готовых дашбордов MTTD/MTTR и
FP-rate — это точка роста.

## Тестирование детекций

- **Юнит-тесты логики** — на синтетических событиях (как в
  `tests/analyzer/test_llm_agent.py`).
- **Реальные датасеты** — replay исторических логов, проверка FP на фоне.
- **Atomic Red Team / Caldera** — выполнение техник ATT&CK в тестовой среде
  и проверка, что детекция сработала.
- **Purple team** — совместные учения red/blue.
- **CI** — lint правил, проверка схемы Sigma, прогон тестов при изменении
  правил.

## Текущее состояние Infra-Sentinel

Что уже есть:

- `KNOWN_PATTERNS` — 5 детерминированных правил для SSH/sudo/сессий
  (T1110, T1110.001, T1078, T1548.003, T1021.004).
- `TRIVIAL_EVENTS` — INFO-события не отправляются в LLM.
- Адаптивная агрегация WARNING-событий по `event_type` (окно 5–60 минут,
  `raw_event_ids`, ARRAY_AGG по IP).
- Isolation Forest для метрик.
- RAG + GigaChat для нестандартных событий и AI-разбор по запросу.
- Метрики Prometheus: `incidents_pattern_matched_total`,
  `incidents_llm_called_total`, `incidents_aggregated_*`.
- Тесты (148+) и CI (ruff, pytest, сборка образов).

Чего не хватает для высокого уровня:

1. **Sigma-совместимые правила** и их конвертация/тестирование.
2. **Stateful-корреляция**: success-after-failure, новый IP для пользователя,
   `sudo` после входа с нового IP, цепочки privilege escalation.
3. **Больше источников**: journald, auditd, nginx, firewall, Windows, cloud.
4. **Обогащение**: GeoIP, ASN, репутация IP, IoC-фиды.
5. **Метрики качества**: MTTD/MTTR/FP-rate, дашборды, отчёты смены.
6. **Detection-as-code**: правила в отдельных файлах, ревью, CI-проверка.
7. **SOAR-lite**: безопасные автоматические действия с подтверждением
   (блок IP, тикет, эскалация).
8. **Evals для LLM** и обратная связь от аналитика.

## Дорожная карта (приоритеты)

| Приоритет | Задача | Зачем |
|---|---|---|
| P0 | Stateful-корреляция SSH (успех после неудач) | ловит реальную компрометацию, а не только шум |
| P0 | Timestamp из лога + сохранение позиции чтения | точная хронология и отсутствие потерь |
| P0 | RBAC и аудит действий | соответствие модели доступа SOC |
| P1 | Sigma-правила + тесты | масштабируемость и переносимость детекций |
| P1 | Обогащение IP (GeoIP/репутация) | приоритизация и контекст |
| P1 | Метрики MTTD/MTTR/FP-rate + дашборд | управление качеством SOC |
| P1 | Evals для LLM/RAG + feedback loop | контроль качества AI |
| P2 | SOAR-lite (блок IP, тикеты) | сокращение времени реакции |
| P2 | UEBA/risk scoring | поведенческие аномалии |

См. также: [incident-response.md](incident-response.md),
[mitre-techniques.md](mitre-techniques.md), [linux-logging.md](linux-logging.md),
[threat-intelligence.md](threat-intelligence.md), [ai-in-soc.md](ai-in-soc.md).

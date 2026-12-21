# База знаний SOC-аналитика

Раздел для тех, кто работает с Infra-Sentinel как с SOC-инструментом: что такое
мониторинг и наблюдаемость, откуда взялись SOC, SIEM и MITRE ATT&CK, как
устроено реагирование на инциденты, как читать метрики и логи, как работает
детекция аномалий и чем полезен AI-ассистент.

Все файлы этой папки автоматически индексируются в RAG-чат `project_docs`
(`docs/soc/*.md`), поэтому вопросы на странице `/about` и AI-сводки на
Dashboard/Metrics/Events/Incidents опираются в том числе на эти материалы.

## Состав раздела

### Основы и история

| Документ | О чём |
|---|---|
| [soc-history.md](soc-history.md) | История SOC, SIEM, SOAR, EDR/XDR, MITRE ATT&CK, Sigma, OCSF и AI в безопасности: хронология, причины появления инструментов, как индустрия пришла к текущему стеку |
| [security-glossary.md](security-glossary.md) | Глоссарий терминов: SOC, SIEM, SOAR, EDR, XDR, UEBA, MTTD/MTTR, TP/FP/FN, MITRE, CVE/CVSS/CWE/EPSS/KEV, RAG, эмбеддинги, векторный поиск, термины проекта |
| [monitoring-basics.md](monitoring-basics.md) | Наблюдаемость и мониторинг: метрики, логи, трейсы; CPU/RAM/Disk/Network; load average; методы USE/RED/Golden Signals; пороги и алертинг; SLO/SLI |
| [prometheus-guide.md](prometheus-guide.md) | Prometheus: история, pull-модель, exporters, типы метрик, PromQL, чтение графиков Grafana, метрики Infra-Sentinel |
| [anomaly-detection.md](anomaly-detection.md) | Аномалии в метриках: статистика, Isolation Forest, unsupervised-подход, интерпретация score, ложные срабатывания, реализация в проекте |

### Практика SOC

| Документ | О чём |
|---|---|
| [incident-response.md](incident-response.md) | Жизненный цикл инцидента, роли L1/L2/L3, классификация MITRE, сценарии (brute-force SSH, аномалия CPU, утечка памяти, заполнение диска, подозрительный sudo), эскалация, ложные срабатывания, пост-инцидентный разбор |
| [ssh-attacks.md](ssh-attacks.md) | История SSH, типы атак, чтение `/var/log/auth.log`, признаки взлома, защита (fail2ban, ключи, сертификаты, MFA), действия при успешном входе с незнакомого IP |
| [linux-logging.md](linux-logging.md) | Откуда берутся логи: syslog → rsyslog → journald → auditd; форматы, ротация, целостность, централизованный сбор, ограничения проекта |
| [detection-engineering.md](detection-engineering.md) | Detection as code, Sigma-правила, stateful-корреляция, качество алертов, метрики SOC (MTTD/MTTR/FP-rate), тестирование детекций, дорожная карта проекта |
| [mitre-techniques.md](mitre-techniques.md) | Справочник топ-10 техник MITRE ATT&CK в контексте Linux, связь с типами событий и правилами `KNOWN_PATTERNS`, использование при триаже |
| [threat-intelligence.md](threat-intelligence.md) | Threat intel: типы, IoC, Pyramid of Pain, фиды, обогащение (GeoIP/ASN/репутация), уязвимости (CVE/CVSS/EPSS/KEV), место в пайплайне SOC |
| [ai-in-soc.md](ai-in-soc.md) | История AI в безопасности, где LLM реально помогает (триаж, объяснения, RAG), риски (галлюцинации, prompt injection, утечки), принципы «AI как copilot», реализация в Infra-Sentinel |

## Как читать

**Новичку в SOC (аналитик L1):**

1. [security-glossary.md](security-glossary.md) — освоить термины.
2. [soc-history.md](soc-history.md) — понять, зачем нужны SOC/SIEM/SOAR.
3. [monitoring-basics.md](monitoring-basics.md) — научиться читать метрики.
4. [ssh-attacks.md](ssh-attacks.md) и [incident-response.md](incident-response.md) —
   самые частые инциденты и порядок действий.
5. [mitre-techniques.md](mitre-techniques.md) — научиться называть технику.

**Инженеру детекций / L2:**

1. [detection-engineering.md](detection-engineering.md) — как строить и
   тестировать правила.
2. [anomaly-detection.md](anomaly-detection.md) — как работает Isolation Forest
   и как настраивать пороги.
3. [prometheus-guide.md](prometheus-guide.md) — метрики и PromQL.
4. [linux-logging.md](linux-logging.md) — источники данных и их ограничения.
5. [threat-intelligence.md](threat-intelligence.md) — обогащение и IoC.

**Для понимания AI-части:**

1. [ai-in-soc.md](ai-in-soc.md) — роль LLM и RAG в SOC.
2. [security-glossary.md](security-glossary.md) — раздел про AI и данные.
3. [../adr/005-rag-pipeline-chromadb-gigachat.md](../adr/005-rag-pipeline-chromadb-gigachat.md),
   [../adr/017-docs-rag-chat-local-llm.md](../adr/017-docs-rag-chat-local-llm.md).

## Хронология в одном взгляде

| Год | Событие |
|---|---|
| 1980 | Джеймс Андерсон публикует работу о мониторинге угроз — предтеча IDS |
| 1986 | Первый закон об управлении информационной безопасностью (FISMA-предшественник) |
| 1988 | Червь Морриса; создан CERT/CC |
| 1995 | Протокол SSH-1 (Тату Юлёнен); первые коммерческие межсетевые экраны |
| 1998 | Snort; создание CVE (MITRE) |
| 1999 | OpenSSH; основание ArcSight |
| 2003 | Splunk; начало эпохи log management |
| 2005 | Gartner объединяет SIM и SEM в термин SIEM; CVSS v1 |
| 2006 | CWE; NIST SP 800-61 (реагирование на инциденты) |
| 2007 | YARA |
| 2010 | Zero Trust (Forrester); UEBA-подходы |
| 2011 | Cyber Kill Chain (Lockheed Martin); systemd-journald |
| 2012 | Prometheus (SoundCloud); MISP; STIX/TAXII |
| 2013 | MITRE ATT&CK (публичная версия — 2015); термин EDR (Gartner) |
| 2014 | Grafana; термин UEBA (Gartner) |
| 2015 | SOAR (Gartner); CVSS v3.0 |
| 2017 | Sigma (Florian Roth); WannaCry/NotPetya |
| 2018 | Prometheus graduated в CNCF; Loki; XDR |
| 2019 | OpenTelemetry (слияние OpenTracing и OpenCensus); CVSS v3.1 |
| 2020 | SolarWinds; RAG (Lewis et al.); ATT&CK sub-techniques |
| 2022 | ChatGPT; OCSF (AWS + Splunk); CISA KEV |
| 2023 | Microsoft Security Copilot; CVSS v4.0; OWASP Top 10 for LLM |
| 2024 | regreSSHion (CVE-2024-6387); массовое внедрение AI-ассистентов в SOC |

## Как Infra-Sentinel соотносится с полным SOC-стеком

| Слой SOC | Полный стек | В Infra-Sentinel |
|---|---|---|
| Источники | EDR, firewall, IDS/NDR, DNS, cloud, Windows | Linux-хост: `auth.log` + psutil-метрики |
| Нормализация | ECS/OCSF, pipeline | своя схема `security_events` / `metrics` |
| SIEM | корреляция, хранение, поиск | PostgreSQL + TimescaleDB + ChromaDB |
| Детекции | Sigma, stateful-корреляция, UEBA | 5 паттернов `KNOWN_PATTERNS`, Isolation Forest, адаптивная агрегация |
| Триаж | очереди, SLA, назначения | инциденты, статусы, комментарии, bulk-ack |
| SOAR | playbooks, интеграции | AI-сводки и рекомендации по запросу (без авто-действий) |
| Наблюдаемость | Prometheus, Grafana, Loki | Prometheus, Grafana, Loki, Promtail |
| AI | Copilot, RAG по базе знаний | GigaChat-2 + RAG, локальные эмбеддинги e5, локальная Qwen2.5-0.5B |
| Отчётность | MTTD/MTTR, отчёты смены | AI-сводка ситуации по запросу, экспорт CSV |

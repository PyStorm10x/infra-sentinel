# Логи Linux: от syslog до auditd

Откуда берутся события безопасности, как устроены журналы Linux, чем
отличаются `auth.log`, journald и auditd, как читать логи и как не потерять
их при атаке. Документ дополняет [ssh-attacks.md](ssh-attacks.md) и объясняет
границы текущего Collector в Infra-Sentinel.

## История системного логирования

- **1980-е — syslog**: демон `syslogd` появился как часть Sendmail
  (Эрик Оллман). Формат «timestamp host program[pid]: message» стал
  стандартом де-факто.
- **1998 — syslog-ng**: расширяемый демон с фильтрами и маршрутизацией.
- **2001 — RFC 3164** описывает BSD syslog; **2009 — RFC 5424** — современный
  формат с приоритетом, структурными данными и UTF-8.
- **2003–2004 — rsyslog**: высокопроизводительный syslog-демон с модулями,
  очередями и централизованной отправкой. Стандарт в Debian/Ubuntu/RHEL.
- **2005 — Linux Audit** (ядро 2.6.11): подсистема аудита ядра и
  пользовательский `auditd` — syscall-уровень, изменения файлов, `execve`.
- **2011 — systemd-journald**: бинарный журнал systemd с `journalctl`,
  структурированными полями и интеграцией с сервисами. В современных
  дистрибутивах основной источник логов.

## Источники логов Linux

| Источник | Что содержит | Где смотреть |
|---|---|---|
| `auth.log` / `secure` | SSH-входы, `sudo`, PAM, сессии | `/var/log/auth.log` (Debian/Ubuntu), `/var/log/secure` (RHEL) |
| journald | логи systemd-сервисов, ядра, sshd, sudo | `journalctl -u ssh`, `journalctl -p err` |
| auditd | syscall, `execve`, изменения файлов, конфигурации | `/var/log/audit/audit.log`, `ausearch`, `aureport` |
| kernel (`dmesg`) | OOM-kill, ошибки диска, сетевые события | `dmesg`, `journalctl -k` |
| приложения | HTTP-доступы, ошибки, аудит | файлы приложения / stdout контейнеров |
| systemd | запуск/остановка сервисов | `journalctl -u <unit>` |

## Формат `auth.log` и `secure`

Типичная строка:

```text
Mar  8 09:15:00 web-01 sshd[1234]: Failed password for root from 203.0.113.42 port 5022 ssh2
```

- В Debian/Ubuntu используется `auth.log`; в RHEL/CentOS — `/var/log/secure`.
- `sudo` пишет туда же: `sudo: alex : TTY=pts/0 ; PWD=/home/alex ; USER=root ; COMMAND=/bin/bash`.
- PAM пишет сессии: `pam_unix(sshd:session): session opened for user alex`.
- Время в строке — локальное время хоста; формат может быть как `Mar 8 09:15:00`,
  так и ISO-8601 при rsyslog с journald.

## journald: `journalctl`

```bash
# Логи sshd за последний час
journalctl -u ssh --since "1 hour ago"

# Ошибки за сегодня
journalctl -p err --since today

# Логи конкретного процесса/юнита с фильтром
journalctl -u sshd -g "Failed password"

# Экспорт в JSON для парсинга
journalctl -u ssh -o json --since "1 hour ago" | head

# Размер журнала и очистка старых записей
journalctl --disk-usage
journalctl --vacuum-time=14d
```

journald хранит бинарный журнал (`/var/log/journal` или `/run/log/journal`),
поддерживает ротацию и лимиты (`SystemMaxUse`, `MaxRetentionSec`).

## auditd: аудит ядра

`auditd` — самый мощный источник для детекций на Linux: он видит системные
вызовы и изменения файлов, которые не попадают в `auth.log`.

Примеры правил (`/etc/audit/rules.d/audit.rules`):

```text
# Изменения критичных файлов
-w /etc/passwd -p wa -k identity
-w /etc/shadow -p wa -k identity
-w /etc/sudoers -p wa -k privilege
-w /etc/ssh/sshd_config -p wa -k sshd_config
-w /root/.ssh/authorized_keys -p wa -k ssh_keys

# Запуск подозрительных утилит
-w /usr/bin/curl -p x -k network_tools
-w /usr/bin/wget -p x -k network_tools

# Изменение cron и systemd
-w /etc/cron.d -p wa -k cron
-w /etc/systemd/system -p wa -k systemd
```

Команды:

```bash
# События по ключу
ausearch -k identity --start today

# Отчёт по изменениям файлов
aureport -f --summary

# Проверка статуса аудита
auditctl -s
```

Важно: атакующий может попытаться остановить `auditd` или очистить правила —
это техника T1562 (Impair Defenses). Нужен контроль состояния сервиса и
неизменяемость правил (`-e 2`).

## Ротация и хранение

- **logrotate** (`/etc/logrotate.conf`, `/etc/logrotate.d/*`) — ротация по
  размеру/времени, сжатие, хранение N копий, `copytruncate` для открытых
  файлов. Без ротации логи съедают диск (см. сценарий заполнения диска в
  [incident-response.md](incident-response.md)).
- **journald** — собственные лимиты (`SystemMaxUse`, `MaxFileSec`).
- **auditd** — `max_log_file`, `num_logs`, `max_log_file_action`.

Проверка:

```bash
du -sh /var/log/*
journalctl --disk-usage
logrotate -d /etc/logrotate.conf
```

## Целостность и защита логов

Атакующий, получивший доступ, часто пытается скрыть следы (T1070):

- `history -c`, удаление `.bash_history`, очистка `/var/log/auth.log`;
- остановка rsyslog/journald/auditd (T1562);
- удаление или изменение правил аудита.

Меры:

- **Централизованный сбор логов**: отправка на удалённый сервер (rsyslog
  forward, Promtail/Loki, SIEM) — локальная очистка не уничтожит копию.
- **Append-only / immutable**: `chattr +a` для файлов логов, `-e 2` для
  правил auditd (неизменяемый режим).
- **Контроль разрывов**: алерт на отсутствие событий от хоста, несоответствие
  счётчиков, рестарт сервисов логирования.
- **Права доступа**: логи читает только root/audit-группа.

## Как устроено в Infra-Sentinel

- Collector монтирует `/var/log` хоста read-only (`/var/log:/var/log:ro`) и
  читает `SECURITY_LOG_PATH` (по умолчанию `/var/log/auth.log`).
- Парсер (`infra_sentinel/collector/security_log.py`) распознаёт 5 типов
  событий: `ssh_failed_login`, `ssh_accepted_login`, `ssh_invalid_user`,
  `sudo_command`, `session_opened`.
- Позиция чтения хранится в памяти (при рестарте начинается с конца файла);
  дедупликация — по совпадению `raw_log` за последние 60 секунд.
- Логи контейнеров собираются Promtail через Docker API и отправляются в
  Loki; из JSON-строк инцидентов извлекаются метки `severity`,
  `incident_type`, `status`.
- Timestamp события сейчас — время обработки; формат времени в логе не
  используется.

## Что добавить, чтобы соответствовать высокому уровню

1. **journald/auditd как источники**: читать journald API и `audit.log`,
   добавить типы событий (изменение `authorized_keys`, `sudoers`, cron,
   `execve`).
2. **Timestamp из лога** и идемпотентная обработка с сохранением позиции
   (файл/БД), чтобы не терять события при рестарте.
3. **Централизованный сбор**: rsyslog forward или Vector/Fluent Bit с
   буфером и ретраями.
4. **Контроль целостности**: алерты на остановку auditd/rsyslog, разрывы
   потока событий.
5. **Обогащение**: GeoIP, ASN, репутация IP, привязка к пользователям и
   активам.

См. также: [ssh-attacks.md](ssh-attacks.md),
[incident-response.md](incident-response.md),
[detection-engineering.md](detection-engineering.md),
[../knowledge/loki-promtail.md](../knowledge/loki-promtail.md).

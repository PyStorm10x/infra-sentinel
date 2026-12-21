# SSH-атаки и защита

Самая частая категория инцидентов в Infra-Sentinel — SSH. Этот документ
объясняет историю протокола, типы атак, как читать `/var/log/auth.log`, чем
отличается неудачная попытка от взлома, какие меры защиты работают и что
делать аналитику при успешном входе с незнакомого IP.

## История SSH

- **1995 — SSH-1** (Тату Юлёнен, Университет Хельсинки): защищённый доступ к
  серверам вместо telnet/rlogin. Шифрование трафика, аутентификация по паролю
  и ключам.
- **1996 — SSH-2**: переработанный протокол, исправляющий архитектурные
  недостатки SSH-1. Стандартизирован в **RFC 4251–4254** (2006).
- **1999 — OpenSSH**: свободный форк под OpenBSD, сегодня — стандарт на
  Linux-серверах и в контейнерах.
- **2016 — CVE-2016-6210**: тайминговая утечка при проверке пароля в OpenSSH
  (перечисление пользователей).
- **2018 — CVE-2018-15473**: перечисление пользователей через
  несоответствие времени ответа при неверном имени.
- **2024 — CVE-2024-6387 (regreSSHion)**: критическая уязвимость в OpenSSH
  на glibc — гонка в обработчике сигнала, удалённое выполнение кода без
  аутентификации. Напоминание о важности патчей и мониторинга SSH-доступа.

SSH-протокол использует TCP (порт 22 по умолчанию), шифрование канала,
аутентификацию по паролю, публичному ключу, `keyboard-interactive`, GSSAPI.
На стороне сервера за это отвечает `sshd`.

## Типы SSH-атак

- **Brute-force** — перебор паролей к одному логину (часто `root` или
  словарные имена). В логе — множество `Failed password` / `Invalid user`.
- **Credential stuffing** — подстановка украденных пар «логин/пароль» с
  ботнетов; отличается разнообразием логинов и IP.
- **Password spraying** — один популярный пароль по многим логинам, чтобы не
  блокировать учётку.
- **Key scanning / перебор ключей** — попытки с разными ключами или
  сканирование доступных методов аутентификации.
- **User enumeration** — выявление существующих имён по разнице ответов
  (см. CVE-2018-15473).
- **Эксплуатация уязвимостей sshd** — реже, но критично (CVE-2024-6387);
  следите за обновлениями.
- **Атаки на ключи и агент** — кража приватных ключей, `ssh-agent` forwarding,
  подмена `authorized_keys`.

## Чтение `/var/log/auth.log`

На Debian/Ubuntu события SSH и `sudo` пишутся в `/var/log/auth.log`; на
RHEL/CentOS — в `/var/log/secure`. В контейнере Infra-Sentinel Collector
монтирует `/var/log` хоста read-only и парсит `auth.log`.

Типичные строки:

```text
Mar  8 09:15:00 web-01 sshd[1234]: Failed password for root from 203.0.113.42 port 5022 ssh2
Mar  8 09:15:01 web-01 sshd[1235]: Invalid user admin from 203.0.113.42 port 5023
Mar  8 09:15:10 web-01 sshd[1236]: Accepted publickey for alex from 192.0.2.7 port 5024
Mar  8 09:15:20 web-01 sshd[1237]: Accepted password for root from 203.0.113.42 port 5025
Mar  8 09:16:00 web-01 sudo:    alex : TTY=pts/0 ; PWD=/home/alex ; USER=root ; COMMAND=/bin/bash
```

Разбор строки:

- **timestamp** — время события (в проекте пока используется время обработки;
  в идеале — из лога).
- **host** — имя хоста.
- **sshd[pid]** — процесс и PID.
- **Failed password / Failed publickey** — неудачная аутентификация.
- **Invalid user** — попытка входа под несуществующим пользователем.
- **Accepted password/publickey** — успешный вход.
- **from IP port N** — источник и порт.
- **sudo: user : ... COMMAND=...** — вызов sudo и команда.

Полезные команды:

```bash
# Неудачные попытки по IP
grep "Failed password" /var/log/auth.log | awk '{print $(NF-3)}' | sort | uniq -c | sort -rn

# Успешные входы
grep "Accepted " /var/log/auth.log | tail -50

# Несуществующие пользователи
grep "Invalid user" /var/log/auth.log | awk '{print $8}' | sort | uniq -c | sort -rn

# Неудачные попытки за последний час (journald)
journalctl -u ssh --since "1 hour ago" | grep "Failed password"

# Кто и когда входил (журнал utmp/wtmp)
last -ai | head -30
```

В Infra-Sentinel эти строки парсятся Collector'ом в события
`ssh_failed_login`, `ssh_invalid_user`, `ssh_accepted_login`, `sudo_command`,
`session_opened` (см. `infra_sentinel/collector/security_log.py`).

## Признаки успешного взлома vs неудачной попытки

**Неудачная попытка:**

- только `Failed password` / `Invalid user`;
- нет `Accepted` с того же IP;
- нет новых ключей, пользователей, процессов.

**Признаки компрометации:**

- `Accepted password` с незнакомого IP или для `root`;
- `Accepted publickey` с ключом, которого вы не добавляли;
- новые записи в `~/.ssh/authorized_keys` (в том числе с `from=`, `command=`);
- новые пользователи (`/etc/passwd`), изменения в `sudoers`, новые группы;
- подозрительные cron/systemd-задачи;
- необычные процессы, исходящие соединения, рост трафика;
- очищенная история (`~/.bash_history`), пустой/изменённый `auth.log`;
- новые SSH-ключи в `~/.ssh`, изменения `known_hosts`, `authorized_keys`.

## Защита

- **Ключи вместо паролей:** `PasswordAuthentication no` в `sshd_config`.
- **Запрет root-логина:** `PermitRootLogin no`.
- **Ограничение доступа:** `AllowUsers`, `AllowGroups`, `ListenAddress`,
  firewall/VPN, security groups — SSH только с доверенных адресов.
- **Ограничения в `authorized_keys`:** `from="10.0.0.0/8"`, `command=...`,
  `no-port-forwarding`, `no-agent-forwarding`, `no-pty` для сервисных ключей.
- **Сертификаты SSH (CA):** подписанные сертификаты с коротким сроком жизни
  вместо раздачи ключей.
- **fail2ban / sshguard / CrowdSec:** бан IP после N неудачных попыток
  (например, 5 за 10 минут).
- **MFA** (TOTP/PAM) для критичных серверов и административного доступа.
- **Bastion-хост / jump host** и сегментация сети.
- **Смена порта** — слабая защита (снижает шум сканеров, не заменяет ключи).
- **Обновления OpenSSH**, аудит (`auditd`), централизованный сбор логов
  (чтобы атакующий не мог удалить локальные следы).
- **Минимальные привилегии:** отдельные учётки, `sudo` с паролем и
  ограниченным списком команд, `MaxAuthTries`, `LoginGraceTime`.

Пример настроек `sshd_config`:

```text
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
AllowUsers alex deploy
MaxAuthTries 3
LoginGraceTime 20
ClientAliveInterval 300
ClientAliveCountMax 2
```

## Что делать при успешном входе с незнакомого IP

1. **Зафиксировать факт:** время, IP, логин, метод (`password`/`publickey`),
   какие команды выполнялись.
2. **Проверить активность:** `last`, `who`, `ps aux`, `ss -tupn`, новые файлы,
   `authorized_keys`, `crontab -l`, `systemctl list-timers`.
3. **Изолировать:** заблокировать IP на firewall, при необходимости отключить
   сеть хосту (не выключая его — сохраните память и логи).
4. **Закрыть доступ:** сменить пароль, удалить чужие ключи, перевыпустить
   ключи и сертификаты, отозвать сессии (`pkill -u user`).
5. **Эскалировать** инцидент (L2/владельцу системы), сохранить логи и дампы
   до очистки.
6. **Проверить другие хосты** на те же IP/ключи/учётки.
7. **Восстановление и уроки:** обновления, запрет паролей, fail2ban, MFA,
   мониторинг алертов.

## Как Infra-Sentinel помогает

- Collector пишет события SSH и `sudo` в `security_events` (WARNING для
  `ssh_failed_login` и `ssh_invalid_user`, INFO для остальных).
- Analyzer агрегирует серии WARNING-событий в один инцидент (адаптивное окно
  5–60 минут) и применяет правила `KNOWN_PATTERNS`:
  `ssh_failed_login` → T1110 (LOW), `ssh_invalid_user` → T1110.001 (MEDIUM),
  `ssh_accepted_login` → T1078 (LOW), `sudo_command` → T1548.003 (LOW),
  `session_opened` → T1021.004 (LOW).
- Инциденты видны в SPA (`/incidents`), приходят в Telegram (HIGH/CRITICAL)
  и в SSE-ленту; на странице `/about` можно спросить RAG-чат о рекомендациях,
  а в строке инцидента — нажать «Спросить AI» для детального разбора.
- Симуляция: `POST /api/v1/incidents/simulate` создаёт `ssh_failed_login`,
  чтобы проверить пайплайн.

## Ограничения текущего парсера

- Один хост и один файл `auth.log`; нет journald/auditd/Windows.
- Timestamp события — время обработки, а не из строки лога.
- Позиция чтения файла хранится в памяти: при рестарте Collector начинает с
  конца файла, события во время простоя могут быть пропущены.
- Нет stateful-корреляции «успешный вход после серии неудач» как отдельного
  правила (есть только агрегация по типу события).
- Нет обогащения IP (GeoIP, ASN, репутация).

См. также: [incident-response.md](incident-response.md),
[mitre-techniques.md](mitre-techniques.md), [linux-logging.md](linux-logging.md),
[detection-engineering.md](detection-engineering.md).

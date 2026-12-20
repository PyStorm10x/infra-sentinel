# SSH-атаки и защита

## Типы SSH-атак

- **Brute-force** — перебор паролей к одному логину (часто `root` или
  словарные имена). В логе — множество `Failed password` / `Invalid user`.
- **Credential stuffing** — подстановка украденных пар логин/пароль с
  ботнетов; отличается разнообразием логинов и IP.
- **Password spraying** — один популярный пароль по многим логинам, чтобы не
  блокировать учётку.
- **Key scanning / перебор ключей** — попытки с разными ключами или
  сканирование доступных методов аутентификации.
- **Эксплуатация уязвимостей sshd** — реже; следите за обновлениями.

## Чтение `/var/log/auth.log`

Типичные строки:

```text
Mar  8 09:15:00 web-01 sshd[1234]: Failed password for root from 203.0.113.42 port 5022 ssh2
Mar  8 09:15:01 web-01 sshd[1235]: Invalid user admin from 203.0.113.42 port 5023
Mar  8 09:15:10 web-01 sshd[1236]: Accepted publickey for alex from 192.0.2.7 port 5024
Mar  8 09:15:20 web-01 sshd[1237]: Accepted password for root from 203.0.113.42 port 5025
Mar  8 09:16:00 web-01 sudo:    alex : TTY=pts/0 ; PWD=/home/alex ; USER=root ; COMMAND=/bin/bash
```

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
```

В Infra-Sentinel эти строки парсятся Collector'ом в события
`ssh_failed_login`, `ssh_invalid_user`, `ssh_accepted_login`, `sudo_command`,
`session_opened`.

## Признаки успешного взлома vs неудачной попытки

**Неудачная попытка:**
- только `Failed password` / `Invalid user`;
- нет `Accepted` с того же IP;
- нет новых ключей, пользователей, процессов.

**Признаки компрометации:**
- `Accepted password` с незнакомого IP или для `root`;
- `Accepted publickey` с ключом, которого вы не добавляли;
- новые записи в `~/.ssh/authorized_keys`;
- новые пользователи (`/etc/passwd`), изменения в `sudoers`;
- подозрительные cron/systemd-задачи;
- необычные процессы, исходящие соединения, рост трафика;
- очищенная история (`~/.bash_history`), пустой/изменённый `auth.log`.

## Защита

- **Ключи вместо паролей:** `PasswordAuthentication no` в `sshd_config`.
- **Запрет root-логина:** `PermitRootLogin no`.
- **Ограничение доступа:** `AllowUsers`, `ListenAddress`, firewall/VPN,
  security groups — SSH только с доверенных адресов.
- **fail2ban:** бан IP после N неудачных попыток (например, 5 за 10 минут).
- **Смена порта** — слабая защита (снижает шум сканеров, не заменяет ключи).
- **Двухфакторная аутентификация** для критичных серверов.
- **Обновления OpenSSH**, аудит (`auditd`), централизованный сбор логов
  (чтобы атакующий не мог удалить локальные следы).
- **Минимальные привилегии:** отдельные учётки, `sudo` с паролем и
  ограниченным списком команд.

## Что делать при успешном входе с незнакомого IP

1. **Зафиксировать факт:** время, IP, логин, метод (`password`/`publickey`).
2. **Проверить активность:** `last`, `who`, `ps aux`, `ss -tupn`, новые файлы,
   `authorized_keys`, `crontab -l`, `systemctl list-timers`.
3. **Изолировать:** заблокировать IP на firewall, при необходимости отключить
   сеть хосту (не выключая его — сохраните память и логи).
4. **Закрыть доступ:** сменить пароль, удалить чужие ключи, перевыпустить
   ключи и сертификаты, отозвать сессии (`pkill -u user`).
5. **Эскалировать** инцидент (L2/владельцу системы), сохранить логи и дампы
   до очистки.
6. **Проверить другие хосты** на те же IP/ключи/учётки.
7. **Восстановление и уроки:** обновления, запрет паролей, fail2ban,
   мониторинг алертов.

## Как Infra-Sentinel помогает

- Collector пишет события SSH и `sudo` в `security_events`.
- Analyzer агрегирует серии WARNING-событий и применяет правила:
  `ssh_failed_login` → T1110, `ssh_invalid_user` → T1110.001,
  `ssh_accepted_login` → T1078.
- Инциденты видны в SPA (`/incidents`), приходят в Telegram (HIGH/CRITICAL)
  и в SSE-ленту; на странице `/about` можно спросить RAG-чат о рекомендациях.

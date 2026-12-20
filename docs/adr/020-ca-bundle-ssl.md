# ADR 020: Объединённый CA-бандл для GigaChat и HuggingFace

## Статус: Accepted
## Дата: 2026-12-20
## Авторы: Infra-Sentinel Team

### Контекст

Для работы с GigaChat API требуются сертификаты Минцифры
(`russian_trusted_root_ca_pem.crt`, `russian_trusted_sub_ca_pem.crt`).
Они монтируются в контейнеры `api` и `analyzer` в каталог `/certs`.

Если указать `SSL_CERT_FILE` только на один из российских сертификатов,
Python/requests перестаёт доверять системным корневым CA. В результате
ломается загрузка моделей с HuggingFace (`CERTIFICATE_VERIFY_FAILED`) и другие
HTTPS-запросы. Обратная ситуация (только системный бандл) ломает GigaChat.

### Рассмотренные варианты

1. **Отключить проверку SSL (`GIGACHAT_VERIFY_SSL=false`)**
   − Минус: небезопасно, не решает проблему HuggingFace.

2. **Указать `SSL_CERT_FILE` на один сертификат**
   − Минус: теряются системные CA, падает HuggingFace.

3. **Собирать объединённый бандл при старте контейнера (выбрано)**
   − Системный `ca-certificates.crt` + все `*.crt` из `/certs`.

### Принятое решение

- `deploy/entrypoint-ca.sh` — entrypoint для образов `api` и `analyzer`:

  ```sh
  #!/bin/sh
  set -e
  SYSTEM_CA=/etc/ssl/certs/ca-certificates.crt
  BUNDLE=/tmp/ca-bundle.crt
  cp "$SYSTEM_CA" "$BUNDLE"
  if [ -d /certs ]; then
    for cert in /certs/*.crt; do
      [ -f "$cert" ] || continue
      cat "$cert" >> "$BUNDLE"
      printf '\n' >> "$BUNDLE"
    done
  fi
  exec "$@"
  ```

- В `Dockerfile.api` и `Dockerfile.analyzer`:
  - `apt-get install ca-certificates` + `update-ca-certificates`;
  - `COPY deploy/entrypoint-ca.sh /usr/local/bin/entrypoint-ca.sh`;
  - `ENTRYPOINT ["/usr/local/bin/entrypoint-ca.sh"]`.
- В `deploy/docker-compose.yml` для `api` и `analyzer`:
  - `REQUESTS_CA_BUNDLE=/tmp/ca-bundle.crt`
  - `SSL_CERT_FILE=/tmp/ca-bundle.crt`
  - `SSL_CERT_DIR=/certs`
  - `ANONYMIZED_TELEMETRY=False` (отключает телеметрию ChromaDB и шумный
    ERROR про posthog)
- Сертификаты монтируются read-only:
  `./certs/russian_trusted_root_ca_pem.crt:/certs/...:ro` и
  `./certs/russian_trusted_sub_ca_pem.crt:/certs/...:ro`.

### Последствия

**Плюсы:**
- GigaChat и HuggingFace работают одновременно с проверкой SSL.
- Сертификаты не запекаются в образ — обновляются монтированием.
- Один и тот же механизм для `api` и `analyzer`.

**Минусы:**
- При добавлении новых сертификатов нужно перезапустить контейнер (бандл
  собирается при старте).
- Каталог `deploy/certs/` должен присутствовать на сервере (файлы
  сертификатов лежат в репозитории/монтируются).

### Связанные файлы

- `deploy/entrypoint-ca.sh`
- `deploy/Dockerfile.api`, `deploy/Dockerfile.analyzer`
- `deploy/docker-compose.yml` — переменные окружения и volumes
- `.env.example`, `deploy/.env.example` — комментарий про `GIGACHAT_VERIFY_SSL`

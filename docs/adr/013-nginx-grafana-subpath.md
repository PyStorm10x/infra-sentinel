# ADR 013: Единая точка входа nginx и Grafana за под-путем /grafana/

## Статус: Accepted
## Дата: 2026-12-14
## Авторы: Infra-Sentinel Team

### Контекст

Необходимо было определить, как обеспечить доступ к Grafana (дашборды, логи, метрики)
через reverse-proxy nginx, не открывая порт 3000 наружу и сохранив корректные
редиректы и ссылки внутри Grafana.

Были deux contraintes:
1. Порт 3000 не должен быть экспортирован наружу (outside the network)
2. Grafana должна работать за под-путьом (/grafana), чтобы не конфликтовать с
   другим маршрутированием nginx (API, статика, Swagger)

### Рассмотренные варианты

1. **Прямой доступ к порту 3000**
   − Открыть порт 3000 в docker-compose (hostPort или published port)
   − Минусы: Порт 3000 доступен напрямую из интернета/сети, создает безопасность
     риск, конфликтует с целью "единой точки входа" через nginx. Отменено.

2. **Nginx proxy_pass с /grafana prefix и без trailing slash**
   − location /grafana { proxy_pass http://grafana:3000; }
   − Проблема: Grafana получает запросы с префиксом /grafana, но без настройки
     GF_SERVER_ROOT_URL и GF_SERVER_SERVE_FROM_SUB_PATH, внутренние ссылки
     (редиректы, WebSocket endpoints) ошибочно формируют полные URL без префикса.
   − Частичное решение: нужно настраивать переменные окружения Grafana.

3. **Nginx proxy_pass + GF_SERVER_SERVE_FROM_SUB_PATH + GF_SERVER_ROOT_URL**
   − Настройка переменных в docker-compose:
     GF_SERVER_ROOT_URL=%(protocol)s://%(domain)s/grafana/
     GF_SERVER_SERVE_FROM_SUB_PATH=true
   − Nginx location: location /grafana { proxy_pass http://grafana:3000; }
   − Grafana internally knows it's behind /grafana prefix и генерирует корректные
     ссылки на дашборды, API endpoints, WebSocket соединения.
   − Принимаемое решение.

### Принятое решение

Использовать комбинацию настройки nginx и Grafana:

**Nginx configuration (deploy/nginx.conf):**
```nginx
location /grafana {
    proxy_pass http://grafana:3000;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```
*Обратите внимание: proxy_pass без слэша в конце означает, что путь /grafana
передается как есть (папка заменяется полностью, остаточный путь дописывается).
В данном случае nginx передаст запрос /grafana/dashboards → Grafana на /dashboards,
но благодаря настройкам Grafana она правильно интерпретирует префикс.*

**Docker-compose (deploy/docker-compose.yml):**
```yaml
environment:
  - GF_SERVER_ROOT_URL=%(protocol)s://%(domain)s/grafana/
  - GF_SERVER_SERVE_FROM_SUB_PATH=true
```
Grafana получает корневой URL и知道, что все внутренние ссылки должны начинаться
с /grafana. Это обеспечивает:
- Корректные ссылки на дашборды (содержат /grafana в href)
- Работающие WebSocket соединения для живых дашбордов
- Правильные редиректы при авторизации

### Почему убраны пробросы внутренних портов

- Порт 3000 (Grafana) не экспортируется наружу в docker-compose (порт absent)
  — доступен только через nginx внутри сети sentinel-net
- Порт 80 — единственный публичный порт, через него всё проходит
- Это упрощает сетевую безопасность: нет "дыр" в конфигурации,
  все запросы проходят через единый точку входа
- Упрощает TLS/HTTPS в будущем: нужно получить сертификат только для порта 80

### Последствия

**Плюсы:**
- Единая точка входа: все запросы (статика, API, Grafana, docs) через nginx на порт 80
- Grafana недоступна напрямую по порту 3000 — улучшенная безопасность
- Корректная работа Grafana за под-путем благодаря GF_SERVER_SERVE_FROM_SUB_PATH
- Нет конфликта маршрутов между API (/api/v1), Grafana (/grafana) и фронтендом (/)

**Минусы:**
- Требует настройки GF_SERVER_ROOT_URL и GF_SERVER_SERVE_FROM_SUB_PATH в docker-compose
- При смене домена нужно обновить переменную GF_SERVER_ROOT_URL
- При отключении serve_from_sub_path ссылки внутри Grafana ломаются

### Связанные файлы

- `deploy/nginx.conf` — location /grafana с proxy_pass на grafana:3000
- `deploy/docker-compose.yml` — GF_SERVER_ROOT_URL и GF_SERVER_SERVE_FROM_SUB_PATH
- `deploy/grafana/provisioning/` — конфигурация Grafana, зависящая от sub-path
- `infra_sentinel/api/routers/incidents.py` — эндпоинты, доступные через API
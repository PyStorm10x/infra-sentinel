FROM node:20-alpine AS builder

WORKDIR /app

# Сначала только манифест зависимостей: слой с npm ci кэшируется и не
# перезапускается, пока не изменились package.json или package-lock.json.
# Копировать исходники до этого шага нельзя — иначе любая правка кода
# сбрасывала бы кэш установки зависимостей.
COPY package.json package-lock.json* ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine

COPY --from=builder /app/dist /usr/share/nginx/html

# Файл кладётся в templates/, а не в conf.d/: штатный скрипт образа
# (20-envsubst-on-templates.sh) подставляет переменные окружения только
# в шаблонах из templates/ и складывает результат в conf.d/.
#
# Подставляются лишь имена, которые действительно есть в окружении, поэтому
# $uri, $host и остальные переменные nginx остаются нетронутыми.
COPY nginx.conf /etc/nginx/templates/default.conf.template

EXPOSE 80

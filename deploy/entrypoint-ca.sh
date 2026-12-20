#!/bin/sh
# Объединяет системные корневые CA с сертификатами Минцифры (/certs/*.crt).
#
# GigaChat требует российские CA (Root CA + Sub CA), а HuggingFace и прочие
# внешние сервисы — стандартный системный бандл. Если указать в SSL_CERT_FILE
# только российский сертификат, TLS-проверка для HuggingFace падает с
# CERTIFICATE_VERIFY_FAILED. Поэтому при старте контейнера собираем один
# бандл: системные CA + все смонтированные /certs/*.crt.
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

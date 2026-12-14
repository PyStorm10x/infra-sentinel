"""Общие зависимости FastAPI для роутеров.

Зависимость (dependency) — это функция, которую FastAPI вызывает сам перед
обработкой запроса. Вы просто добавляете её в аргументы своего эндпоинта:

    async def handler(_: None = Depends(verify_admin_key)):
        ...

Если зависимость выбросила HTTPException, эндпоинт не вызывается вообще —
клиент сразу получает ответ с ошибкой. Так из эндпоинтов не дублируется
проверка ключа.
"""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, Request

from infra_sentinel.core.config import Settings


async def verify_admin_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Требовать корректный административный ключ в заголовке ``X-API-Key``.

    Сравнение выполняется через secrets.compare_digest, а не через ``==``.
    Обычное сравнение строки завершается на первом несовпавшем символе, поэтому
    по времени ответа можно определить, сколько первых символов угадано верно,
    и подобрать ключ посимвольно. compare_digest всегда работает одно и то же
    время и такой возможности не даёт.

    Заголовок объявлен через ``Header(alias=...)``, а не через ``APIKeyHeader``:
    второй вариант — это схема безопасности для документации, он не подходит
    как обычное значение параметра по умолчанию.
    """
    settings: Settings = request.app.state.settings
    expected = settings.admin_api_key

    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=401,
            detail="Недействительный или отсутствующий административный API-ключ",
        )

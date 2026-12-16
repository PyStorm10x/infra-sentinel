r"""Сборщик событий из системного лога безопасности.

Что делает этот модуль: периодически читает файл ``/var/log/auth.log`` (в нём
Linux записывает все попытки входа и вызовы sudo), разбирает каждую строку
регулярным выражением и сохраняет распознанные события в базу.

Что такое регулярное выражение (если вы не работали с ними): это шаблон для
поиска текста. Конструкция вида ``(?P<user>\S+)`` означает «найти непустую
последовательность символов и запомнить её под именем user». Именованные группы
``(?P<имя>...)`` нужны затем, чтобы потом достать найденное значение по имени,
а не по номеру.

Важное ограничение: файл ``/var/log/auth.log`` существует только в хостовой
Linux-системе. Внутри контейнера его нет, поэтому в Docker-развёртывании этот
сборщик работает, но находок не делает.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from infra_sentinel.collector import metrics_export as exp
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import SecurityEvent

logger = logging.getLogger("infra-sentinel.collector.security")

# ─── Регулярные выражения для разбора auth.log ───
#
# Ключ словаря — это одновременно и тип события, который попадёт в базу, и
# имя шаблона. Порядок перебора не важен: шаблоны не пересекаются.
#
# Формат времени: на Ubuntu с rsyslog 8 (journald) timestamp приходит в
# ISO-8601 («2026-12-15T23:41:26.134870+00:00»), поэтому шаблон — «всё до
# первого пробела» (\S+). Само значение пока не используется: событие
# сохраняется с текущим временем обработки.

PATTERNS = {
    # Неудачная попытка входа: неверный пароль или ключ.
    # Самая частая запись при подборе пароля перебором.
    "ssh_failed_login": re.compile(
        r"(?P<timestamp>\S+)\s+"
        r"(?P<host>\S+)\s+sshd\[(?P<pid>\d+)\]:\s+"
        r"Failed\s+(password|publickey)\s+for\s+"
        r"(?:(invalid\s+user\s+)?(?P<invalid_user>\S+)\s+)?"
        r"from\s+(?P<source_ip>\S+)\s+"
        r"port\s+(?P<port>\d+)",
    ),
    # Успешный вход. Сам по себе не подозрителен, но нужен для сопоставления:
    # успешный вход после серии неудачных — типичная картина взлома.
    "ssh_accepted_login": re.compile(
        r"(?P<timestamp>\S+)\s+"
        r"(?P<host>\S+)\s+sshd\[(?P<pid>\d+)\]:\s+"
        r"Accepted\s+(?P<method>\S+)\s+for\s+"
        r"(?P<user>\S+)\s+from\s+"
        r"(?P<source_ip>\S+)\s+"
        r"port\s+(?P<port>\d+)",
    ),
    # Вызов sudo. Группа detail захватывает всю остальную строку:
    # там указаны рабочий каталог, целевой пользователь и сама команда.
    "sudo_command": re.compile(
        r"(?P<timestamp>\S+)\s+"
        r"(?P<host>\S+)\s+sudo:\s+"
        r"(?P<user>\S+)\s+:\s+"
        r"(?P<detail>.*)",
    ),
    # Попытка входа под несуществующим пользователем. Признак разведки
    # или перебора распространённых имён (root, admin, test).
    "ssh_invalid_user": re.compile(
        r"(?P<timestamp>\S+)\s+"
        r"(?P<host>\S+)\s+sshd\[(?P<pid>\d+)\]:\s+"
        r"Invalid\s+user\s+(?P<user>\S+)\s+from\s+"
        r"(?P<source_ip>\S+)",
    ),
    # Открытие или закрытие сессии через PAM.
    "session_opened": re.compile(
        r"(?P<timestamp>\S+)\s+"
        r"(?P<host>\S+)\s+sshd\[(?P<pid>\d+)\]:\s+"
        r"pam_unix\(sshd:\S+\):\s+"
        r"session\s+(?P<action>opened|closed)\s+for\s+user\s+(?P<user>\S+)",
    ),
}


class SecurityLogCollector:
    """Разбирает системный лог безопасности и сохраняет события в PostgreSQL."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._running = False
        self._session_factory = get_session_factory()
        self._hostname = "localhost"
        # Позиция чтения в каждом файле: сколько байт уже обработано.
        # Хранится в памяти, а не в базе — при перезапуске коллектор начнёт
        # с текущего конца файла и не перечитает историю.
        self._last_position: dict[str, int] = {}  # файл -> смещение в байтах

    def _parse_line(self, line: str) -> list[dict]:
        """Разобрать одну строку лога и вернуть распознанные события.

        Возвращает список, а не одно значение: формально строка может подойти
        под несколько шаблонов. Сейчас сработает только первый подходящий
        (см. break в цикле), но список оставляет место для расширения.
        """
        events = []

        for event_type, pattern in PATTERNS.items():
            match = pattern.search(line)
            if match:
                groups = match.groupdict()
                events.append(
                    {
                        "event_type": event_type,
                        "timestamp_str": groups.get("timestamp", ""),
                        "source_ip": groups.get("source_ip"),
                        # user или invalid_user: в шаблоне неудачного входа
                        # имя может попасть в одну из двух групп.
                        "user": groups.get("user") or groups.get("invalid_user"),
                        "raw_log": line.strip(),
                        "host": groups.get("host", self._hostname),
                    }
                )
                break  # Одно событие на строку

        return events

    def _map_severity(self, event_type: str) -> str:
        """Определить уровень критичности по типу события.

        Неудачные попытки входа и обращения к несуществующим пользователям
        получают WARNING, остальное — INFO. Значение по умолчанию INFO
        применяется к неизвестному типу: лучше недооценить, чем поднять ложную
        тревогу.
        """
        severity_map = {
            "ssh_failed_login": "WARNING",
            "ssh_accepted_login": "INFO",
            "sudo_command": "INFO",
            "ssh_invalid_user": "WARNING",
            "session_opened": "INFO",
        }
        return severity_map.get(event_type, "INFO")

    async def _save_event(self, event_data: dict):
        """Сохранить распознанное событие безопасности в базу данных."""
        async with self._session_factory() as session:
            # Защита от дубликатов: такая же строка лога за последние 60 секунд
            # считается уже обработанной. Это нужно, потому что при перезапуске
            # коллектора или гонке при ротации логов одна и та же запись может
            # быть прочитана дважды.
            cutoff = datetime.now(UTC) - timedelta(seconds=60)
            existing = await session.execute(
                select(SecurityEvent).where(
                    SecurityEvent.raw_log == event_data["raw_log"],
                    SecurityEvent.timestamp > cutoff,
                )
            )
            if existing.scalar_one_or_none():
                return

            event = SecurityEvent(
                event_type=event_data["event_type"],
                source_ip=event_data["source_ip"],
                user=event_data["user"],
                raw_log=event_data["raw_log"],
                severity=self._map_severity(event_data["event_type"]),
                host=event_data["host"],
            )
            session.add(event)
            await session.commit()
            # Счётчик инкрементируется только после успешной записи: иначе
            # метрика показывала бы события, которых нет в базе.
            exp.SECURITY_EVENTS_TOTAL.labels(
                event_type=event_data["event_type"],
                severity=event.severity,
                host=self._hostname,
            ).inc()
            logger.info(
                "Security event: %s | user=%s | ip=%s | severity=%s",
                event_data["event_type"],
                event_data["user"],
                event_data["source_ip"],
                event.severity,
            )

    async def _process_log_file(self, filepath: Path):
        """Прочитать и обработать новые строки из файла лога.

        При первом запуске позиция ставится в конец файла: история не
        перечитывается, обрабатывается только то, что придёт после старта.
        Дальше читается всё с последней сохранённой позиции. Если файл стал
        меньше (ротация логов), читаем с начала.
        """
        if not filepath.exists():
            # Ожидаемая ситуация внутри контейнера: там нет /var/log/auth.log.
            logger.warning("Log file not found: %s", filepath)
            return

        try:
            key = str(filepath)
            current_size = filepath.stat().st_size

            last = self._last_position.get(key)
            if last is None:
                # Первый запуск: начинаем с конца файла.
                last = current_size
            elif current_size < last:
                # Файл уменьшился — это ротация, старая позиция теперь за
                # концом файла. Начинаем с нуля.
                last = 0

            # errors="replace" вместо исключения: в логе может встретиться байт
            # в не-UTF-8 кодировке, и терять из-за него весь разбор неправильно
            # — такая строка прочитается с заменой спорного символа.
            with open(filepath, encoding="utf-8", errors="replace") as f:
                f.seek(last)
                new_lines = f.readlines()
                new_position = f.tell()

            self._last_position[key] = new_position

            for line in new_lines:
                if not line.strip():
                    continue
                events = self._parse_line(line.rstrip("\n"))
                for event_data in events:
                    await self._save_event(event_data)

        except PermissionError:
            # Без прав на файл коллектор продолжит попытки на следующем круге.
            logger.warning("Permission denied reading: %s", filepath)
        except Exception:
            logger.exception("Error processing log file: %s", filepath)

    async def run(self):
        """Основной цикл: опрашивать файл лога по расписанию."""
        self._running = True
        log_path = Path(self.settings.collector.security_log_path)

        logger.info(
            "SecurityLogCollector started (log_path=%s, interval=%ds)",
            log_path,
            self.settings.collector.security_log_poll_interval,
        )

        while self._running:
            await self._process_log_file(log_path)
            await asyncio.sleep(self.settings.collector.security_log_poll_interval)

    def stop(self):
        """Остановить сборщик. Цикл завершится на следующей итерации."""
        self._running = False
        logger.info("SecurityLogCollector stopping...")

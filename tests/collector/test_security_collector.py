"""Unit-тесты для сборщика логов безопасности (Этап 2)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from infra_sentinel.collector.security_log import SecurityLogCollector
from infra_sentinel.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="development")


@pytest.fixture
def collector(settings: Settings) -> SecurityLogCollector:
    return SecurityLogCollector(settings)


# ─── Sample auth.log lines ───

SAMPLE_LINES = [
    # Failed SSH login (password)
    "Jan 10 08:12:34 myserver sshd[1234]: Failed password for root from 192.168.1.100 port 22 ssh2",
    # Failed SSH login (publickey)
    "Jan 10 08:13:01 myserver sshd[1235]: Failed publickey for admin from 10.0.0.50 port 55432 ssh2",
    # Accepted SSH login
    "Jan 10 08:15:22 myserver sshd[1236]: Accepted password for ubuntu from 172.16.0.1 port 44122 ssh2",
    # Invalid user
    "Jan 10 08:16:45 myserver sshd[1237]: Invalid user testuser from 192.168.1.200 port 12345",
    # Sudo command
    "Jan 10 08:20:00 myserver sudo: ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/bin/ls",
    # Session opened
    "Jan 10 08:25:10 myserver sshd[1238]: pam_unix(sshd:session): session opened for user ubuntu by (uid=0)",
    # Non-matching line (should be ignored)
    "Jan 10 08:30:00 myserver CRON[1239]: (root) CMD (cd / && run-parts --etc/cron.hourly)",
]


def test_collector_initialization(collector: SecurityLogCollector) -> None:
    """Коллектор инициализируется с правильными настройками."""
    assert collector.settings is not None
    assert collector._running is False
    assert collector._hostname == "localhost"


def test_parse_ssh_failed_login(collector: SecurityLogCollector) -> None:
    """Парсинг неудачного SSH-логина (password)."""
    line = SAMPLE_LINES[0]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "ssh_failed_login"
    assert event["source_ip"] == "192.168.1.100"
    assert event["user"] == "root"
    assert "Failed password" in event["raw_log"]


def test_parse_ssh_failed_publickey(collector: SecurityLogCollector) -> None:
    """Парсинг неудачного SSH-логина (publickey)."""
    line = SAMPLE_LINES[1]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "ssh_failed_login"
    assert event["source_ip"] == "10.0.0.50"
    assert event["user"] == "admin"


def test_parse_ssh_accepted_login(collector: SecurityLogCollector) -> None:
    """Парсинг успешного SSH-логина."""
    line = SAMPLE_LINES[2]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "ssh_accepted_login"
    assert event["source_ip"] == "172.16.0.1"
    assert event["user"] == "ubuntu"


def test_parse_ssh_invalid_user(collector: SecurityLogCollector) -> None:
    """Парсинг попытки входа под несуществующим пользователем."""
    line = SAMPLE_LINES[3]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "ssh_invalid_user"
    assert event["source_ip"] == "192.168.1.200"
    assert event["user"] == "testuser"


def test_parse_sudo_command(collector: SecurityLogCollector) -> None:
    """Парсинг команды sudo."""
    line = SAMPLE_LINES[4]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "sudo_command"
    assert event["user"] == "ubuntu"
    assert "/bin/ls" in event["raw_log"]


def test_parse_session_opened(collector: SecurityLogCollector) -> None:
    """Парсинг открытия сессии."""
    line = SAMPLE_LINES[5]
    events = collector._parse_line(line)

    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "session_opened"
    assert event["user"] == "ubuntu"


def test_parse_non_matching_line(collector: SecurityLogCollector) -> None:
    """Неподходящая строка не даёт событий."""
    line = SAMPLE_LINES[6]
    events = collector._parse_line(line)
    assert events == []


def test_map_severity(collector: SecurityLogCollector) -> None:
    """Маппинг типов событий на уровни 심각ности."""
    assert collector._map_severity("ssh_failed_login") == "WARNING"
    assert collector._map_severity("ssh_accepted_login") == "INFO"
    assert collector._map_severity("sudo_command") == "INFO"
    assert collector._map_severity("ssh_invalid_user") == "WARNING"
    assert collector._map_severity("session_opened") == "INFO"
    assert collector._map_severity("unknown_type") == "INFO"


def test_save_event_persists_to_database(collector: SecurityLogCollector) -> None:
    """Проверка, что событие сохраняется в БД (через мок сессии)."""
    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.refresh = AsyncMock()

    # execute returns a result where scalar_one_or_none() returns None (no duplicate)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=mock_result)

    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    collector._session_factory = factory

    event_data = {
        "event_type": "ssh_failed_login",
        "source_ip": "192.168.1.100",
        "user": "root",
        "raw_log": "Jan 10 08:12:34 myserver sshd[1234]: Failed password for root from 192.168.1.100 port 22 ssh2",
        "host": "myserver",
    }

    import asyncio

    asyncio.run(collector._save_event(event_data))

    mock_session.add.assert_called_once()
    added_obj = mock_session.add.call_args[0][0]
    assert added_obj.event_type == "ssh_failed_login"
    assert added_obj.source_ip == "192.168.1.100"
    assert added_obj.user == "root"
    assert added_obj.severity == "WARNING"
    mock_session.commit.assert_awaited_once()


def test_save_event_skips_duplicate(collector: SecurityLogCollector) -> None:
    """Дубликаты не сохраняются повторно."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = MagicMock()  # duplicate exists
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()

    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    collector._session_factory = factory

    event_data = {
        "event_type": "ssh_failed_login",
        "source_ip": "192.168.1.100",
        "user": "root",
        "raw_log": "duplicate log line",
        "host": "myserver",
    }

    import asyncio

    asyncio.run(collector._save_event(event_data))

    mock_session.add.assert_not_called()
    mock_session.commit.assert_not_called()


def test_security_log_poll_interval_is_10_seconds(settings: Settings) -> None:
    """Интервал опроса лога безопасности должен быть 10 секунд по умолчанию."""
    assert settings.collector.security_log_poll_interval == 10


def test_security_log_path_default(settings: Settings) -> None:
    """Путь к логу по умолчанию — /var/log/auth.log."""
    assert settings.collector.security_log_path == "/var/log/auth.log"

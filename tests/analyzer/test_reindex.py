"""Тесты для скрипта переиндексации ChromaDB."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts.reindex_chroma import main


def _fake_settings() -> MagicMock:
    settings = MagicMock()
    settings.chroma.host = "localhost"
    settings.chroma.port = 8001
    settings.local_embedding_model = "intfloat/multilingual-e5-large"
    settings.embedding_provider = "local"
    return settings


@pytest.mark.asyncio
async def test_dim_mismatch_without_recreate_exits_1() -> None:
    """Несовпадение размерности без --recreate завершает скрипт с кодом 1."""
    client = MagicMock()
    collection = MagicMock()
    collection.peek.return_value = {"embeddings": [[0.0] * 512]}
    collection.count.return_value = 1
    client.get_collection.return_value = collection

    with (
        patch("chromadb.HttpClient", return_value=client),
        patch("scripts.reindex_chroma._expected_dimension", return_value=1024),
        patch("infra_sentinel.core.config.Settings", return_value=_fake_settings()),
        patch(
            "infra_sentinel.analyzer.embedder.create_embedder",
            return_value=MagicMock(dimension=1024),
        ),
        pytest.raises(SystemExit) as exc,
    ):
        await main([])

    assert exc.value.code == 1
    client.delete_collection.assert_not_called()


@pytest.mark.asyncio
async def test_dim_mismatch_with_recreate_deletes_and_reindexes() -> None:
    """С --recreate коллекции удаляются, переиндексация проходит без ошибки."""
    client = MagicMock()
    collection = MagicMock()
    collection.peek.return_value = {"embeddings": [[0.0] * 512]}
    collection.count.return_value = 2
    client.get_collection.return_value = collection

    with (
        patch("chromadb.HttpClient", return_value=client),
        patch("scripts.reindex_chroma._expected_dimension", return_value=1024),
        patch(
            "scripts.reindex_chroma.reindex_mitre_techniques",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "scripts.reindex_chroma.reindex_incidents",
            new=AsyncMock(return_value=True),
        ),
        patch("infra_sentinel.core.database.get_session_factory", return_value=MagicMock()),
        patch("infra_sentinel.core.config.Settings", return_value=_fake_settings()),
        patch(
            "infra_sentinel.analyzer.embedder.create_embedder",
            return_value=MagicMock(dimension=1024),
        ),
    ):
        await main(["--recreate"])

    assert client.delete_collection.call_count == 2


@pytest.mark.asyncio
async def test_reindex_mitre_skips_when_embedder_matches() -> None:
    """Счётчик и идентификатор эмбеддера совпали — переиндексация не нужна."""
    from infra_sentinel.analyzer.llm_agent import MITRE_TECHNIQUES
    from scripts.reindex_chroma import reindex_mitre_techniques

    collection = MagicMock()
    collection.count.return_value = len(MITRE_TECHNIQUES)
    collection.metadata = {"embedder": "local:model-a"}
    client = MagicMock()
    client.get_collection.return_value = collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    changed = await reindex_mitre_techniques(client, embedder)

    assert changed is False
    client.delete_collection.assert_not_called()
    embedder.embed.assert_not_called()


@pytest.mark.asyncio
async def test_reindex_mitre_reindexes_when_embedder_changes() -> None:
    """Смена эмбеддера пересоздаёт коллекцию с новыми метаданными."""
    from infra_sentinel.analyzer.llm_agent import MITRE_TECHNIQUES
    from scripts.reindex_chroma import reindex_mitre_techniques

    old_collection = MagicMock()
    old_collection.count.return_value = len(MITRE_TECHNIQUES)
    old_collection.metadata = {"embedder": "local:model-a"}
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = old_collection
    client.get_or_create_collection.return_value = new_collection

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder = MagicMock()
    embedder.identity = "local:model-b"
    embedder.possible_identities.return_value = {"local:model-b"}
    embedder.embed = AsyncMock(side_effect=fake_embed)

    changed = await reindex_mitre_techniques(client, embedder)

    assert changed is True
    client.delete_collection.assert_called_once_with("mitre_techniques")
    client.get_or_create_collection.assert_called_once_with(
        "mitre_techniques",
        metadata={"embedder": "local:model-b"},
    )
    new_collection.add.assert_called_once()


@pytest.mark.asyncio
async def test_reindex_incidents_skips_when_embedder_matches() -> None:
    """Инциденты: совпали счётчик и идентификатор эмбеддера — пропуск."""
    from scripts.reindex_chroma import reindex_incidents

    class _Rows:
        def __iter__(self):
            return iter([(1,), (2,)])

    class _Result:
        def __init__(self, rows):
            self._rows = rows

        def __iter__(self):
            return iter(self._rows)

        def scalars(self):
            return self

        def all(self):
            return self._rows

    class _Session:
        async def execute(self, _stmt):
            return _Result([(1,), (2,)])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    collection = MagicMock()
    collection.count.return_value = 2
    collection.metadata = {"embedder": "local:model-a"}
    # get() не реализован — код откатывается на проверку по счётчику
    collection.get.side_effect = Exception("no ids")
    client = MagicMock()
    client.get_collection.return_value = collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    changed = await reindex_incidents(client, embedder, lambda: _Session())

    assert changed is False
    client.delete_collection.assert_not_called()
    embedder.embed.assert_not_called()


def _incident(inc_id: int):
    from types import SimpleNamespace

    return SimpleNamespace(
        id=inc_id,
        title=f"Incident {inc_id}",
        description="desc",
        explanation="expl",
        severity="HIGH",
        status="OPEN",
        incident_type="brute-force",
    )


def _session_factory_for(ids: list[int], rows_by_id: dict):
    """Фабрика сессий: выборка id и выборка инцидентов по id."""

    class _Result:
        def __init__(self, rows):
            self._rows = rows

        def __iter__(self):
            return iter(self._rows)

        def scalars(self):
            return self

        def all(self):
            return self._rows

    class _Session:
        async def execute(self, stmt):
            sql = str(stmt)
            if "IN (" in sql:
                # выборка инцидентов по списку id: параметр IN — список
                params = stmt.compile().params
                wanted = next(iter(params.values()))
                if not isinstance(wanted, list):
                    wanted = [wanted]
                rows = [rows_by_id[i] for i in wanted if i in rows_by_id]
            else:
                rows = [(i,) for i in ids]
            return _Result(rows)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    def factory():
        return _Session()

    return factory


@pytest.mark.asyncio
async def test_reindex_incidents_incremental_adds_new_and_removes_stale() -> None:
    """Инкрементально: добавляются только новые инциденты, удаляются удалённые."""
    from scripts.reindex_chroma import reindex_incidents

    rows = {1: _incident(1), 2: _incident(2), 3: _incident(3)}
    collection = MagicMock()
    collection.count.return_value = 3
    collection.metadata = {"embedder": "local:model-a"}
    collection.get.return_value = {"ids": ["1", "2", "99"]}
    client = MagicMock()
    client.get_collection.return_value = collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder.embed = AsyncMock(side_effect=fake_embed)

    changed = await reindex_incidents(client, embedder, _session_factory_for([1, 2, 3], rows))

    assert changed is True
    collection.delete.assert_called_once_with(ids=["99"])
    collection.add.assert_called_once()
    added_ids = collection.add.call_args.kwargs["ids"]
    assert added_ids == ["3"]
    client.delete_collection.assert_not_called()
    embedder.embed.assert_awaited_once()


@pytest.mark.asyncio
async def test_reindex_incidents_empty_db_removes_stale_collection() -> None:
    """Если в БД нет инцидентов, устаревшая коллекция удаляется."""
    from scripts.reindex_chroma import reindex_incidents

    class _Result:
        def __iter__(self):
            return iter([])

    class _Session:
        async def execute(self, _stmt):
            return _Result()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    collection = MagicMock()
    collection.count.return_value = 2500
    collection.metadata = {"embedder": "local:model-a"}
    client = MagicMock()
    client.get_collection.return_value = collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    changed = await reindex_incidents(client, embedder, lambda: _Session())

    assert changed is False
    client.delete_collection.assert_called_once_with("incidents")
    embedder.embed.assert_not_called()


@pytest.mark.asyncio
async def test_reindex_incidents_embedder_changed_during_sync_rebuilds_all() -> None:
    """Смена фактического провайдера в инкрементальной ветке пересоздаёт всё."""
    from scripts.reindex_chroma import reindex_incidents

    rows = {i: _incident(i) for i in range(1, 6)}
    old_collection = MagicMock()
    old_collection.count.return_value = 2
    old_collection.metadata = {"embedder": "local:model-a"}
    old_collection.get.return_value = {"ids": ["1", "2"]}
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = old_collection
    client.get_or_create_collection.return_value = new_collection
    embedder = MagicMock()
    embedder.identity = "local:model-b"
    embedder.possible_identities.return_value = {"local:model-a", "local:model-b"}

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder.embed = AsyncMock(side_effect=fake_embed)

    changed = await reindex_incidents(client, embedder, _session_factory_for([1, 2, 3, 4, 5], rows))

    assert changed is True
    # Коллекция пересоздана с новым эмбеддером
    client.delete_collection.assert_called_once_with("incidents")
    client.get_or_create_collection.assert_called_once_with(
        "incidents",
        metadata={"embedder": "local:model-b"},
    )
    # Добавлены все 5 инцидентов, включая 1 и 2 из старой коллекции
    added = [i for call in new_collection.add.call_args_list for i in call.kwargs["ids"]]
    assert sorted(added) == ["1", "2", "3", "4", "5"]
    assert len(added) == len(set(added))


@pytest.mark.asyncio
async def test_reindex_incidents_falls_back_to_full_when_ids_unavailable() -> None:
    """Если id коллекции получить не удалось и счётчики не сошлись — полная переиндексация."""
    from scripts.reindex_chroma import reindex_incidents

    rows = {1: _incident(1), 2: _incident(2), 3: _incident(3)}
    old_collection = MagicMock()
    old_collection.count.return_value = 2
    old_collection.metadata = {"embedder": "local:model-a"}
    old_collection.get.side_effect = Exception("no ids")
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = old_collection
    client.get_or_create_collection.return_value = new_collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder.embed = AsyncMock(side_effect=fake_embed)

    changed = await reindex_incidents(client, embedder, _session_factory_for([1, 2, 3], rows))

    assert changed is True
    client.delete_collection.assert_called_once_with("incidents")
    added = [i for call in new_collection.add.call_args_list for i in call.kwargs["ids"]]
    assert sorted(added) == ["1", "2", "3"]


@pytest.mark.asyncio
async def test_reindex_incidents_full_rebuild_batches() -> None:
    """force-переиндексация идёт батчами с метаданными фактического эмбеддера."""
    from scripts.reindex_chroma import INCIDENT_BATCH_SIZE, reindex_incidents

    n = INCIDENT_BATCH_SIZE + 5
    rows = {i: _incident(i) for i in range(1, n + 1)}
    ids = list(range(1, n + 1))

    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = None  # коллекции нет
    client.get_or_create_collection.return_value = new_collection
    embedder = MagicMock()
    embedder.identity = "local:model-a"
    embedder.possible_identities.return_value = {"local:model-a"}

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder.embed = AsyncMock(side_effect=fake_embed)

    changed = await reindex_incidents(client, embedder, _session_factory_for(ids, rows), force=True)

    assert changed is True
    client.get_or_create_collection.assert_called_once_with(
        "incidents",
        metadata={"embedder": "local:model-a"},
    )
    # первый батч добавлен напрямую, остальные — батчами: всего 2 вызова add
    assert new_collection.add.call_count == 2
    total_added = sum(len(call.kwargs["ids"]) for call in new_collection.add.call_args_list)
    assert total_added == n
    # эмбеддинг тоже батчами
    assert embedder.embed.await_count == 2

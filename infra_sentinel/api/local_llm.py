"""Локальная генеративная LLM для чата по документации.

Работает на CPU через transformers/torch (уже установлены как зависимости
sentence-transformers — новых пакетов не требуется). Модель загружается лениво
при первом запросе и кэшируется в памяти процесса; генерация выполняется в
отдельном потоке, чтобы не блокировать event loop.
"""

from __future__ import annotations

import asyncio
import logging
import threading

logger = logging.getLogger("infra-sentinel.local-llm")

# Ограничения генерации: короткий ответ и небольшой контекст — важно для CPU.
LOCAL_LLM_MAX_INPUT_TOKENS = 4096
LOCAL_LLM_MAX_NEW_TOKENS = 220


class LocalLLM:
    """Обёртка над локальной instruct-моделью (transformers, CPU)."""

    def __init__(self, model_name: str):
        self._model_name = model_name
        self._tokenizer = None
        self._model = None
        # Генерация на CPU тяжелая — сериализуем запросы, чтобы не перегружать сервер.
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def _load_sync(self) -> None:
        if self._model is not None:
            return
        from transformers import AutoModelForCausalLM, AutoTokenizer

        logger.info("Loading local LLM: %s", self._model_name)
        tokenizer = AutoTokenizer.from_pretrained(self._model_name)
        model = AutoModelForCausalLM.from_pretrained(self._model_name)
        model.eval()
        self._tokenizer = tokenizer
        self._model = model
        logger.info("Local LLM loaded: %s", self._model_name)

    def _generate_sync(self, messages: list[dict[str, str]]) -> str:
        import torch

        with self._lock:
            self._load_sync()
            tokenizer = self._tokenizer
            model = self._model
            assert tokenizer is not None and model is not None

            if getattr(tokenizer, "chat_template", None):
                text = tokenizer.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
            else:
                text = (
                    "\n\n".join(f"{m['role']}: {m['content']}" for m in messages) + "\nassistant:"
                )

            inputs = tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=LOCAL_LLM_MAX_INPUT_TOKENS,
            )
            with torch.no_grad():
                output = model.generate(
                    **inputs,
                    max_new_tokens=LOCAL_LLM_MAX_NEW_TOKENS,
                    do_sample=False,
                    # Жадный декодинг даёт самый фактичный ответ для маленькой модели;
                    # штраф за повторы и запрет повторов 3-грамм лечат зацикливание 0.5B.
                    repetition_penalty=1.1,
                    no_repeat_ngram_size=3,
                    pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
                )
            new_tokens = output[0][inputs["input_ids"].shape[1] :]
            return tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

    async def generate(self, messages: list[dict[str, str]]) -> str:
        """Сгенерировать ответ по списку сообщений в формате chat."""
        return await asyncio.to_thread(self._generate_sync, messages)

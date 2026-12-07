"""Logs must not carry message text, tool arguments or results, or request content."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator, Iterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tac_microsoft.agent_framework_connector import AgentFrameworkConnector
from tac_microsoft.agent_framework_tools import interstitial_filler
from tac_microsoft.voice_live_connector import VoiceLiveConnector
from tac_microsoft.voice_live_session import VoiceLiveSession
from tac_microsoft.voice_live_types import VoiceLiveConfig

# Not phone- or email-shaped, so the log scrubber can't hide a leak.
SECRET = "end-user-secret-text"
RESPONSE_SECRET = "response-secret-text"


@pytest.fixture
def records() -> Iterator[list[logging.LogRecord]]:
    captured: list[logging.LogRecord] = []

    class ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record)

    logger = logging.getLogger("tac")
    handler = ListHandler()
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield captured
    logger.removeHandler(handler)
    logger.setLevel(previous_level)


def _logged(records: list[logging.LogRecord]) -> str:
    return "\n".join(f"{r.getMessage()} {r.__dict__}" for r in records)


async def test_interstitial_filler_logs_tool_name_not_arguments(
    records: list[logging.LogRecord],
) -> None:
    outputs = [chunk async for chunk in interstitial_filler(SECRET)]

    assert outputs == [{"tool": "interstitial_filler", "output": SECRET, "last": True}]
    logged = _logged(records)
    assert "interstitial_filler" in logged
    assert SECRET not in logged


def _voice_live_config(**kwargs: Any) -> VoiceLiveConfig:
    return VoiceLiveConfig(
        endpoint="test.services.ai.azure.com", model="gpt-4o", api_key="test-key", **kwargs
    )


def _agent_framework_connector(tac: MagicMock, agent: MagicMock) -> AgentFrameworkConnector:
    channel = MagicMock(return_value=MagicMock(send_response=AsyncMock()))
    with patch.multiple(
        "tac_microsoft.agent_framework_connector",
        VoiceChannel=channel,
        SMSChannel=channel,
        ChatChannel=channel,
        RCSChannel=channel,
        WhatsAppChannel=channel,
    ):
        return AgentFrameworkConnector(tac=tac, create_agent=MagicMock(return_value=agent))


def _voice_live_connector(tac: MagicMock, session: MagicMock) -> VoiceLiveConnector:
    with patch(
        "tac_microsoft.voice_live_connector.VoiceChannel",
        MagicMock(return_value=MagicMock(send_response=AsyncMock())),
    ):
        connector = VoiceLiveConnector(tac=tac, config=_voice_live_config())
    session.connect = AsyncMock()
    session.configure = AsyncMock()
    session.close = AsyncMock()
    connector._voice_sessions["conv_1"] = session
    return connector


def _stream(*chunks: str, error: Exception | None = None) -> Any:
    async def stream(*_args: Any, **_kwargs: Any) -> AsyncGenerator[Any, None]:
        for chunk in chunks:
            yield chunk
        if error is not None:
            raise error

    return stream


def _memory() -> MagicMock:
    memory = MagicMock()
    memory.observations = [MagicMock(text=SECRET)]
    memory.summaries = [MagicMock(text=SECRET)]
    memory.sessions = []
    return memory


class TestVoiceLiveConnectorLogs:
    async def test_voice_turn_logs_lengths_not_text(
        self, records: list[logging.LogRecord], mock_tac: MagicMock, mock_voice_session: MagicMock
    ) -> None:
        mock_voice_session.conversation_id = "conv_1"
        session = MagicMock(send_message_and_stream=_stream(RESPONSE_SECRET))
        connector = _voice_live_connector(mock_tac, session)

        chunks = [
            c async for c in connector._stream_response(SECRET, mock_voice_session, _memory())
        ]

        assert chunks == [RESPONSE_SECRET]
        logged = _logged(records)
        assert "message_length" in logged and "response_length" in logged
        assert SECRET not in logged
        assert RESPONSE_SECRET not in logged

    async def test_streaming_error_logs_type_not_exception_text(
        self, records: list[logging.LogRecord], mock_tac: MagicMock, mock_voice_session: MagicMock
    ) -> None:
        mock_voice_session.conversation_id = "conv_1"
        error = RuntimeError(f"upstream rejected {SECRET}")
        session = MagicMock(send_message_and_stream=_stream(error=error))
        connector = _voice_live_connector(mock_tac, session)

        _ = [c async for c in connector._stream_response(SECRET, mock_voice_session, None)]

        errors = [r for r in records if r.levelno == logging.ERROR]
        assert errors and errors[0].__dict__["error_type"] == "RuntimeError"
        assert SECRET not in _logged(records)


class TestAgentFrameworkConnectorLogs:
    async def test_voice_turn_logs_lengths_not_text(
        self, records: list[logging.LogRecord], mock_tac: MagicMock, mock_voice_session: MagicMock
    ) -> None:
        agent = MagicMock(run=_stream(MagicMock(text=RESPONSE_SECRET)))
        connector = _agent_framework_connector(mock_tac, agent)

        chunks = [
            c async for c in connector._stream_response(SECRET, mock_voice_session, _memory())
        ]

        assert chunks == [RESPONSE_SECRET]
        logged = _logged(records)
        assert "message_length" in logged and "response_length" in logged
        assert SECRET not in logged
        assert RESPONSE_SECRET not in logged

    async def test_voice_streaming_error_logs_type_not_exception_text(
        self, records: list[logging.LogRecord], mock_tac: MagicMock, mock_voice_session: MagicMock
    ) -> None:
        agent = MagicMock(run=_stream(error=RuntimeError(f"model rejected {SECRET}")))
        connector = _agent_framework_connector(mock_tac, agent)

        _ = [c async for c in connector._stream_response(SECRET, mock_voice_session, None)]

        errors = [r for r in records if r.levelno == logging.ERROR]
        assert errors and errors[0].__dict__["error_type"] == "RuntimeError"
        assert SECRET not in _logged(records)

    async def test_messaging_error_logs_type_not_exception_text(
        self, records: list[logging.LogRecord], mock_tac: MagicMock, mock_sms_session: MagicMock
    ) -> None:
        agent = MagicMock(run=AsyncMock(side_effect=RuntimeError(f"model rejected {SECRET}")))
        connector = _agent_framework_connector(mock_tac, agent)

        await connector._handle_messaging_message(SECRET, mock_sms_session, _memory())

        errors = [r for r in records if r.levelno == logging.ERROR]
        assert errors and errors[0].__dict__["error_type"] == "RuntimeError"
        assert SECRET not in _logged(records)


class TestVoiceLiveToolLogs:
    @staticmethod
    def _session(executor: AsyncMock) -> VoiceLiveSession:
        tool = {
            "type": "function",
            "name": "look_up",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
        }
        config = _voice_live_config(tools=[tool], tool_executors={"look_up": executor})
        session = VoiceLiveSession(config, "conv_1")
        session._ws = MagicMock(send=AsyncMock())
        return session

    async def test_tool_call_logs_name_not_arguments_or_result(
        self, records: list[logging.LogRecord]
    ) -> None:
        session = self._session(AsyncMock(return_value=RESPONSE_SECRET))

        await session._execute_tool("look_up", "call_1", json.dumps({"query": SECRET}))

        logged = _logged(records)
        assert "look_up" in logged
        assert SECRET not in logged
        assert RESPONSE_SECRET not in logged

    async def test_tool_failure_logs_type_not_exception_text(
        self, records: list[logging.LogRecord]
    ) -> None:
        session = self._session(AsyncMock(side_effect=ValueError(f"no match for {SECRET}")))

        await session._execute_tool("look_up", "call_1", json.dumps({"query": SECRET}))

        errors = [r for r in records if r.levelno == logging.ERROR]
        assert errors and errors[0].__dict__["error_type"] == "ValueError"
        assert SECRET not in _logged(records)

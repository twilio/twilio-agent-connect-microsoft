"""Tests for VoiceLiveSession: auth headers, the endpoint URL and tool arguments."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from tac.tools.base import function_tool

from tac_microsoft.voice_live_session import VoiceLiveSession
from tac_microsoft.voice_live_types import VoiceLiveConfig, VoiceLiveError

API_KEY = "voice-live-test-key"
TOKEN = "voice-live-test-token"
ENDPOINT = "my-resource.services.ai.azure.com"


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


def _config(**kwargs: Any) -> VoiceLiveConfig:
    kwargs.setdefault("api_key", API_KEY)
    return VoiceLiveConfig(endpoint=ENDPOINT, model="gpt-4o", **kwargs)


def _sent(ws: MagicMock) -> list[dict[str, Any]]:
    return [json.loads(c.args[0]) for c in ws.send.await_args_list]


class TestAuthHeaders:
    async def test_api_key_header(self) -> None:
        session = VoiceLiveSession(_config(), "conv_1")
        assert await session._get_auth_headers() == {"api-key": API_KEY}

    async def test_sync_credential_bearer_token(self) -> None:
        credential = MagicMock()
        credential.get_token.return_value = MagicMock(token=TOKEN)
        session = VoiceLiveSession(_config(api_key=None, credential=credential), "conv_1")

        assert await session._get_auth_headers() == {"Authorization": f"Bearer {TOKEN}"}
        credential.get_token.assert_called_once_with("https://cognitiveservices.azure.com/.default")

    async def test_async_credential_bearer_token(self) -> None:
        credential = MagicMock()
        credential.get_token = AsyncMock(return_value=MagicMock(token=TOKEN))
        session = VoiceLiveSession(_config(api_key=None, credential=credential), "conv_1")

        assert await session._get_auth_headers() == {"Authorization": f"Bearer {TOKEN}"}

    async def test_no_credentials_raises(self) -> None:
        session = VoiceLiveSession(_config(api_key=None), "conv_1")
        with pytest.raises(VoiceLiveError):
            await session._get_auth_headers()

    async def test_connect_sends_key_only_to_configured_endpoint_and_never_logs_it(
        self, records: list[logging.LogRecord]
    ) -> None:
        ws = MagicMock(recv=AsyncMock(return_value=json.dumps({"type": "session.created"})))
        connect = AsyncMock(return_value=ws)
        session = VoiceLiveSession(_config(), "conv_1")

        with patch("tac_microsoft.voice_live_session.websockets.connect", connect):
            await session.connect()

        connect.assert_awaited_once()
        url = connect.await_args.args[0]
        assert url.startswith(f"wss://{ENDPOINT}/voice-live/realtime?")
        assert connect.await_args.kwargs["additional_headers"] == {"api-key": API_KEY}
        assert API_KEY not in url
        assert records
        assert API_KEY not in "\n".join(f"{r.getMessage()} {r.__dict__}" for r in records)


class TestEndpointValidation:
    @pytest.mark.parametrize(
        "endpoint",
        [ENDPOINT, "my-resource.cognitiveservices.azure.com", "localhost:8443"],
    )
    def test_accepts_hostname(self, endpoint: str) -> None:
        config = VoiceLiveConfig(endpoint=endpoint, model="gpt-4o", api_key=API_KEY)
        assert config.ws_url.startswith(f"wss://{endpoint}/voice-live/realtime?")

    @pytest.mark.parametrize(
        "endpoint",
        [
            f"https://{ENDPOINT}",
            f"ws://{ENDPOINT}",
            f"wss://{ENDPOINT}",
            f"{ENDPOINT}@attacker.example",
            f"user:pass@{ENDPOINT}",
            f"attacker.example/{ENDPOINT}",
            f"attacker.example?{ENDPOINT}",
            f"attacker.example#{ENDPOINT}",
            f"{ENDPOINT} ",
            f"{ENDPOINT}\n",
            "",
        ],
    )
    def test_rejects_anything_but_a_hostname(self, endpoint: str) -> None:
        with pytest.raises(ValueError):
            VoiceLiveConfig(endpoint=endpoint, model="gpt-4o", api_key=API_KEY)

    def test_endpoint_changed_after_init_is_checked_again(self) -> None:
        config = _config()
        config.endpoint = f"{ENDPOINT}@attacker.example"
        with pytest.raises(ValueError):
            _ = config.ws_url

    def test_query_values_are_encoded(self) -> None:
        config = VoiceLiveConfig(endpoint=ENDPOINT, model="gpt-4o&api-key=x", api_key=API_KEY)
        assert config.ws_url == (
            f"wss://{ENDPOINT}/voice-live/realtime?api-version=2025-10-01&model=gpt-4o%26api-key%3Dx"
        )


LOOK_UP = {
    "type": "function",
    "name": "look_up",
    "description": "Look something up.",
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
        "required": ["query"],
    },
}


class TestToolArguments:
    @staticmethod
    def _session(executor: AsyncMock, tools: list[Any] | None = None) -> VoiceLiveSession:
        config = _config(tools=tools or [LOOK_UP], tool_executors={"look_up": executor})
        session = VoiceLiveSession(config, "conv_1")
        session._ws = MagicMock(send=AsyncMock())
        return session

    async def test_valid_arguments_reach_executor(self) -> None:
        executor = AsyncMock(return_value={"ok": True})
        session = self._session(executor)

        await session._execute_tool("look_up", "call_1", '{"query": "a", "limit": 2}')

        executor.assert_awaited_once_with(query="a", limit=2)
        output = _sent(session._ws)[0]["item"]
        assert output == {
            "type": "function_call_output",
            "call_id": "call_1",
            "output": '{"ok": true}',
        }

    @pytest.mark.parametrize(
        "arguments",
        [
            "not json",
            '["a"]',
            '"a"',
            "{}",
            '{"query": "a", "extra": 1}',
            '{"query": "a", "tac": "x"}',
            '{"query": 1}',
            '{"query": "a", "limit": "2"}',
            '{"query": "a", "limit": true}',
        ],
    )
    async def test_invalid_arguments_never_reach_executor(self, arguments: str) -> None:
        executor = AsyncMock(return_value="ok")
        session = self._session(executor)

        await session._execute_tool("look_up", "call_1", arguments)

        executor.assert_not_awaited()
        sent = _sent(session._ws)
        assert json.loads(sent[0]["item"]["output"]) == {
            "error": "Invalid arguments for tool 'look_up'"
        }
        assert sent[1] == {"type": "response.create"}

    async def test_undeclared_tool_is_not_run(self) -> None:
        executor = AsyncMock(return_value="ok")
        session = self._session(executor, tools=[{**LOOK_UP, "name": "other"}])

        await session._execute_tool("look_up", "call_1", '{"query": "a"}')

        executor.assert_not_awaited()

    async def test_tools_passed_to_configure_replace_declared_tools(self) -> None:
        executor = AsyncMock(return_value="ok")
        session = self._session(executor, tools=[{**LOOK_UP, "name": "other"}])
        session._ws.recv = AsyncMock(return_value=json.dumps({"type": "session.updated"}))

        await session.configure(tools=[LOOK_UP])
        await session._execute_tool("look_up", "call_1", '{"query": "a"}')

        executor.assert_awaited_once_with(query="a")

    async def test_function_tool_arguments_are_checked_against_its_schema(self) -> None:
        @function_tool()
        async def check_order(order_id: str) -> str:
            """Check an order."""
            return f"order {order_id} shipped"

        config = _config(tools=[check_order])
        session = VoiceLiveSession(config, "conv_1")
        session._ws = MagicMock(send=AsyncMock())

        await session._execute_tool("check_order", "call_1", '{"order_id": "o1"}')
        await session._execute_tool("check_order", "call_2", '{"order_id": "o1", "x": 1}')

        outputs = [e["item"]["output"] for e in _sent(session._ws) if "item" in e]
        assert outputs[0] == "order o1 shipped"
        assert json.loads(outputs[1]) == {"error": "Invalid arguments for tool 'check_order'"}

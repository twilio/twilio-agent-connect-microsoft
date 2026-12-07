"""Tools must not log user content or LLM tool-call arguments."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest

from tac_microsoft.agent_framework_tools import interstitial_filler

SECRET = "end-user-secret-text"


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

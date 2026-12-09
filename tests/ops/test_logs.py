import io
import json
from collections.abc import Iterator

import pytest
import structlog

from arkraider.ops.logs import configure_logging, get_logger


@pytest.fixture(autouse=True)
def reset_structlog() -> Iterator[None]:
    yield
    structlog.reset_defaults()


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_json_lines_when_not_a_tty() -> None:
    stream = io.StringIO()
    configure_logging("auto", stream=stream)

    get_logger(component="test").info("round_completed", polled=3)

    line = json.loads(stream.getvalue())
    assert line["event"] == "round_completed"
    assert line["polled"] == 3
    assert line["component"] == "test"
    assert line["level"] == "info"
    assert line["timestamp"].endswith("Z")


def test_console_output_on_a_tty() -> None:
    stream = Tty()
    configure_logging("auto", stream=stream)

    get_logger().info("hello", shop="alternate")

    output = stream.getvalue()
    assert "hello" in output
    assert "alternate" in output
    assert not output.startswith("{")


def test_format_can_be_forced() -> None:
    stream = Tty()
    configure_logging("json", stream=stream)

    get_logger().warning("careful")

    assert json.loads(stream.getvalue())["level"] == "warning"


def test_debug_is_filtered() -> None:
    stream = io.StringIO()
    configure_logging("json", stream=stream)

    get_logger().debug("noise")

    assert stream.getvalue() == ""


def test_exceptions_become_structured() -> None:
    stream = io.StringIO()
    configure_logging("json", stream=stream)

    hidden = "local-value-xyz"  # a local variable that must not end up in the log
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        get_logger().error("handler_failed", exc_info=exc)

    line = json.loads(stream.getvalue())
    assert line["exception"][0]["exc_type"] == "RuntimeError"
    assert hidden not in stream.getvalue()


def test_console_tracebacks_have_no_locals() -> None:
    stream = io.StringIO()
    configure_logging("console", stream=stream)

    hidden = "local-value-xyz"
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        get_logger().error("handler_failed", exc_info=exc)

    assert "RuntimeError: boom" in stream.getvalue()
    assert hidden not in stream.getvalue()

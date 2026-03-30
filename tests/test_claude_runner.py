"""Unit tests for ClaudeRunner and ClaudeAnalysis.

All subprocess calls are mocked via monkeypatching so no real claude CLI
is required during testing.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scout.analysis.claude_runner import (
    JSON_SCHEMA,
    ClaudeAnalysis,
    ClaudeRunner,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_completed_process(structured_output: dict | None = None, returncode: int = 0,
                             stdout: str | None = None, stderr: str = "") -> MagicMock:
    """Build a mock CompletedProcess result.

    Mimics claude CLI --output-format json which wraps the AI text response
    in {"result": "<json string>", ...}.
    """
    mock = MagicMock(spec=subprocess.CompletedProcess)
    mock.returncode = returncode
    mock.stderr = stderr
    if stdout is not None:
        mock.stdout = stdout
    else:
        inner = json.dumps(structured_output or _default_structured())
        payload = {"result": inner, "type": "result", "is_error": False}
        mock.stdout = json.dumps(payload)
    return mock


def _make_mock_popen(structured_output: dict | None = None, returncode: int = 0,
                      stdout: str | None = None, stderr: str = "") -> MagicMock:
    """Build a mock Popen instance for the new subprocess lifecycle.

    The invoke() method now uses Popen + communicate() instead of subprocess.run.
    """
    if stdout is None:
        inner = json.dumps(structured_output or _default_structured())
        payload = {"result": inner, "type": "result", "is_error": False}
        stdout = json.dumps(payload)

    mock_proc = MagicMock()
    mock_proc.communicate.return_value = (stdout, stderr)
    mock_proc.returncode = returncode
    mock_proc.poll.return_value = None  # process "running"
    return mock_proc


def _default_structured() -> dict:
    return {
        "probability": 65,
        "confidence": "MEDIUM",
        "reasoning": "Based on recent polling data and historical trends.",
        "risks": ["polling uncertainty", "turnout variability"],
        "recommended_side": "YES",
    }


def _make_market(
    question: str = "Will it rain tomorrow?",
    description: str = "Weather forecast question.",
    hours_to_expiry: float = 48.0,
    condition_id: str = "cond-001",
) -> dict:
    return {
        "condition_id": condition_id,
        "question": question,
        "description": description,
        "hours_to_expiry": hours_to_expiry,
        "yes_price": 0.55,
    }


# ---------------------------------------------------------------------------
# ClaudeAnalysis dataclass
# ---------------------------------------------------------------------------


class TestClaudeAnalysis:
    def test_construction(self) -> None:
        analysis = ClaudeAnalysis(
            probability=70,
            confidence="HIGH",
            reasoning="Strong evidence",
            risks=["black swan"],
            recommended_side="YES",
        )
        assert analysis.probability == 70
        assert analysis.confidence == "HIGH"
        assert analysis.recommended_side == "YES"
        assert analysis.risks == ["black swan"]


# ---------------------------------------------------------------------------
# ClaudeRunner.render_prompt
# ---------------------------------------------------------------------------


class TestRenderPrompt:
    def test_renders_question_and_description(self) -> None:
        runner = ClaudeRunner()
        market = _make_market(question="Will X happen?", description="Details here.", hours_to_expiry=72.0)
        template_path = Path(__file__).resolve().parent.parent / "prompts" / "tier1_scan.md"
        result = runner.render_prompt(template_path, market)
        assert "Will X happen?" in result
        assert "Details here." in result
        assert "72" in result

    def test_truncates_long_description(self) -> None:
        runner = ClaudeRunner(max_description_chars=50)
        long_desc = "x" * 200
        market = _make_market(description=long_desc)
        template_path = Path(__file__).resolve().parent.parent / "prompts" / "tier1_scan.md"
        result = runner.render_prompt(template_path, market)
        assert "[...]" in result
        # The rendered description section should not contain more than 50 x chars
        assert "x" * 51 not in result

    def test_sanitizes_price_near_trading_word(self) -> None:
        runner = ClaudeRunner()
        description = "Currently trading at 0.73 on the market."
        market = _make_market(description=description)
        template_path = Path(__file__).resolve().parent.parent / "prompts" / "tier1_scan.md"
        result = runner.render_prompt(template_path, market)
        assert "0.73" not in result
        assert "[REDACTED]" in result

    def test_sanitizes_price_near_price_word(self) -> None:
        runner = ClaudeRunner()
        description = "The price is 45.50 dollars per share."
        market = _make_market(description=description)
        template_path = Path(__file__).resolve().parent.parent / "prompts" / "tier1_scan.md"
        result = runner.render_prompt(template_path, market)
        assert "45.50" not in result
        assert "[REDACTED]" in result

    def test_keeps_non_price_decimals(self) -> None:
        runner = ClaudeRunner()
        # "3.14" appears nowhere near any price context word
        description = "The ratio of circumference to diameter is 3.14159."
        market = _make_market(description=description)
        template_path = Path(__file__).resolve().parent.parent / "prompts" / "tier1_scan.md"
        result = runner.render_prompt(template_path, market)
        # Should keep the decimal as there's no price context word nearby
        assert "3.14159" in result


# ---------------------------------------------------------------------------
# ClaudeRunner.invoke — async coroutine check
# ---------------------------------------------------------------------------


class TestInvokeAsync:
    def test_invoke_is_coroutinefunction(self) -> None:
        runner = ClaudeRunner()
        assert asyncio.iscoroutinefunction(runner.invoke)

    def test_run_tier1_is_coroutinefunction(self) -> None:
        runner = ClaudeRunner()
        assert asyncio.iscoroutinefunction(runner.run_tier1)

    def test_run_tier2_is_coroutinefunction(self) -> None:
        runner = ClaudeRunner()
        assert asyncio.iscoroutinefunction(runner.run_tier2)


# ---------------------------------------------------------------------------
# ClaudeRunner.invoke — success path
# ---------------------------------------------------------------------------


class TestInvokeSuccess:
    async def test_parses_structured_output(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(_default_structured())

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "claude-sonnet-4-5")

        assert analysis is not None
        assert analysis.probability == 65
        assert analysis.confidence == "MEDIUM"
        assert analysis.reasoning == "Based on recent polling data and historical trends."
        assert analysis.risks == ["polling uncertainty", "turnout variability"]
        assert analysis.recommended_side == "YES"

    async def test_returns_claude_analysis_instance(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(_default_structured())

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "some-model")

        assert isinstance(analysis, ClaudeAnalysis)


# ---------------------------------------------------------------------------
# ClaudeRunner.invoke — error handling
# ---------------------------------------------------------------------------


class TestInvokeErrorHandling:
    async def test_returns_none_on_timeout(self) -> None:
        runner = ClaudeRunner(timeout=1)
        mock_proc = MagicMock()
        mock_proc.communicate.side_effect = subprocess.TimeoutExpired(cmd="claude", timeout=1)
        mock_proc.kill.return_value = None
        mock_proc.wait.return_value = None

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "claude-sonnet-4-5")

        assert analysis is None
        mock_proc.kill.assert_called_once()

    async def test_returns_none_on_nonzero_exit_code(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(returncode=1, stderr="Error: not found")

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "claude-sonnet-4-5")

        assert analysis is None

    async def test_returns_none_on_malformed_json(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(stdout="not valid json {", stderr="")

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "claude-sonnet-4-5")

        assert analysis is None

    async def test_returns_none_when_result_key_missing(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(
            stdout=json.dumps({"type": "error", "is_error": True}), stderr=""
        )

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "sonnet")

        assert analysis is None

    async def test_returns_none_on_incomplete_structured_output(self) -> None:
        runner = ClaudeRunner()
        mock_proc = _make_mock_popen(
            stdout=json.dumps({"structured_output": {"probability": 50}}), stderr=""
        )

        with patch("scout.analysis.claude_runner.subprocess.Popen", return_value=mock_proc):
            analysis = await runner.invoke("test prompt", "claude-sonnet-4-5")

        assert analysis is None


# ---------------------------------------------------------------------------
# ClaudeRunner tier1/tier2 model selection
# ---------------------------------------------------------------------------


class TestTierModelSelection:
    async def test_tier1_uses_tier1_model(self) -> None:
        runner = ClaudeRunner(tier1_model="test-sonnet", tier2_model="test-opus")
        market = _make_market()
        captured_cmd: list = []

        def fake_popen(cmd, **kwargs):  # noqa: ANN001, ANN202
            captured_cmd.extend(cmd)
            mock_proc = _make_mock_popen(_default_structured())
            return mock_proc

        with patch("scout.analysis.claude_runner.subprocess.Popen", side_effect=fake_popen):
            await runner.run_tier1(market)

        assert "test-sonnet" in captured_cmd
        assert "test-opus" not in captured_cmd

    async def test_tier2_uses_tier2_model(self) -> None:
        runner = ClaudeRunner(tier1_model="test-sonnet", tier2_model="test-opus")
        market = _make_market()
        captured_cmd: list = []

        def fake_popen(cmd, **kwargs):  # noqa: ANN001, ANN202
            captured_cmd.extend(cmd)
            mock_proc = _make_mock_popen(_default_structured())
            return mock_proc

        with patch("scout.analysis.claude_runner.subprocess.Popen", side_effect=fake_popen):
            await runner.run_tier2(market)

        assert "test-opus" in captured_cmd
        assert "test-sonnet" not in captured_cmd

    async def test_invoke_includes_required_cli_flags(self) -> None:
        runner = ClaudeRunner()
        captured_cmd: list = []
        captured_input: str | None = None

        def fake_popen(cmd, **kwargs):  # noqa: ANN001, ANN202
            captured_cmd.extend(cmd)
            mock_proc = _make_mock_popen(_default_structured())
            # Capture the input that will be passed to communicate()
            original_communicate = mock_proc.communicate

            def capture_communicate(input=None, timeout=None):  # noqa: ANN001, ANN202
                nonlocal captured_input
                captured_input = input
                return original_communicate(input=input, timeout=timeout)

            mock_proc.communicate = capture_communicate
            return mock_proc

        with patch("scout.analysis.claude_runner.subprocess.Popen", side_effect=fake_popen):
            await runner.invoke("prompt text", "some-model")

        assert any("claude" in str(c).lower() for c in captured_cmd)
        assert "-p" in captured_cmd
        assert "--model" in captured_cmd
        assert "--output-format" in captured_cmd
        assert "json" in captured_cmd
        assert "--dangerously-skip-permissions" in captured_cmd
        # Prompt is piped via stdin, not as a CLI argument
        assert captured_input == "prompt text"


# ---------------------------------------------------------------------------
# JSON_SCHEMA structure
# ---------------------------------------------------------------------------


class TestJsonSchema:
    def test_schema_has_required_fields(self) -> None:
        required = JSON_SCHEMA["required"]
        assert "probability" in required
        assert "confidence" in required
        assert "reasoning" in required
        assert "risks" in required
        assert "recommended_side" in required

    def test_probability_bounds(self) -> None:
        prob_schema = JSON_SCHEMA["properties"]["probability"]
        assert prob_schema["minimum"] == 1
        assert prob_schema["maximum"] == 99

    def test_confidence_enum(self) -> None:
        conf_schema = JSON_SCHEMA["properties"]["confidence"]
        assert set(conf_schema["enum"]) == {"LOW", "MEDIUM", "HIGH"}

    def test_recommended_side_enum(self) -> None:
        side_schema = JSON_SCHEMA["properties"]["recommended_side"]
        assert set(side_schema["enum"]) == {"YES", "NO", "SKIP"}

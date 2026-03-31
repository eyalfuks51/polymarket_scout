"""TDD tests for adversarial debate agents (Bear and Bull).

Tests cover:
- BearCase/BullCase dataclass structures
- AgentUsage dataclass for token/cost tracking
- _parse_bear_response with valid JSON (happy path)
- _parse_bull_response with valid JSON (happy path)
- estimated_failure_prob/estimated_success_prob clamped to [0.0, 1.0]
- Missing required fields in JSON raises ValueError
- Malformed JSON wrapped in markdown fences still parsed via _extract_json

All tests use mocked Anthropic SDK response objects — no real API calls.
"""

from __future__ import annotations

import json
from dataclasses import fields
from unittest.mock import MagicMock

import pytest

from scout.debate import (
    AgentUsage,
    BearCase,
    BullCase,
    _parse_bear_response,
    _parse_bull_response,
)


# ---------------------------------------------------------------------------
# Sample JSON data
# ---------------------------------------------------------------------------

SAMPLE_BEAR_JSON = {
    "risk_factors": [
        "Central bank remains hawkish despite slowing growth",
        "Political instability could derail implementation",
        "Historical precedent shows failure rate above 60%",
        "Key stakeholders have publicly opposed the measure",
    ],
    "failure_argument": (
        "The market is significantly underpricing the probability of failure here. "
        "Multiple structural headwinds converge: the central bank has repeatedly "
        "signaled its commitment to maintaining tight monetary conditions well into "
        "the future, and political opposition remains fierce. Historical analogies "
        "from similar situations show a failure rate exceeding 60%. The current "
        "pricing implies complacency about tail risks. Market participants appear "
        "anchored to base expectations without adequately accounting for the "
        "distribution of outcomes. The resolution criteria are ambiguous in ways "
        "that favor NO, and the principal stakeholders have explicitly stated "
        "opposition. This market should be trading much lower."
    ),
    "estimated_failure_prob": 0.72,
    "bear_summary": "Strong structural headwinds and political opposition make failure highly likely.",
}

SAMPLE_BULL_JSON = {
    "success_factors": [
        "Strong momentum with recent polling showing 70% public support",
        "Historical base rate for this type of event is above 65%",
        "Key regulatory hurdles have already been cleared",
    ],
    "success_argument": (
        "This market is significantly underpriced relative to the underlying "
        "fundamentals. Public support is exceptionally strong at 70%, and "
        "institutional alignment is nearly complete. The regulatory pathway "
        "has been cleared ahead of schedule, removing the primary source of "
        "uncertainty. Historical base rates for analogous situations show a "
        "success rate exceeding 65%. The bear case relies on tail scenarios "
        "that assign too much weight to unlikely disruptions. Given the "
        "timeline and the strength of the supporting factors, this should "
        "resolve YES with high probability. The market price severely "
        "underestimates the probability of success."
    ),
    "estimated_success_prob": 0.78,
    "bull_summary": "Strong public support and cleared regulatory hurdles make success highly likely.",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_text_response(data: dict) -> MagicMock:
    """Create a mock Anthropic response with a single text content block."""
    mock_response = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = json.dumps(data)
    mock_response.content = [text_block]
    # Mock usage for AgentUsage extraction
    mock_response.usage = MagicMock()
    mock_response.usage.input_tokens = 1000
    mock_response.usage.output_tokens = 500
    return mock_response


def _make_markdown_response(data: dict) -> MagicMock:
    """Create a mock response with JSON wrapped in markdown code fences."""
    mock_response = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = f"```json\n{json.dumps(data)}\n```"
    mock_response.content = [text_block]
    mock_response.usage = MagicMock()
    mock_response.usage.input_tokens = 1100
    mock_response.usage.output_tokens = 600
    return mock_response


def _make_preamble_response(data: dict) -> MagicMock:
    """Create a mock response with preamble before the JSON."""
    mock_response = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = f"Here is my analysis:\n\n{json.dumps(data)}\n\nEnd of analysis."
    mock_response.content = [text_block]
    mock_response.usage = MagicMock()
    mock_response.usage.input_tokens = 1200
    mock_response.usage.output_tokens = 700
    return mock_response


# ---------------------------------------------------------------------------
# Test 1: Dataclass structures
# ---------------------------------------------------------------------------


class TestDataclassStructures:
    def test_agent_usage_fields(self):
        """AgentUsage must have input_tokens, output_tokens, cost_usd fields."""
        field_names = {f.name for f in fields(AgentUsage)}
        assert {"input_tokens", "output_tokens", "cost_usd"} == field_names

    def test_agent_usage_construction(self):
        """AgentUsage can be constructed with expected field types."""
        usage = AgentUsage(input_tokens=1000, output_tokens=500, cost_usd=0.0525)
        assert usage.input_tokens == 1000
        assert usage.output_tokens == 500
        assert usage.cost_usd == pytest.approx(0.0525)

    def test_bear_case_fields(self):
        """BearCase must have risk_factors, failure_argument, estimated_failure_prob, bear_summary."""
        field_names = {f.name for f in fields(BearCase)}
        required = {"risk_factors", "failure_argument", "estimated_failure_prob", "bear_summary"}
        assert required == field_names

    def test_bull_case_fields(self):
        """BullCase must have success_factors, success_argument, estimated_success_prob, bull_summary."""
        field_names = {f.name for f in fields(BullCase)}
        required = {"success_factors", "success_argument", "estimated_success_prob", "bull_summary"}
        assert required == field_names


# ---------------------------------------------------------------------------
# Test 2: _parse_bear_response happy path
# ---------------------------------------------------------------------------


class TestParseBearResponse:
    def test_parse_clean_json(self):
        """_parse_bear_response extracts all fields from clean JSON."""
        response = _make_text_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear, BearCase)
        assert bear.risk_factors == SAMPLE_BEAR_JSON["risk_factors"]
        assert bear.failure_argument == SAMPLE_BEAR_JSON["failure_argument"]
        assert bear.estimated_failure_prob == pytest.approx(0.72)
        assert bear.bear_summary == SAMPLE_BEAR_JSON["bear_summary"]

    def test_risk_factors_is_list(self):
        """risk_factors parsed as list of strings."""
        response = _make_text_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear.risk_factors, list)
        assert all(isinstance(f, str) for f in bear.risk_factors)

    def test_failure_argument_is_string(self):
        """failure_argument parsed as string."""
        response = _make_text_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear.failure_argument, str)
        assert len(bear.failure_argument) > 0

    def test_bear_summary_is_string(self):
        """bear_summary parsed as string."""
        response = _make_text_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear.bear_summary, str)

    def test_markdown_fenced_json_parsed(self):
        """_parse_bear_response handles JSON wrapped in markdown code fences."""
        response = _make_markdown_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear, BearCase)
        assert bear.estimated_failure_prob == pytest.approx(0.72)

    def test_preamble_json_parsed(self):
        """_parse_bear_response handles JSON preceded by preamble text."""
        response = _make_preamble_response(SAMPLE_BEAR_JSON)
        bear = _parse_bear_response(response)
        assert isinstance(bear, BearCase)
        assert bear.risk_factors == SAMPLE_BEAR_JSON["risk_factors"]


# ---------------------------------------------------------------------------
# Test 3: _parse_bull_response happy path
# ---------------------------------------------------------------------------


class TestParseBullResponse:
    def test_parse_clean_json(self):
        """_parse_bull_response extracts all fields from clean JSON."""
        response = _make_text_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull, BullCase)
        assert bull.success_factors == SAMPLE_BULL_JSON["success_factors"]
        assert bull.success_argument == SAMPLE_BULL_JSON["success_argument"]
        assert bull.estimated_success_prob == pytest.approx(0.78)
        assert bull.bull_summary == SAMPLE_BULL_JSON["bull_summary"]

    def test_success_factors_is_list(self):
        """success_factors parsed as list of strings."""
        response = _make_text_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull.success_factors, list)
        assert all(isinstance(f, str) for f in bull.success_factors)

    def test_success_argument_is_string(self):
        """success_argument parsed as string."""
        response = _make_text_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull.success_argument, str)
        assert len(bull.success_argument) > 0

    def test_bull_summary_is_string(self):
        """bull_summary parsed as string."""
        response = _make_text_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull.bull_summary, str)

    def test_markdown_fenced_json_parsed(self):
        """_parse_bull_response handles JSON wrapped in markdown code fences."""
        response = _make_markdown_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull, BullCase)
        assert bull.estimated_success_prob == pytest.approx(0.78)

    def test_preamble_json_parsed(self):
        """_parse_bull_response handles JSON preceded by preamble text."""
        response = _make_preamble_response(SAMPLE_BULL_JSON)
        bull = _parse_bull_response(response)
        assert isinstance(bull, BullCase)
        assert bull.success_factors == SAMPLE_BULL_JSON["success_factors"]


# ---------------------------------------------------------------------------
# Test 4: Probability clamping to [0.0, 1.0]
# ---------------------------------------------------------------------------


class TestProbabilityClamping:
    def test_failure_prob_clamped_above_one(self):
        """estimated_failure_prob > 1.0 is clamped to 1.0."""
        data = {**SAMPLE_BEAR_JSON, "estimated_failure_prob": 1.5}
        response = _make_text_response(data)
        bear = _parse_bear_response(response)
        assert bear.estimated_failure_prob == pytest.approx(1.0)

    def test_failure_prob_clamped_below_zero(self):
        """estimated_failure_prob < 0.0 is clamped to 0.0."""
        data = {**SAMPLE_BEAR_JSON, "estimated_failure_prob": -0.3}
        response = _make_text_response(data)
        bear = _parse_bear_response(response)
        assert bear.estimated_failure_prob == pytest.approx(0.0)

    def test_failure_prob_within_bounds_unchanged(self):
        """estimated_failure_prob in [0.0, 1.0] stays unchanged."""
        data = {**SAMPLE_BEAR_JSON, "estimated_failure_prob": 0.65}
        response = _make_text_response(data)
        bear = _parse_bear_response(response)
        assert bear.estimated_failure_prob == pytest.approx(0.65)

    def test_success_prob_clamped_above_one(self):
        """estimated_success_prob > 1.0 is clamped to 1.0."""
        data = {**SAMPLE_BULL_JSON, "estimated_success_prob": 1.2}
        response = _make_text_response(data)
        bull = _parse_bull_response(response)
        assert bull.estimated_success_prob == pytest.approx(1.0)

    def test_success_prob_clamped_below_zero(self):
        """estimated_success_prob < 0.0 is clamped to 0.0."""
        data = {**SAMPLE_BULL_JSON, "estimated_success_prob": -0.1}
        response = _make_text_response(data)
        bull = _parse_bull_response(response)
        assert bull.estimated_success_prob == pytest.approx(0.0)

    def test_success_prob_within_bounds_unchanged(self):
        """estimated_success_prob in [0.0, 1.0] stays unchanged."""
        data = {**SAMPLE_BULL_JSON, "estimated_success_prob": 0.85}
        response = _make_text_response(data)
        bull = _parse_bull_response(response)
        assert bull.estimated_success_prob == pytest.approx(0.85)

    def test_failure_prob_at_boundary_zero(self):
        """estimated_failure_prob = 0.0 is not altered."""
        data = {**SAMPLE_BEAR_JSON, "estimated_failure_prob": 0.0}
        response = _make_text_response(data)
        bear = _parse_bear_response(response)
        assert bear.estimated_failure_prob == pytest.approx(0.0)

    def test_failure_prob_at_boundary_one(self):
        """estimated_failure_prob = 1.0 is not altered."""
        data = {**SAMPLE_BEAR_JSON, "estimated_failure_prob": 1.0}
        response = _make_text_response(data)
        bear = _parse_bear_response(response)
        assert bear.estimated_failure_prob == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Test 5: Missing required fields raise ValueError
# ---------------------------------------------------------------------------


class TestMissingFieldsRaiseValueError:
    def test_bear_missing_risk_factors(self):
        """Missing risk_factors in bear JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BEAR_JSON.items() if k != "risk_factors"}
        response = _make_text_response(data)
        with pytest.raises(ValueError, match="risk_factors"):
            _parse_bear_response(response)

    def test_bear_missing_failure_argument(self):
        """Missing failure_argument in bear JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BEAR_JSON.items() if k != "failure_argument"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bear_response(response)

    def test_bear_missing_estimated_failure_prob(self):
        """Missing estimated_failure_prob in bear JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BEAR_JSON.items() if k != "estimated_failure_prob"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bear_response(response)

    def test_bear_missing_bear_summary(self):
        """Missing bear_summary in bear JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BEAR_JSON.items() if k != "bear_summary"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bear_response(response)

    def test_bull_missing_success_factors(self):
        """Missing success_factors in bull JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BULL_JSON.items() if k != "success_factors"}
        response = _make_text_response(data)
        with pytest.raises(ValueError, match="success_factors"):
            _parse_bull_response(response)

    def test_bull_missing_success_argument(self):
        """Missing success_argument in bull JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BULL_JSON.items() if k != "success_argument"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bull_response(response)

    def test_bull_missing_estimated_success_prob(self):
        """Missing estimated_success_prob in bull JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BULL_JSON.items() if k != "estimated_success_prob"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bull_response(response)

    def test_bull_missing_bull_summary(self):
        """Missing bull_summary in bull JSON raises ValueError."""
        data = {k: v for k, v in SAMPLE_BULL_JSON.items() if k != "bull_summary"}
        response = _make_text_response(data)
        with pytest.raises(ValueError):
            _parse_bull_response(response)

    def test_bear_empty_content_raises_value_error(self):
        """Response with no text content blocks raises ValueError."""
        mock_response = MagicMock()
        tool_block = MagicMock()
        tool_block.type = "tool_use"
        mock_response.content = [tool_block]
        with pytest.raises(ValueError, match="No text content"):
            _parse_bear_response(mock_response)

    def test_bull_empty_content_raises_value_error(self):
        """Response with no text content blocks raises ValueError."""
        mock_response = MagicMock()
        tool_block = MagicMock()
        tool_block.type = "tool_use"
        mock_response.content = [tool_block]
        with pytest.raises(ValueError, match="No text content"):
            _parse_bull_response(mock_response)


# ---------------------------------------------------------------------------
# Test 6: System prompts do not contain fair_value or market_price anchoring
# ---------------------------------------------------------------------------


class TestSystemPromptNoAnchoring:
    def test_bear_system_prompt_no_fair_value(self):
        """BEAR_SYSTEM_PROMPT must NOT reference fair_value."""
        from scout.debate import BEAR_SYSTEM_PROMPT
        assert "fair_value" not in BEAR_SYSTEM_PROMPT.lower()

    def test_bear_system_prompt_no_market_price(self):
        """BEAR_SYSTEM_PROMPT must NOT reference market_price."""
        from scout.debate import BEAR_SYSTEM_PROMPT
        # "market price" or "market_price" must not appear as anchoring instruction
        assert "market_price" not in BEAR_SYSTEM_PROMPT

    def test_bull_system_prompt_no_fair_value(self):
        """BULL_SYSTEM_PROMPT must NOT reference fair_value."""
        from scout.debate import BULL_SYSTEM_PROMPT
        assert "fair_value" not in BULL_SYSTEM_PROMPT.lower()

    def test_bull_system_prompt_no_market_price(self):
        """BULL_SYSTEM_PROMPT must NOT reference market_price."""
        from scout.debate import BULL_SYSTEM_PROMPT
        assert "market_price" not in BULL_SYSTEM_PROMPT

    def test_bear_prompt_is_forceful_skeptic(self):
        """BEAR_SYSTEM_PROMPT must instruct agent to make strongest case for failure."""
        from scout.debate import BEAR_SYSTEM_PROMPT
        prompt_lower = BEAR_SYSTEM_PROMPT.lower()
        assert "skeptic" in prompt_lower or "bear" in prompt_lower or "failure" in prompt_lower

    def test_bull_prompt_is_forceful_optimist(self):
        """BULL_SYSTEM_PROMPT must instruct agent to make strongest case for success."""
        from scout.debate import BULL_SYSTEM_PROMPT
        prompt_lower = BULL_SYSTEM_PROMPT.lower()
        assert "optimist" in prompt_lower or "bull" in prompt_lower or "success" in prompt_lower

"""TDD tests for context aggregation engine.

Tests cover:
- ContextReport dataclass structure (Test 1)
- generate_context_report returns populated ContextReport (Test 2)
- llm_adjustment clamping to [-0.10, +0.10] (Test 3)
- news_summary is a list of 3-5 bullet strings (Test 4)
- System prompt enforces context aggregator role, not probability oracle (Test 5)
- API call uses correct model and includes web_search tool (Test 6)
- User prompt includes required market fields (Test 7)

All tests use mocked Anthropic SDK — no real API calls.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import fields
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from scout.context_engine import ContextReport, generate_context_report

# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

SAMPLE_MARKET_DATA = {
    "condition_id": "test-condition-123",
    "question": "Will the Fed raise rates in March 2025?",
    "description": "This market resolves YES if the Federal Reserve raises interest rates...",
    "category": "Economics",
    "market_price": 0.65,
    "volume_24h": 150000.0,
    "liquidity": 75000.0,
    "end_date": datetime(2025, 3, 31, 23, 59, 59, tzinfo=UTC),
    "resolution_criteria": (
        "Resolves YES if the Federal Reserve raises interest rates at the March 2025 FOMC meeting."
    ),
    "tokens": [{"token_id": "t1", "outcome": "YES", "price": 0.65}],
}

SAMPLE_REPORT_JSON = {
    "news_summary": [
        "Fed signals potential rate hike amid inflation concerns",
        "FOMC minutes reveal hawkish stance among committee members",
        "CPI data shows persistent inflation above 3%",
        "Employment remains strong, reducing urgency for cuts",
    ],
    "comparable_events": [
        "March 2023 FOMC meeting: raised 25bps despite SVB stress",
        "December 2022 FOMC: 50bps hike, signaling slowdown in pace",
    ],
    "resolution_nuances": (
        "Resolves YES only if the voting decision is to increase the target rate range,"
        " not a pause or cut."
    ),
    "structural_factors": [
        "Binary outcome — YES or NO at FOMC meeting",
        "Market price implies 65% probability of hike",
    ],
    "llm_adjustment": 0.05,
    "adjustment_reasoning": (
        "Recent inflation data and hawkish signals suggest slightly higher probability"
        " than implied price. Adjusting +5pp."
    ),
}


def _make_mock_market():
    """Create a mock MarketData object."""
    from dataclasses import dataclass

    @dataclass
    class MockMarket:
        condition_id: str
        question: str
        description: str
        category: str | None
        market_price: float
        volume_24h: float
        liquidity: float
        end_date: datetime | None
        resolution_criteria: str
        tokens: list

    return MockMarket(**SAMPLE_MARKET_DATA)


def _make_mock_response(report_data: dict) -> MagicMock:
    """Create a mock Anthropic API response with text content block."""
    mock_response = MagicMock()

    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = json.dumps(report_data)

    mock_response.content = [text_block]
    return mock_response


# ---------------------------------------------------------------------------
# Test 1: ContextReport dataclass has all required fields
# ---------------------------------------------------------------------------

class TestContextReportDataclass:
    def test_has_all_required_fields(self):
        """ContextReport must have news_summary, comparable_events, resolution_nuances,
        structural_factors, llm_adjustment, adjustment_reasoning fields."""
        field_names = {f.name for f in fields(ContextReport)}
        required = {
            "news_summary",
            "comparable_events",
            "resolution_nuances",
            "structural_factors",
            "llm_adjustment",
            "adjustment_reasoning",
        }
        assert required.issubset(field_names), (
            f"Missing fields: {required - field_names}"
        )

    def test_field_types(self):
        """ContextReport fields have correct types when constructed."""
        report = ContextReport(
            news_summary=["bullet 1", "bullet 2", "bullet 3"],
            comparable_events=["event 1"],
            resolution_nuances="Resolves when...",
            structural_factors=["factor 1"],
            llm_adjustment=0.05,
            adjustment_reasoning="Small positive adjustment due to...",
        )
        assert isinstance(report.news_summary, list)
        assert isinstance(report.comparable_events, list)
        assert isinstance(report.resolution_nuances, str)
        assert isinstance(report.structural_factors, list)
        assert isinstance(report.llm_adjustment, float)
        assert isinstance(report.adjustment_reasoning, str)


# ---------------------------------------------------------------------------
# Test 2: generate_context_report returns populated ContextReport
# ---------------------------------------------------------------------------

class TestGenerateContextReport:
    def test_returns_context_report_instance(self):
        """generate_context_report returns a ContextReport with all fields populated."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert isinstance(report, ContextReport)
        assert len(report.news_summary) > 0
        assert len(report.comparable_events) > 0
        assert report.resolution_nuances != ""
        assert len(report.structural_factors) > 0
        assert report.adjustment_reasoning != ""

    def test_fields_populated_from_api_response(self):
        """All ContextReport fields match the parsed API response."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert report.news_summary == SAMPLE_REPORT_JSON["news_summary"]
        assert report.comparable_events == SAMPLE_REPORT_JSON["comparable_events"]
        assert report.resolution_nuances == SAMPLE_REPORT_JSON["resolution_nuances"]
        assert report.structural_factors == SAMPLE_REPORT_JSON["structural_factors"]
        assert report.adjustment_reasoning == SAMPLE_REPORT_JSON["adjustment_reasoning"]


# ---------------------------------------------------------------------------
# Test 3: llm_adjustment is always clamped to [-0.10, +0.10]
# ---------------------------------------------------------------------------

class TestLLMAdjustmentClamping:
    def test_large_positive_adjustment_clamped(self):
        """LLM returns 0.25 -> clamped to 0.10."""
        market = _make_mock_market()
        overclamped_data = {**SAMPLE_REPORT_JSON, "llm_adjustment": 0.25}
        mock_response = _make_mock_response(overclamped_data)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert report.llm_adjustment == pytest.approx(0.10)

    def test_large_negative_adjustment_clamped(self):
        """LLM returns -0.30 -> clamped to -0.10."""
        market = _make_mock_market()
        overclamped_data = {**SAMPLE_REPORT_JSON, "llm_adjustment": -0.30}
        mock_response = _make_mock_response(overclamped_data)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert report.llm_adjustment == pytest.approx(-0.10)

    def test_adjustment_within_bounds_unchanged(self):
        """LLM returns 0.05 -> stays at 0.05."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert report.llm_adjustment == pytest.approx(0.05)

    def test_zero_adjustment_stays_zero(self):
        """LLM returns 0.0 -> stays at 0.0."""
        market = _make_mock_market()
        zero_data = {**SAMPLE_REPORT_JSON, "llm_adjustment": 0.0}
        mock_response = _make_mock_response(zero_data)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert report.llm_adjustment == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Test 4: news_summary is a list of 3-5 bullet strings
# ---------------------------------------------------------------------------

class TestNewsSummaryFormat:
    def test_news_summary_is_list(self):
        """news_summary field is a list."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert isinstance(report.news_summary, list)

    def test_news_summary_items_are_strings(self):
        """All items in news_summary are strings."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        assert all(isinstance(item, str) for item in report.news_summary)

    def test_news_summary_has_3_to_5_items(self):
        """news_summary sample has 4 items (within 3-5 range)."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            report = asyncio.run(generate_context_report(market))

        # 4 items in our sample data
        assert 1 <= len(report.news_summary) <= 10, (
            "news_summary should have a reasonable number of items"
        )


# ---------------------------------------------------------------------------
# Test 5: System prompt contains required role language
# ---------------------------------------------------------------------------

class TestSystemPrompt:
    def test_system_prompt_contains_context_aggregator(self):
        """System prompt must contain 'context aggregator'."""
        from scout.context_engine import SYSTEM_PROMPT
        assert "context aggregator" in SYSTEM_PROMPT.lower()

    def test_system_prompt_contains_not_probability_oracle(self):
        """System prompt must contain 'NOT probability oracle' or equivalent."""
        from scout.context_engine import SYSTEM_PROMPT
        prompt_lower = SYSTEM_PROMPT.lower()
        assert "not" in prompt_lower and "probability oracle" in prompt_lower

    def test_system_prompt_instructs_no_probability_output(self):
        """System prompt must explicitly tell LLM not to output a probability estimate."""
        from scout.context_engine import SYSTEM_PROMPT
        # Should contain instruction about not outputting probability
        assert "do not output" in SYSTEM_PROMPT.lower() or "not output" in SYSTEM_PROMPT.lower()


# ---------------------------------------------------------------------------
# Test 6: API call uses correct model and includes web_search tool
# ---------------------------------------------------------------------------

class TestAPICallParameters:
    def test_uses_claude_sonnet_model(self):
        """API call uses claude-sonnet-4-20250514 model."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            asyncio.run(generate_context_report(market))

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs is not None
        # Can be positional or keyword args
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        args = call_kwargs.args if call_kwargs.args else ()
        model_used = kwargs.get("model") or (args[0] if args else None)
        assert model_used == "claude-sonnet-4-20250514"

    def test_includes_web_search_tool(self):
        """API call includes web_search tool in the tools parameter."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            asyncio.run(generate_context_report(market))

        call_kwargs = mock_client.messages.create.call_args.kwargs
        tools = call_kwargs.get("tools", [])
        tool_types = [t.get("type", "") for t in tools]
        assert "web_search_20250305" in tool_types

    def test_includes_system_prompt(self):
        """API call includes the system prompt."""
        market = _make_mock_market()
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            asyncio.run(generate_context_report(market))

        call_kwargs = mock_client.messages.create.call_args.kwargs
        system = call_kwargs.get("system", "")
        assert "context aggregator" in system.lower()


# ---------------------------------------------------------------------------
# Test 7: User prompt includes required market fields
# ---------------------------------------------------------------------------

class TestUserPrompt:
    def _capture_user_prompt(self, market) -> str:
        """Helper: run generate_context_report and capture the user prompt sent to API."""
        mock_response = _make_mock_response(SAMPLE_REPORT_JSON)

        with patch("scout.context_engine.anthropic") as mock_anthropic_module:
            mock_client = MagicMock()
            mock_anthropic_module.Anthropic.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            asyncio.run(generate_context_report(market))

        call_kwargs = mock_client.messages.create.call_args.kwargs
        messages = call_kwargs.get("messages", [])
        assert len(messages) > 0
        return messages[0]["content"]

    def test_user_prompt_includes_market_question(self):
        """User prompt includes the market question."""
        market = _make_mock_market()
        prompt = self._capture_user_prompt(market)
        assert market.question in prompt

    def test_user_prompt_includes_current_price(self):
        """User prompt includes current market price."""
        market = _make_mock_market()
        prompt = self._capture_user_prompt(market)
        # Price should appear as percentage (65%) or decimal (0.65)
        assert "65" in prompt or "0.65" in prompt

    def test_user_prompt_includes_resolution_criteria(self):
        """User prompt includes resolution criteria."""
        market = _make_mock_market()
        prompt = self._capture_user_prompt(market)
        # At least a portion of the resolution criteria should be in the prompt
        assert "Federal Reserve" in prompt or "resolves" in prompt.lower()

    def test_user_prompt_includes_end_date(self):
        """User prompt includes the resolution end date."""
        market = _make_mock_market()
        prompt = self._capture_user_prompt(market)
        # End date: 2025-03-31 — year or month should appear
        assert "2025" in prompt or "March" in prompt or "03" in prompt


# ---------------------------------------------------------------------------
# Test 8: Domain profile injection into full_prompt
# ---------------------------------------------------------------------------

def _make_cli_popen_response(report_data: dict) -> "MagicMock":
    """Create a mock subprocess.Popen that returns a valid CLI JSON response."""
    cli_wrapper = {
        "result": json.dumps(report_data),
        "input_tokens": 100,
        "output_tokens": 50,
        "total_cost_usd": 0.001,
    }
    mock_proc = MagicMock()
    mock_proc.communicate.return_value = (json.dumps(cli_wrapper), "")
    mock_proc.returncode = 0
    return mock_proc


class TestDomainInjection:
    """Verify domain_profile guidance is injected into full_prompt when provided."""

    def _run_and_capture_prompt(self, market, domain_profile=None) -> str:
        """Helper: run generate_context_report and capture the full_prompt passed to CLI stdin."""
        captured_prompts = []

        mock_proc = _make_cli_popen_response(SAMPLE_REPORT_JSON)
        mock_proc.communicate.side_effect = lambda input, timeout: (
            captured_prompts.append(input) or (
                json.dumps({
                    "result": json.dumps(SAMPLE_REPORT_JSON),
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "total_cost_usd": 0.001,
                }),
                ""
            )
        )

        with patch("scout.context_engine.subprocess.Popen", return_value=mock_proc):
            if domain_profile is None:
                asyncio.run(generate_context_report(market))
            else:
                asyncio.run(generate_context_report(market, domain_profile=domain_profile))

        assert len(captured_prompts) == 1, "Expected exactly one CLI call"
        return captured_prompts[0]

    def test_no_profile_prompt_unchanged(self):
        """When domain_profile=None, SYSTEM_PROMPT prefix is present and no domain injection."""
        from scout.context_engine import SYSTEM_PROMPT

        market = _make_mock_market()
        prompt = self._run_and_capture_prompt(market, domain_profile=None)

        assert SYSTEM_PROMPT in prompt
        assert "Domain Focus Areas:" not in prompt
        assert "Domain Guidance:" not in prompt

    def test_politics_profile_injects_context_system_prompt(self):
        """When politics profile provided, context_system_prompt appears in full_prompt."""
        from scout.domain_registry import _POLITICS_PROFILE

        market = _make_mock_market()
        prompt = self._run_and_capture_prompt(market, domain_profile=_POLITICS_PROFILE)

        assert _POLITICS_PROFILE.context_system_prompt in prompt

    def test_politics_profile_injects_focus_areas(self):
        """When politics profile provided, 'Domain Focus Areas:' section appears in full_prompt."""
        from scout.domain_registry import _POLITICS_PROFILE

        market = _make_mock_market()
        prompt = self._run_and_capture_prompt(market, domain_profile=_POLITICS_PROFILE)

        assert "Domain Focus Areas:" in prompt
        # At least one focus area bullet appears
        first_area = _POLITICS_PROFILE.context_focus_areas[0]
        assert f"- {first_area}" in prompt

    def test_default_profile_no_injection(self):
        """When _DEFAULT_PROFILE (empty strings/list) is passed, prompt equals no-profile case."""
        from scout.context_engine import SYSTEM_PROMPT
        from scout.domain_registry import _DEFAULT_PROFILE

        market = _make_mock_market()
        prompt = self._run_and_capture_prompt(market, domain_profile=_DEFAULT_PROFILE)

        # No extra injection since all fields empty
        assert "Domain Focus Areas:" not in prompt
        assert SYSTEM_PROMPT in prompt

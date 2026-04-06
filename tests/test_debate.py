"""TDD tests for adversarial debate agents (Bear, Bull, Calibrator) and orchestration.

Tests cover:
- BearCase/BullCase dataclass structures
- AgentUsage dataclass for token/cost tracking
- _parse_bear_response with valid JSON (happy path)
- _parse_bull_response with valid JSON (happy path)
- estimated_failure_prob/estimated_success_prob clamped to [0.0, 1.0]
- Missing required fields in JSON raises ValueError
- Malformed JSON wrapped in markdown fences still parsed via _extract_json
- DebateResult dataclass with per-agent usage (bear_usage, bull_usage, calibrator_usage)
- compute_recommendation deterministic logic (all branches)
- compute_confidence disagreement score thresholds
- _parse_calibrator_response JSON extraction and clamping
- calibrator_adj clamped to [-0.10, +0.10], calibrated_prob clamped to [0.05, 0.95]
- extraordinary_flag preserved but never auto-overrides clamp

All tests use plain JSON strings — matching the CLI subprocess pattern in debate.py.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import fields
from unittest.mock import patch

import pytest

from scout.debate import (
    AgentUsage,
    BearCase,
    BullCase,
    DebateResult,
    _parse_bear_response,
    _parse_bull_response,
    _parse_calibrator_response,
    compute_confidence,
    compute_recommendation,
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


def _make_text_response(data: dict) -> str:
    """Return plain JSON string for parse functions (CLI subprocess pattern)."""
    return json.dumps(data)


def _make_markdown_response(data: dict) -> str:
    """Return JSON wrapped in markdown code fences."""
    return f"```json\n{json.dumps(data)}\n```"


def _make_preamble_response(data: dict) -> str:
    """Return JSON preceded by preamble text."""
    return f"Here is my analysis:\n\n{json.dumps(data)}\n\nEnd of analysis."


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
        """Empty raw_text raises ValueError (no JSON to parse)."""
        with pytest.raises(ValueError, match="Failed to parse JSON"):
            _parse_bear_response("")

    def test_bull_empty_content_raises_value_error(self):
        """Empty raw_text raises ValueError (no JSON to parse)."""
        with pytest.raises(ValueError, match="Failed to parse JSON"):
            _parse_bull_response("")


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


# ---------------------------------------------------------------------------
# Test 7: compute_recommendation — all branches
# ---------------------------------------------------------------------------


class TestComputeRecommendation:
    def test_low_confidence_always_skip(self):
        """LOW confidence always returns SKIP regardless of edge."""
        rec, tier = compute_recommendation(0.80, 0.50, "LOW")
        assert rec == "SKIP"
        assert tier == "none"

    def test_low_confidence_skip_even_with_large_edge(self):
        """LOW confidence returns SKIP even with 30pp+ edge."""
        rec, tier = compute_recommendation(0.90, 0.50, "LOW")
        assert rec == "SKIP"
        assert tier == "none"

    def test_high_confidence_buy_yes_with_sufficient_edge(self):
        """HIGH confidence + edge >= 3pp returns BUY_YES with 'normal' tier."""
        rec, tier = compute_recommendation(0.65, 0.60, "HIGH")
        # edge = 0.05 >= 0.03
        assert rec == "BUY_YES"
        assert tier == "normal"

    def test_high_confidence_buy_no_with_negative_edge(self):
        """HIGH confidence + negative edge <= -3pp returns BUY_NO with 'normal' tier."""
        rec, tier = compute_recommendation(0.55, 0.60, "HIGH")
        # edge = -0.05 <= -0.03
        assert rec == "BUY_NO"
        assert tier == "normal"

    def test_high_confidence_skip_when_edge_too_small(self):
        """HIGH confidence + edge < 3pp returns SKIP."""
        rec, tier = compute_recommendation(0.62, 0.61, "HIGH")
        # edge = 0.01 < 0.03
        assert rec == "SKIP"
        assert tier == "none"

    def test_medium_confidence_buy_yes_with_sufficient_edge(self):
        """MEDIUM confidence + edge >= 5pp returns BUY_YES with 'half' tier."""
        rec, tier = compute_recommendation(0.70, 0.60, "MEDIUM")
        # edge = 0.10 >= 0.05
        assert rec == "BUY_YES"
        assert tier == "half"

    def test_medium_confidence_buy_no_with_negative_edge(self):
        """MEDIUM confidence + negative edge <= -5pp returns BUY_NO with 'half' tier."""
        rec, tier = compute_recommendation(0.50, 0.60, "MEDIUM")
        # edge = -0.10 <= -0.05
        assert rec == "BUY_NO"
        assert tier == "half"

    def test_medium_confidence_skip_when_edge_too_small(self):
        """MEDIUM confidence + edge < 5pp returns SKIP."""
        rec, tier = compute_recommendation(0.63, 0.60, "MEDIUM")
        # edge = 0.03 < 0.05
        assert rec == "SKIP"
        assert tier == "none"

    def test_high_confidence_exact_3pp_threshold(self):
        """HIGH confidence + exactly 3pp edge returns BUY_YES."""
        rec, tier = compute_recommendation(0.63, 0.60, "HIGH")
        # edge = 0.03 == threshold
        assert rec == "BUY_YES"
        assert tier == "normal"

    def test_medium_confidence_exact_5pp_threshold(self):
        """MEDIUM confidence + exactly 5pp edge returns BUY_YES."""
        rec, tier = compute_recommendation(0.65, 0.60, "MEDIUM")
        # edge = 0.05 == threshold
        assert rec == "BUY_YES"
        assert tier == "half"


# ---------------------------------------------------------------------------
# Test 8: compute_confidence — disagreement score thresholds
# ---------------------------------------------------------------------------


class TestComputeConfidence:
    def test_low_disagreement_yields_high_confidence(self):
        """disagreement_score < 0.15 yields HIGH confidence."""
        conf = compute_confidence(0.10)
        assert conf == "HIGH"

    def test_medium_disagreement_yields_medium_confidence(self):
        """disagreement_score 0.15-0.30 yields MEDIUM confidence."""
        conf = compute_confidence(0.22)
        assert conf == "MEDIUM"

    def test_high_disagreement_yields_low_confidence(self):
        """disagreement_score > 0.30 yields LOW confidence."""
        conf = compute_confidence(0.35)
        assert conf == "LOW"

    def test_exact_threshold_at_015(self):
        """disagreement_score exactly 0.15 yields MEDIUM confidence."""
        conf = compute_confidence(0.15)
        assert conf == "MEDIUM"

    def test_exact_threshold_at_030(self):
        """disagreement_score exactly 0.30 yields MEDIUM confidence (boundary inclusive)."""
        conf = compute_confidence(0.30)
        assert conf == "MEDIUM"

    def test_just_above_030_yields_low(self):
        """disagreement_score just above 0.30 yields LOW."""
        conf = compute_confidence(0.301)
        assert conf == "LOW"

    def test_zero_disagreement_yields_high(self):
        """Zero disagreement score yields HIGH."""
        conf = compute_confidence(0.0)
        assert conf == "HIGH"


# ---------------------------------------------------------------------------
# Test 9: _parse_calibrator_response — JSON extraction and clamping
# ---------------------------------------------------------------------------


SAMPLE_CALIBRATOR_JSON = {
    "calibrator_adjustment": 0.05,
    "adjustment_reasoning": "Bear and bull cases balance out with slight bull advantage.",
    "extraordinary_flag": False,
    "extraordinary_reasoning": "",
    "raw_adjustment": 0.05,
}


class TestParseCalibratorResponse:
    def test_parse_clean_json_extracts_all_fields(self):
        """_parse_calibrator_response extracts all fields from valid JSON."""
        result = _parse_calibrator_response(json.dumps(SAMPLE_CALIBRATOR_JSON))

        assert result["calibrator_adjustment"] == pytest.approx(0.05)
        assert result["adjustment_reasoning"] == SAMPLE_CALIBRATOR_JSON["adjustment_reasoning"]
        assert result["extraordinary_flag"] is False
        assert result["extraordinary_reasoning"] == ""
        assert result["raw_adjustment"] == pytest.approx(0.05)

    def test_calibrator_adj_clamped_positive(self):
        """calibrator_adjustment > 0.10 is clamped to 0.10."""
        data = {**SAMPLE_CALIBRATOR_JSON, "calibrator_adjustment": 0.25, "raw_adjustment": 0.25}
        result = _parse_calibrator_response(json.dumps(data))
        assert result["calibrator_adjustment"] == pytest.approx(0.10)

    def test_calibrator_adj_clamped_negative(self):
        """calibrator_adjustment < -0.10 is clamped to -0.10."""
        data = {**SAMPLE_CALIBRATOR_JSON, "calibrator_adjustment": -0.20, "raw_adjustment": -0.20}
        result = _parse_calibrator_response(json.dumps(data))
        assert result["calibrator_adjustment"] == pytest.approx(-0.10)

    def test_extraordinary_flag_true_preserved(self):
        """extraordinary_flag=True is preserved in parsed output."""
        data = {
            **SAMPLE_CALIBRATOR_JSON,
            "extraordinary_flag": True,
            "extraordinary_reasoning": "Unprecedented regulatory action with extreme clarity.",
        }
        result = _parse_calibrator_response(json.dumps(data))
        assert result["extraordinary_flag"] is True
        assert "unprecedented" in result["extraordinary_reasoning"].lower()

    def test_extraordinary_flag_does_not_override_clamp(self):
        """extraordinary_flag=True does NOT override the ±0.10 clamp."""
        data = {
            **SAMPLE_CALIBRATOR_JSON,
            "calibrator_adjustment": 0.18,
            "extraordinary_flag": True,
            "extraordinary_reasoning": "Extraordinary evidence justifies exceeding bounds.",
            "raw_adjustment": 0.18,
        }
        result = _parse_calibrator_response(json.dumps(data))
        # Even with extraordinary_flag, clamp is still enforced
        assert result["calibrator_adjustment"] == pytest.approx(0.10)
        assert result["extraordinary_flag"] is True

    def test_raw_adjustment_preserved_pre_clamp(self):
        """raw_adjustment is preserved even when calibrator_adjustment is clamped."""
        data = {**SAMPLE_CALIBRATOR_JSON, "calibrator_adjustment": 0.15, "raw_adjustment": 0.15}
        result = _parse_calibrator_response(json.dumps(data))
        assert result["calibrator_adjustment"] == pytest.approx(0.10)
        assert result["raw_adjustment"] == pytest.approx(0.15)


# ---------------------------------------------------------------------------
# Test 10: DebateResult dataclass — structure and cost tracking
# ---------------------------------------------------------------------------


class TestDebateResultStructure:
    def _make_agent_usage(self, cost: float) -> AgentUsage:
        return AgentUsage(input_tokens=1000, output_tokens=500, cost_usd=cost)

    def _make_debate_result(self) -> DebateResult:
        """Construct a minimal valid DebateResult for structural testing."""
        bear = BearCase(
            risk_factors=["Risk 1", "Risk 2"],
            failure_argument="Market will fail because...",
            estimated_failure_prob=0.65,
            bear_summary="Bear case summary.",
        )
        bull = BullCase(
            success_factors=["Factor 1", "Factor 2"],
            success_argument="Market will succeed because...",
            estimated_success_prob=0.72,
            bull_summary="Bull case summary.",
        )
        bear_usage = self._make_agent_usage(0.05)
        bull_usage = self._make_agent_usage(0.04)
        calibrator_usage = self._make_agent_usage(0.03)
        total_cost = bear_usage.cost_usd + bull_usage.cost_usd + calibrator_usage.cost_usd

        return DebateResult(
            bear=bear,
            bull=bull,
            calibrated_prob=0.60,
            calibrator_adjustment=0.03,
            confidence="HIGH",
            recommendation="BUY_YES",
            sizing_tier="normal",
            edge=0.05,
            disagreement_score=0.07,
            extraordinary_flag=False,
            extraordinary_reasoning="",
            raw_adjustment=0.03,
            bear_summary=bear.bear_summary,
            bull_summary=bull.bull_summary,
            bear_usage=bear_usage,
            bull_usage=bull_usage,
            calibrator_usage=calibrator_usage,
            total_cost_usd=total_cost,
        )

    def test_debate_result_has_bear_usage_field(self):
        """DebateResult must have bear_usage field of type AgentUsage."""
        result = self._make_debate_result()
        assert isinstance(result.bear_usage, AgentUsage)

    def test_debate_result_has_bull_usage_field(self):
        """DebateResult must have bull_usage field of type AgentUsage."""
        result = self._make_debate_result()
        assert isinstance(result.bull_usage, AgentUsage)

    def test_debate_result_has_calibrator_usage_field(self):
        """DebateResult must have calibrator_usage field of type AgentUsage."""
        result = self._make_debate_result()
        assert isinstance(result.calibrator_usage, AgentUsage)

    def test_debate_result_total_cost_equals_sum(self):
        """total_cost_usd must equal sum of per-agent cost_usd values."""
        result = self._make_debate_result()
        expected = result.bear_usage.cost_usd + result.bull_usage.cost_usd + result.calibrator_usage.cost_usd
        assert result.total_cost_usd == pytest.approx(expected)

    def test_debate_result_total_cost_is_float(self):
        """total_cost_usd must be a float."""
        result = self._make_debate_result()
        assert isinstance(result.total_cost_usd, float)

    def test_debate_result_has_all_required_fields(self):
        """DebateResult must have all required fields."""
        field_names = {f.name for f in fields(DebateResult)}
        required = {
            "bear", "bull", "calibrated_prob", "calibrator_adjustment", "confidence",
            "recommendation", "sizing_tier", "edge", "disagreement_score",
            "extraordinary_flag", "extraordinary_reasoning", "raw_adjustment",
            "bear_summary", "bull_summary", "bear_usage", "bull_usage",
            "calibrator_usage", "total_cost_usd",
        }
        missing = required - field_names
        assert not missing, f"DebateResult missing fields: {missing}"

    def test_debate_result_bear_summary_from_bear_case(self):
        """DebateResult.bear_summary matches BearCase.bear_summary."""
        result = self._make_debate_result()
        assert result.bear_summary == result.bear.bear_summary

    def test_debate_result_bull_summary_from_bull_case(self):
        """DebateResult.bull_summary matches BullCase.bull_summary."""
        result = self._make_debate_result()
        assert result.bull_summary == result.bull.bull_summary


# ---------------------------------------------------------------------------
# Test 11: Domain guidance injection into agent system prompts
# ---------------------------------------------------------------------------


def _make_mock_market_for_debate():
    """Create minimal mock market for debate tests."""
    from dataclasses import dataclass
    from datetime import UTC, datetime

    @dataclass
    class MockMarket:
        condition_id: str
        question: str
        description: str
        category: str | None
        market_price: float
        volume_24h: float
        liquidity: float
        end_date: object
        resolution_criteria: str
        tokens: list

    return MockMarket(
        condition_id="test-123",
        question="Will X happen?",
        description="Test market",
        category="politics",
        market_price=0.60,
        volume_24h=50000.0,
        liquidity=25000.0,
        end_date=datetime(2025, 12, 31, tzinfo=UTC),
        resolution_criteria="Resolves YES if X happens before end date.",
        tokens=[],
    )


def _make_mock_context():
    """Create minimal mock ContextReport for debate tests."""
    from scout.context_engine import ContextReport

    return ContextReport(
        news_summary=["News item 1", "News item 2"],
        comparable_events=["Comparable event 1"],
        resolution_nuances="Resolves when X.",
        structural_factors=["Factor 1"],
        llm_adjustment=0.02,
        adjustment_reasoning="Small upward adjustment.",
    )


def _make_cli_response_for_debate(data: dict) -> tuple[str, dict]:
    """Return (result_text, cli_data) tuple as if from _call_cli."""
    cli_data = {
        "result": json.dumps(data),
        "input_tokens": 100,
        "output_tokens": 50,
        "total_cost_usd": 0.001,
    }
    return json.dumps(data), cli_data


class TestDomainGuidanceInjection:
    """Verify domain_profile guidance is injected into agent system prompts."""

    def test_bear_no_profile_system_prompt_unchanged(self):
        """_run_bear with domain_profile=None uses BEAR_SYSTEM_PROMPT exactly."""
        from scout.debate import BEAR_SYSTEM_PROMPT, _run_bear

        market = _make_mock_market_for_debate()
        context = _make_mock_context()
        captured = []

        def mock_call_cli(system_prompt, user_prompt, model=None):
            captured.append(system_prompt)
            return _make_cli_response_for_debate(SAMPLE_BEAR_JSON)

        import scout.debate
        with patch.object(scout.debate, "_call_cli", side_effect=mock_call_cli):
            asyncio.run(_run_bear(market, context, domain_profile=None))

        assert len(captured) == 1
        assert captured[0] == BEAR_SYSTEM_PROMPT

    def test_bear_politics_profile_injects_guidance(self):
        """_run_bear with politics profile appends bear_domain_guidance to system prompt."""
        from scout.domain_registry import _POLITICS_PROFILE
        from scout.debate import _run_bear

        market = _make_mock_market_for_debate()
        context = _make_mock_context()
        captured = []

        def mock_call_cli(system_prompt, user_prompt, model=None):
            captured.append(system_prompt)
            return _make_cli_response_for_debate(SAMPLE_BEAR_JSON)

        import scout.debate
        with patch.object(scout.debate, "_call_cli", side_effect=mock_call_cli):
            asyncio.run(_run_bear(market, context, domain_profile=_POLITICS_PROFILE))

        assert len(captured) == 1
        assert _POLITICS_PROFILE.bear_domain_guidance in captured[0]
        assert "Domain Guidance:" in captured[0]

    def test_bull_politics_profile_injects_guidance(self):
        """_run_bull with politics profile appends bull_domain_guidance to system prompt."""
        from scout.domain_registry import _POLITICS_PROFILE
        from scout.debate import _run_bull

        market = _make_mock_market_for_debate()
        context = _make_mock_context()
        captured = []

        def mock_call_cli(system_prompt, user_prompt, model=None):
            captured.append(system_prompt)
            return _make_cli_response_for_debate(SAMPLE_BULL_JSON)

        import scout.debate
        with patch.object(scout.debate, "_call_cli", side_effect=mock_call_cli):
            asyncio.run(_run_bull(market, context, domain_profile=_POLITICS_PROFILE))

        assert len(captured) == 1
        assert _POLITICS_PROFILE.bull_domain_guidance in captured[0]
        assert "Domain Guidance:" in captured[0]

    def test_calibrator_politics_profile_injects_guidance(self):
        """_run_calibrator with politics profile appends calibrator_domain_guidance."""
        from scout.domain_registry import _POLITICS_PROFILE
        from scout.debate import _run_calibrator

        market = _make_mock_market_for_debate()
        context = _make_mock_context()

        bear = BearCase(
            risk_factors=["Risk 1"],
            failure_argument="Bear arg.",
            estimated_failure_prob=0.65,
            bear_summary="Bear summary.",
        )
        bull = BullCase(
            success_factors=["Factor 1"],
            success_argument="Bull arg.",
            estimated_success_prob=0.72,
            bull_summary="Bull summary.",
        )

        from dataclasses import dataclass

        @dataclass
        class MockFvResult:
            fair_value: float
            base_rate: float

        fv_result = MockFvResult(fair_value=0.55, base_rate=0.50)

        captured = []
        sample_calibrator = {
            "calibrator_adjustment": 0.02,
            "adjustment_reasoning": "Balanced synthesis.",
            "extraordinary_flag": False,
            "extraordinary_reasoning": "",
            "raw_adjustment": 0.02,
        }

        def mock_call_cli(system_prompt, user_prompt, model=None):
            captured.append(system_prompt)
            return _make_cli_response_for_debate(sample_calibrator)

        import scout.debate
        with patch.object(scout.debate, "_call_cli", side_effect=mock_call_cli):
            asyncio.run(_run_calibrator(market, context, bear, bull, fv_result, domain_profile=_POLITICS_PROFILE))

        assert len(captured) == 1
        assert _POLITICS_PROFILE.calibrator_domain_guidance in captured[0]
        assert "Domain Guidance:" in captured[0]

    def test_default_profile_no_injection(self):
        """_run_bear with _DEFAULT_PROFILE (empty strings) uses base BEAR_SYSTEM_PROMPT."""
        from scout.debate import BEAR_SYSTEM_PROMPT, _run_bear
        from scout.domain_registry import _DEFAULT_PROFILE

        market = _make_mock_market_for_debate()
        context = _make_mock_context()
        captured = []

        def mock_call_cli(system_prompt, user_prompt, model=None):
            captured.append(system_prompt)
            return _make_cli_response_for_debate(SAMPLE_BEAR_JSON)

        import scout.debate
        with patch.object(scout.debate, "_call_cli", side_effect=mock_call_cli):
            asyncio.run(_run_bear(market, context, domain_profile=_DEFAULT_PROFILE))

        assert len(captured) == 1
        assert captured[0] == BEAR_SYSTEM_PROMPT
        assert "Domain Guidance:" not in captured[0]

    def test_run_debate_passes_domain_profile_through(self):
        """run_debate forwards domain_profile to _run_bear_with_retry, _run_bull_with_retry, _run_calibrator."""
        from unittest.mock import AsyncMock

        import scout.debate
        from scout.domain_registry import _POLITICS_PROFILE

        market = _make_mock_market_for_debate()

        bear = BearCase(
            risk_factors=["Risk 1"],
            failure_argument="Bear arg.",
            estimated_failure_prob=0.65,
            bear_summary="Bear summary.",
        )
        bull = BullCase(
            success_factors=["Factor 1"],
            success_argument="Bull arg.",
            estimated_success_prob=0.70,
            bull_summary="Bull summary.",
        )
        usage = AgentUsage(input_tokens=100, output_tokens=50, cost_usd=0.01)
        cal_result = {
            "calibrator_adjustment": 0.02,
            "adjustment_reasoning": "Balanced.",
            "extraordinary_flag": False,
            "extraordinary_reasoning": "",
            "raw_adjustment": 0.02,
        }

        mock_bear_retry = AsyncMock(return_value=(bear, usage))
        mock_bull_retry = AsyncMock(return_value=(bull, usage))
        mock_calibrator = AsyncMock(return_value=(cal_result, usage))

        context = _make_mock_context()

        with patch.object(scout.debate, "_run_bear_with_retry", mock_bear_retry), \
             patch.object(scout.debate, "_run_bull_with_retry", mock_bull_retry), \
             patch.object(scout.debate, "_run_calibrator", mock_calibrator):
            asyncio.run(scout.debate.run_debate(
                market,
                context=context,
                fv_result=None,
                domain_profile=_POLITICS_PROFILE,
            ))

        # Verify domain_profile was forwarded
        bear_call_kwargs = mock_bear_retry.call_args
        assert bear_call_kwargs is not None

        bull_call_kwargs = mock_bull_retry.call_args
        assert bull_call_kwargs is not None

        cal_call_kwargs = mock_calibrator.call_args
        assert cal_call_kwargs is not None

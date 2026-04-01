"""Pydantic models for Polymarket API response data."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


class Token(BaseModel):
    """A single outcome token within a market."""

    token_id: str
    outcome: str
    price: float


class Market(BaseModel):
    """A Polymarket prediction market from the Gamma API.

    The Gamma API returns camelCase fields (conditionId, endDate, etc.)
    and encodes tokens as separate JSON-string fields (clobTokenIds,
    outcomes, outcomePrices).  Field aliases and a model validator
    handle the translation so downstream code uses snake_case + typed
    Token objects.
    """

    condition_id: str = Field(alias="conditionId")
    question: str
    description: str = ""
    category: str | None = None
    volume_24h: float = Field(alias="volume24hr", default=0.0)
    liquidity: float = Field(alias="liquidityNum", default=0.0)
    end_date: datetime | None = Field(alias="endDate", default=None)
    tokens: list[Token] = Field(default_factory=list)
    active: bool = True
    slug: str | None = None
    winning_outcome: str | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="before")
    @classmethod
    def _parse_gamma_tokens(cls, data: Any) -> Any:
        """Build Token list from Gamma API's separate string fields."""
        if not isinstance(data, dict):
            return data

        # Already has parsed tokens (e.g. from tests) — skip
        if "tokens" in data and data["tokens"]:
            return data

        clob_ids_raw = data.get("clobTokenIds", "[]")
        outcomes_raw = data.get("outcomes", "[]")
        prices_raw = data.get("outcomePrices", "[]")

        try:
            clob_ids = json.loads(clob_ids_raw) if isinstance(clob_ids_raw, str) else clob_ids_raw
            outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
            prices = json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw
        except (json.JSONDecodeError, TypeError):
            return data

        tokens = []
        for i in range(min(len(clob_ids), len(outcomes), len(prices))):
            try:
                price = float(prices[i])
            except (ValueError, TypeError):
                price = 0.0
            tokens.append({
                "token_id": str(clob_ids[i]),
                "outcome": str(outcomes[i]),
                "price": price,
            })

        data["tokens"] = tokens
        return data


class TokenPrice(BaseModel):
    """Price data for a single token from the CLOB API."""

    token_id: str
    price: float
    midpoint: float | None = None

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

        # Extract category from events[0].tags when top-level category is absent.
        # The Gamma /events endpoint returns events with tags (list of dicts with
        # label/slug keys). The /markets endpoint returns embedded events WITHOUT
        # tags, so this path only fires when the caller uses the events endpoint.
        if not data.get("category"):
            events = data.get("events", [])
            if events and isinstance(events, list):
                event = events[0]
                if isinstance(event, dict):
                    tags = event.get("tags")
                    if tags and isinstance(tags, list):
                        # Use the slug of the first available tag as the category.
                        # Slugs are stable identifiers that match FilterConfig.allowed_categories.
                        for tag in tags:
                            if isinstance(tag, dict):
                                slug = tag.get("slug", "")
                                if slug:
                                    data["category"] = slug
                                    break
                            elif isinstance(tag, str) and tag:
                                data["category"] = tag
                                break

        return data


class TokenPrice(BaseModel):
    """Price data for a single token from the CLOB API."""

    token_id: str
    price: float
    midpoint: float | None = None

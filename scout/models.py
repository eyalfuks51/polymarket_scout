"""Pydantic models for Polymarket API response data."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class Token(BaseModel):
    """A single outcome token within a market."""

    token_id: str
    outcome: str
    price: float


class Market(BaseModel):
    """A Polymarket prediction market from the Gamma API."""

    condition_id: str
    question: str
    description: str
    category: str | None = None
    volume_24h: float = Field(alias="volume_24h", default=0.0)
    liquidity: float = 0.0
    end_date: datetime
    tokens: list[Token] = Field(default_factory=list)
    active: bool = True
    slug: str | None = None
    winning_outcome: str | None = None

    model_config = {"populate_by_name": True}


class TokenPrice(BaseModel):
    """Price data for a single token from the CLOB API."""

    token_id: str
    price: float
    midpoint: float | None = None

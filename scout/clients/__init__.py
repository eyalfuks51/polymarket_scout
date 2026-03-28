"""API clients for Polymarket (Gamma and CLOB)."""

from scout.clients.clob import ClobClient
from scout.clients.gamma import GammaClient

gamma = GammaClient()
clob = ClobClient()

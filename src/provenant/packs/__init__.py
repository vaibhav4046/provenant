"""Policy packs (POL-007 and up). The core pack (POL-001..006) lives in governance.py with the engine."""

from __future__ import annotations

from . import ai_output, conduct, data_protection, enterprise_risk, risk_data, sanctions_aml, vendors
from .base import Pack

PACKS: tuple[Pack, ...] = (
    sanctions_aml.PACK,
    vendors.THIRD_PARTY,
    ai_output.MODEL_RISK,
    data_protection.PACK,
    conduct.MARKET_CONDUCT,
    vendors.ICT_RESILIENCE,
    risk_data.PACK,
    ai_output.AI_TRANSPARENCY,
    conduct.INTERNAL_CONTROL,
    conduct.UK_SMCR,
    *enterprise_risk.ENTERPRISE_PACKS,
)

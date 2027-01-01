"""Subscription plans & per-user quota architecture (FREE vs PRO, no payment collection yet)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class PlanLimits:
    code: str
    name: str
    max_contacts: int
    daily_email_limit: int
    max_resumes: int
    max_templates: int
    advanced_analytics: bool
    ai_generation_daily: int
    price_label: str


PLANS: Dict[str, PlanLimits] = {
    "free": PlanLimits(
        code="free",
        name="Free",
        max_contacts=50,
        daily_email_limit=20,
        max_resumes=3,
        max_templates=3,
        advanced_analytics=False,
        ai_generation_daily=10,
        price_label="$0 / month",
    ),
    "pro": PlanLimits(
        code="pro",
        name="Pro",
        max_contacts=5000,
        daily_email_limit=250,
        max_resumes=50,
        max_templates=50,
        advanced_analytics=True,
        ai_generation_daily=200,
        price_label="Coming Soon",
    ),
    "owner": PlanLimits(
        code="owner",
        name="Owner (Unlimited)",
        max_contacts=999999,
        daily_email_limit=999999,
        max_resumes=999999,
        max_templates=999999,
        advanced_analytics=True,
        ai_generation_daily=999999,
        price_label="Unlimited",
    ),
}


def get_plan(plan_code: str | None) -> PlanLimits:
    return PLANS.get((plan_code or "free").lower(), PLANS["free"])

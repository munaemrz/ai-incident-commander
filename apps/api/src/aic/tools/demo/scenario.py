"""The demo incident: a deterministic, seeded dataset the demo providers
serve. See section 8 of the project brief — a checkout-service deployment
that shrinks its DB connection pool, which exhausts under load and drives up
latency and errors.

Critically: nothing here says "the root cause is the connection pool
change" anywhere an agent can read it directly. What's encoded is only the
*mechanism* — a deployment at a point in time, and metrics/logs/traces that
happen to correlate with it — exactly like a real incident. Root-cause
correlation is Phase 3's job (the Root Cause agent), not this module's.

Everything is a deterministic function of `anchor` (nominally "now") so the
demo looks fresh whenever it's run, while tests pin `anchor` for
reproducibility.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from aic.tools.providers.base import DeploymentEvent

API_GATEWAY = "api-gateway"
CHECKOUT_SERVICE = "checkout-service"
INVENTORY_SERVICE = "inventory-service"
PAYMENT_SERVICE = "payment-service"
POSTGRES = "postgres"

ALL_SERVICES = (API_GATEWAY, CHECKOUT_SERVICE, INVENTORY_SERVICE, PAYMENT_SERVICE, POSTGRES)

# How long before `anchor` the deployment happened, and how many minutes it
# takes the connection-pool exhaustion to fully saturate afterwards.
DEPLOYMENT_OFFSET_MINUTES = 8.0
RAMP_DURATION_MINUTES = 2.0

DEPLOYED_VERSION = "v2026.08.23-42"
DEPLOYED_BY = "deploy-bot"
CHANGE_SUMMARY = "reduce db_pool_size from 50 to 5 (cost optimization)"


@dataclass(frozen=True)
class DemoScenario:
    anchor: datetime

    @property
    def deployment_time(self) -> datetime:
        return self.anchor - timedelta(minutes=DEPLOYMENT_OFFSET_MINUTES)

    def phase(self, at: datetime) -> float:
        """0.0 strictly before the deployment; ramps linearly to 1.0 over
        `RAMP_DURATION_MINUTES` after it, then holds at 1.0 (pool stays
        exhausted — nothing in this demo self-heals)."""
        if at < self.deployment_time:
            return 0.0
        elapsed_min = (at - self.deployment_time).total_seconds() / 60
        return min(elapsed_min / RAMP_DURATION_MINUTES, 1.0)

    @staticmethod
    def _jitter(at: datetime, amplitude: float) -> float:
        """Small deterministic wobble so series aren't suspiciously flat —
        a function of the timestamp, not randomness, so tests are exact."""
        return amplitude * math.sin(at.timestamp() / 17.0)


@dataclass(frozen=True)
class MetricProfile:
    """One metric's baseline and post-incident behavior for one service."""

    unit: str
    baseline: float
    incident_peak: float
    jitter_amplitude: float = 0.0

    def value_at(self, scenario: DemoScenario, at: datetime) -> float:
        phase = scenario.phase(at)
        value = self.baseline + phase * (self.incident_peak - self.baseline)
        return max(0.0, value + scenario._jitter(at, self.jitter_amplitude))


# metric_name -> service -> profile. Only checkout-service (the deployed
# service) and api-gateway (its direct caller) move; inventory-service and
# payment-service stay flat — they're topology neighbors of checkout-service,
# not participants in the fault, and an investigation that blames them
# should score poorly under evals.
METRIC_PROFILES: dict[str, dict[str, MetricProfile]] = {
    "http_request_duration_p99_ms": {
        CHECKOUT_SERVICE: MetricProfile(
            unit="ms", baseline=80, incident_peak=1400, jitter_amplitude=15
        ),
        API_GATEWAY: MetricProfile(unit="ms", baseline=45, incident_peak=350, jitter_amplitude=8),
        INVENTORY_SERVICE: MetricProfile(
            unit="ms", baseline=35, incident_peak=35, jitter_amplitude=5
        ),
        PAYMENT_SERVICE: MetricProfile(
            unit="ms", baseline=60, incident_peak=60, jitter_amplitude=5
        ),
    },
    "http_error_rate_pct": {
        CHECKOUT_SERVICE: MetricProfile(
            unit="pct", baseline=0.2, incident_peak=8.0, jitter_amplitude=0.3
        ),
        API_GATEWAY: MetricProfile(
            unit="pct", baseline=0.1, incident_peak=2.5, jitter_amplitude=0.2
        ),
        INVENTORY_SERVICE: MetricProfile(
            unit="pct", baseline=0.1, incident_peak=0.1, jitter_amplitude=0.05
        ),
        PAYMENT_SERVICE: MetricProfile(
            unit="pct", baseline=0.1, incident_peak=0.1, jitter_amplitude=0.05
        ),
    },
    "db_connection_pool_active": {
        CHECKOUT_SERVICE: MetricProfile(
            unit="connections", baseline=3, incident_peak=5, jitter_amplitude=0.2
        ),
    },
    "db_connection_pool_wait_ms": {
        CHECKOUT_SERVICE: MetricProfile(
            unit="ms", baseline=4, incident_peak=520, jitter_amplitude=20
        ),
    },
}


def deployment_events(scenario: DemoScenario) -> list[DeploymentEvent]:
    return [
        DeploymentEvent(
            service=CHECKOUT_SERVICE,
            version=DEPLOYED_VERSION,
            deployed_at=scenario.deployment_time,
            deployed_by=DEPLOYED_BY,
            change_summary=CHANGE_SUMMARY,
        )
    ]


def topology_edges() -> list[tuple[str, str]]:
    return [
        (API_GATEWAY, CHECKOUT_SERVICE),
        (CHECKOUT_SERVICE, INVENTORY_SERVICE),
        (CHECKOUT_SERVICE, PAYMENT_SERVICE),
        (CHECKOUT_SERVICE, POSTGRES),
    ]


@dataclass(frozen=True)
class LogTemplate:
    minutes_before_anchor: float
    service: str
    level: str
    message: str
    attributes: dict[str, object] = field(default_factory=dict)


def log_entries(scenario: DemoScenario) -> list[LogTemplate]:
    """Fixed set of log lines at specific offsets — before the deployment,
    ordinary traffic; after it, connection-pool errors on checkout-service
    and upstream-timeout warnings on api-gateway, both increasing in
    frequency as `phase` climbs."""
    entries = [
        LogTemplate(
            DEPLOYMENT_OFFSET_MINUTES + 3,
            CHECKOUT_SERVICE,
            "info",
            "checkout request completed",
            {"status_code": 200, "duration_ms": 82},
        ),
        LogTemplate(
            DEPLOYMENT_OFFSET_MINUTES + 1,
            CHECKOUT_SERVICE,
            "info",
            "checkout request completed",
            {"status_code": 200, "duration_ms": 78},
        ),
    ]
    # Post-deployment errors, increasingly frequent as the pool saturates.
    for minutes_ago in (5.5, 4.5, 3.5, 2.5, 1.5, 0.5):
        entries.append(
            LogTemplate(
                minutes_ago,
                CHECKOUT_SERVICE,
                "error",
                "QueuePool limit of size 5 overflow 0 reached, connection timed out",
                {"pool_size": 5, "timeout_s": 30},
            )
        )
        entries.append(
            LogTemplate(
                minutes_ago - 0.1,
                API_GATEWAY,
                "warning",
                "upstream timeout calling checkout-service",
                {"status_code": 504, "upstream": CHECKOUT_SERVICE},
            )
        )
    return entries


RUNBOOK_CONTENT = """\
# Checkout Service: Elevated Latency / Errors

Symptoms: rising p99 latency and/or error rate on checkout-service, often
with upstream timeout warnings on api-gateway.

Checklist:
1. Check for a recent deployment to checkout-service or its direct
   dependencies — a config change (timeouts, connection pool sizing,
   retries) is a common trigger.
2. Check `db_connection_pool_active` and `db_connection_pool_wait_ms` for
   checkout-service — a pool near its configured size with rising wait
   time indicates saturation, not necessarily a slow query.
3. Check whether inventory-service or payment-service (checkout's direct
   dependencies) show their own latency/error increase — if they're clean,
   the fault is local to checkout-service or its DB connection, not a
   downstream dependency.
4. If a recent deployment correlates with onset, consider rollback before
   further root-cause analysis — mitigate first, investigate in parallel.
"""

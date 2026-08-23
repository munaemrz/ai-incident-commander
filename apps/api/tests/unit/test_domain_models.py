"""Tests for the domain-model invariants the rest of the system relies on —
particularly the ones enforcing "evidence before conclusions" (section 6/21
of the project brief: hallucinated root causes must be structurally
impossible to represent, not just discouraged by prompting."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from aic.core.enums import EvidenceSourceType
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis


def _make_evidence(**overrides: object) -> Evidence:
    defaults: dict[str, object] = dict(
        incident_id=uuid4(),
        source_type=EvidenceSourceType.METRIC,
        source_name="prometheus",
        timestamp=datetime.now(UTC),
        summary="DB p99 latency rose from 80ms to 1.4s",
        raw_reference='db_latency_p99{service="checkout"}',
        collected_by="metrics",
        tool_call_id=uuid4(),
    )
    defaults.update(overrides)
    return Evidence.model_validate(defaults)


class TestEvidence:
    def test_is_immutable(self) -> None:
        evidence = _make_evidence()
        with pytest.raises(ValidationError):
            evidence.summary = "mutated"  # type: ignore[misc]

    def test_rejects_empty_summary(self) -> None:
        with pytest.raises(ValidationError):
            _make_evidence(summary="")


class TestRootCauseHypothesis:
    def test_requires_at_least_one_evidence_id(self) -> None:
        with pytest.raises(ValidationError, match="must cite at least one evidence"):
            RootCauseHypothesis(
                incident_id=uuid4(),
                title="Deployment caused DB pool exhaustion",
                description="...",
                confidence=0.8,
                implicated_service="checkout-service",
                evidence_ids=[],
                supporting_reasoning="...",
            )

    def test_accepts_valid_hypothesis(self) -> None:
        evidence = _make_evidence()
        hypothesis = RootCauseHypothesis(
            incident_id=evidence.incident_id,
            title="Deployment caused DB pool exhaustion",
            description="Recent checkout-service deployment increased DB latency.",
            confidence=0.87,
            implicated_service="checkout-service",
            evidence_ids=[evidence.id],
            supporting_reasoning="DB latency rose sharply right after the deployment.",
        )
        assert hypothesis.evidence_ids == [evidence.id]

    @pytest.mark.parametrize("confidence", [-0.1, 1.1])
    def test_rejects_confidence_outside_unit_interval(self, confidence: float) -> None:
        with pytest.raises(ValidationError):
            RootCauseHypothesis(
                incident_id=uuid4(),
                title="x",
                description="x",
                confidence=confidence,
                implicated_service="checkout-service",
                evidence_ids=[uuid4()],
                supporting_reasoning="x",
            )

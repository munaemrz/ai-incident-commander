"""Unit tests for the mock Root Cause heuristic in isolation — constructing
`Evidence` directly rather than running the whole graph, so these test the
correlation logic itself, not the plumbing around it (that's covered by
tests/agents/test_investigation_graph.py)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from aic.agents.demo_reasoning import mock_remediation, mock_root_cause
from aic.core.enums import EvidenceSourceType
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis

INCIDENT_ID = uuid4()
BASE_TIME = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)


def _evidence(**overrides: object) -> Evidence:
    defaults: dict[str, object] = dict(
        incident_id=INCIDENT_ID,
        source_type=EvidenceSourceType.LOG,
        source_name="test",
        timestamp=BASE_TIME,
        summary="test evidence",
        raw_reference="ref",
        collected_by="test",
        tool_call_id=uuid4(),
    )
    defaults.update(overrides)
    return Evidence.model_validate(defaults)


def _deployment_evidence(service: str, **overrides: object) -> Evidence:
    defaults: dict[str, object] = dict(
        service=service,
        source_type=EvidenceSourceType.DEPLOYMENT,
        attributes={"version": "v1"},
        summary=f"{service} deployed v1",
    )
    defaults.update(overrides)
    return _evidence(**defaults)


def _error_log(service: str) -> Evidence:
    return _evidence(
        service=service,
        source_type=EvidenceSourceType.LOG,
        attributes={"level": "error"},
        summary="connection pool exhausted",
    )


def _anomalous_metric(service: str) -> Evidence:
    return _evidence(
        service=service,
        source_type=EvidenceSourceType.METRIC,
        attributes={"first_value": 80, "last_value": 1400, "peak_value": 1400},
        summary="p99 latency spiked",
    )


def _flat_metric(service: str) -> Evidence:
    return _evidence(
        service=service,
        source_type=EvidenceSourceType.METRIC,
        attributes={"first_value": 40, "last_value": 42, "peak_value": 45},
        summary="p99 latency stable",
    )


def _slow_trace(service: str) -> Evidence:
    return _evidence(
        service=service,
        source_type=EvidenceSourceType.TRACE,
        attributes={"duration_ms": 1200},
        summary="slow trace",
    )


class TestMockRootCause:
    def test_no_evidence_is_insufficient(self) -> None:
        result = mock_root_cause({"evidence": []})
        assert result.insufficient_evidence is True
        assert result.hypotheses == []

    def test_deployment_alone_with_no_corroboration_is_insufficient(self) -> None:
        evidence = [_deployment_evidence("checkout-service")]
        result = mock_root_cause({"evidence": evidence})
        assert result.insufficient_evidence is True
        assert result.hypotheses == []

    def test_deployment_with_all_three_signals_yields_high_confidence(self) -> None:
        deployment = _deployment_evidence("checkout-service")
        evidence = [
            deployment,
            _error_log("checkout-service"),
            _anomalous_metric("checkout-service"),
            _slow_trace("checkout-service"),
        ]
        result = mock_root_cause({"evidence": evidence})
        assert result.insufficient_evidence is False
        assert len(result.hypotheses) == 1
        hyp = result.hypotheses[0]
        assert hyp.implicated_service == "checkout-service"
        assert hyp.confidence == 0.9
        assert deployment.id in hyp.evidence_ids

    def test_flat_metrics_do_not_count_as_a_signal(self) -> None:
        evidence = [_deployment_evidence("checkout-service"), _flat_metric("checkout-service")]
        result = mock_root_cause({"evidence": evidence})
        assert result.insufficient_evidence is True

    def test_unaffected_service_with_no_deployment_produces_no_hypothesis(self) -> None:
        """A service with anomalous metrics but no deployment, and no
        primary hypothesis to contrast against, shouldn't get a lone,
        unsupported hypothesis of its own."""
        evidence = [_anomalous_metric("inventory-service")]
        result = mock_root_cause({"evidence": evidence})
        assert result.hypotheses == []

    def test_secondary_hypothesis_cites_its_own_evidence_and_contradicts_primary(self) -> None:
        deployment = _deployment_evidence("checkout-service")
        checkout_evidence = [
            deployment,
            _error_log("checkout-service"),
            _anomalous_metric("checkout-service"),
        ]
        gateway_metric = _anomalous_metric("api-gateway")
        result = mock_root_cause({"evidence": [*checkout_evidence, gateway_metric]})

        assert len(result.hypotheses) == 2
        primary, secondary = result.hypotheses
        assert primary.implicated_service == "checkout-service"
        assert secondary.implicated_service == "api-gateway"
        assert secondary.confidence < primary.confidence
        # The secondary hypothesis is independently checkable — its own
        # evidence, not a copy of the primary's.
        assert secondary.evidence_ids == [gateway_metric.id]
        assert set(secondary.contradicting_evidence_ids) == set(primary.evidence_ids)

    def test_hypotheses_are_sorted_by_confidence_descending(self) -> None:
        deployment_a = _deployment_evidence("checkout-service")
        deployment_b = _deployment_evidence("payment-service")
        evidence = [
            deployment_a,
            _error_log("checkout-service"),
            _anomalous_metric("checkout-service"),
            _slow_trace("checkout-service"),
            deployment_b,
            _error_log("payment-service"),
        ]
        result = mock_root_cause({"evidence": evidence})
        confidences = [h.confidence for h in result.hypotheses]
        assert confidences == sorted(confidences, reverse=True)


class TestMockRemediation:
    def _hypothesis(self, confidence: float) -> RootCauseHypothesis:
        evidence_id = uuid4()
        return RootCauseHypothesis(
            incident_id=INCIDENT_ID,
            title="test hypothesis",
            description="a deployment caused this",
            confidence=confidence,
            implicated_service="checkout-service",
            evidence_ids=[evidence_id],
            supporting_reasoning="because evidence",
        )

    def test_high_confidence_recommends_rollback(self) -> None:
        proposal = mock_remediation({"hypothesis": self._hypothesis(0.9)})
        assert proposal.should_recommend_action is True
        assert proposal.target_service == "checkout-service"
        assert proposal.risk is not None

    def test_low_confidence_does_not_recommend_action(self) -> None:
        proposal = mock_remediation({"hypothesis": self._hypothesis(0.3)})
        assert proposal.should_recommend_action is False
        assert proposal.action_type is None

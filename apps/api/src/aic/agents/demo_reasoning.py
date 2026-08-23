"""The demo's mock "reasoning" — deterministic Python standing in for what
a real LLM would infer from the same evidence. See ADR-0007: this is kept
separate from `aic.llm.mock`'s generic dispatch mechanism because this
module is scenario-aware (it knows what an anomalous metric or a slow
trace looks like in *this* demo's data) while the mock mechanism itself is
not and should not be.

Every function here takes the same `context: dict` a real provider would
receive as prompt text, and returns a schema-valid response — the point is
that swapping this module's registrations for a real `OpenAIProvider`/
`AnthropicProvider` requires no change to any agent node.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from aic.agents.schemas import (
    HypothesisDraft,
    InvestigatorFinding,
    RemediationProposal,
    RootCauseAnalysisResult,
    TriageResult,
)
from aic.core.enums import ActionRisk, ActionType, AgentName, EvidenceSourceType
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis

# Below this ratio of peak-to-first metric value, a series doesn't count as
# anomalous — matches the demo scenario's jitter amplitude (see
# aic.tools.demo.scenario), well below the real incident's 5-17x swings.
ANOMALY_RATIO_THRESHOLD = 1.5
# A trace slower than this (ms) counts as "slow" — baseline demo traces run
# well under 100ms; the incident pushes them past 1000ms.
SLOW_TRACE_MS = 500.0
# Confidence assigned per number of corroborating signal *types* (error
# logs, anomalous metrics, slow traces) a deployment's service shows.
CONFIDENCE_BY_SIGNAL_COUNT = {1: 0.5, 2: 0.7, 3: 0.9}
REMEDIATION_CONFIDENCE_THRESHOLD = 0.6


def mock_triage(context: dict[str, Any]) -> TriageResult:
    reported: list[str] = context["reported_services"]
    known: list[str] = context["known_services"]
    services = reported or known
    return TriageResult(
        affected_services=services,
        time_window_minutes=20,
        branches=[AgentName.LOGS, AgentName.METRICS, AgentName.TRACE, AgentName.DEPLOYMENT],
        rationale=(
            f"Investigating {services} across logs, metrics, traces, and deployments — "
            "no signal type ruled out without evidence."
        ),
    )


def mock_investigator_finding(context: dict[str, Any]) -> InvestigatorFinding:
    evidence: list[Evidence] = context["evidence"]
    if not evidence:
        return InvestigatorFinding(summary="No evidence found in the requested window.")
    services = sorted({e.service for e in evidence if e.service})
    return InvestigatorFinding(
        summary=f"Collected {len(evidence)} evidence item(s) across {services or 'the service'}."
    )


def _is_anomalous_metric(evidence: Evidence) -> bool:
    first = evidence.attributes.get("first_value")
    peak = evidence.attributes.get("peak_value")
    if not isinstance(first, int | float) or not isinstance(peak, int | float):
        return False
    if first <= 0:
        return peak > 1
    return peak >= first * ANOMALY_RATIO_THRESHOLD


def _is_slow_trace(evidence: Evidence) -> bool:
    duration = evidence.attributes.get("duration_ms")
    return isinstance(duration, int | float) and duration >= SLOW_TRACE_MS


def _is_real_deployment(evidence: Evidence) -> bool:
    """Distinguishes a deployment-event Evidence from topology Evidence —
    both currently use EvidenceSourceType.DEPLOYMENT (see ADR-0006's
    consequences); a deployment event always has a service and a version."""
    return bool(evidence.service) and "version" in evidence.attributes


def mock_root_cause(context: dict[str, Any]) -> RootCauseAnalysisResult:
    evidence: list[Evidence] = context["evidence"]
    if not evidence:
        return RootCauseAnalysisResult(
            hypotheses=[],
            insufficient_evidence=True,
            rationale="No evidence has been collected yet.",
        )

    by_service: dict[str, list[Evidence]] = defaultdict(list)
    for e in evidence:
        if e.service:
            by_service[e.service].append(e)

    deployments = [e for e in evidence if _is_real_deployment(e)]
    hypotheses: list[HypothesisDraft] = []

    for deployment in deployments:
        service = deployment.service
        assert service is not None
        service_evidence = by_service.get(service, [])
        error_logs = [
            e
            for e in service_evidence
            if e.source_type == EvidenceSourceType.LOG and e.attributes.get("level") == "error"
        ]
        anomalous_metrics = [
            e
            for e in service_evidence
            if e.source_type == EvidenceSourceType.METRIC and _is_anomalous_metric(e)
        ]
        slow_traces = [
            e
            for e in service_evidence
            if e.source_type == EvidenceSourceType.TRACE and _is_slow_trace(e)
        ]

        signal_count = sum(bool(x) for x in (error_logs, anomalous_metrics, slow_traces))
        if signal_count == 0:
            continue  # a deployment with zero corroborating signal isn't worth a hypothesis

        confidence = CONFIDENCE_BY_SIGNAL_COUNT[signal_count]
        cited_ids = (
            [deployment.id]
            + [e.id for e in error_logs[:2]]
            + [e.id for e in anomalous_metrics]
            + [e.id for e in slow_traces[:1]]
        )
        hypotheses.append(
            HypothesisDraft(
                title=f"{service} deploy {deployment.attributes.get('version', '')}: likely cause",
                description=(
                    f"{deployment.summary}. Correlates with {len(error_logs)} error log(s), "
                    f"{len(anomalous_metrics)} anomalous metric(s), and {len(slow_traces)} "
                    f"slow trace(s) on {service}, all after the deployment time."
                ),
                confidence=confidence,
                implicated_service=service,
                evidence_ids=cited_ids,
                supporting_reasoning=(
                    "Deployment timing precedes the onset of errors/anomalies on the same service."
                ),
                contradicting_evidence_ids=[],
            )
        )

    # A secondary, lower-confidence hypothesis for a service with its own
    # anomalous metrics but no deployment of its own — a real analyst would
    # also consider it before ruling it out as a downstream symptom rather
    # than an independent cause. Only proposed once a primary hypothesis
    # exists to contrast it against.
    if hypotheses:
        primary_services = {h.implicated_service for h in hypotheses}
        primary_evidence_ids = [eid for h in hypotheses for eid in h.evidence_ids]
        top_confidence = max(h.confidence for h in hypotheses)
        for service, service_evidence in by_service.items():
            if service in primary_services:
                continue
            anomalous = [
                e
                for e in service_evidence
                if e.source_type == EvidenceSourceType.METRIC and _is_anomalous_metric(e)
            ]
            if not anomalous:
                continue
            hypotheses.append(
                HypothesisDraft(
                    title=f"{service} is independently degraded",
                    description=(
                        f"{service} shows elevated metrics during the incident window, but no "
                        f"deployment of its own — more consistent with a downstream symptom than "
                        f"an independent cause."
                    ),
                    confidence=round(top_confidence * 0.5, 2),
                    implicated_service=service,
                    evidence_ids=[e.id for e in anomalous],
                    supporting_reasoning=f"{service}'s own metrics moved during the incident.",
                    contradicting_evidence_ids=primary_evidence_ids,
                )
            )

    hypotheses.sort(key=lambda h: h.confidence, reverse=True)
    return RootCauseAnalysisResult(
        hypotheses=hypotheses,
        insufficient_evidence=not hypotheses,
        rationale=(
            f"Correlated {len(deployments)} deployment(s) against evidence from "
            f"{len(by_service)} service(s)."
            if hypotheses
            else "No deployment correlated with any error, metric, or trace anomaly."
        ),
    )


def mock_remediation(context: dict[str, Any]) -> RemediationProposal:
    hypothesis: RootCauseHypothesis = context["hypothesis"]
    if hypothesis.confidence < REMEDIATION_CONFIDENCE_THRESHOLD:
        return RemediationProposal(
            should_recommend_action=False,
            reason=f"Confidence {hypothesis.confidence} is too low to recommend a change.",
        )
    return RemediationProposal(
        should_recommend_action=True,
        action_type=ActionType.ROLLBACK_DEPLOYMENT,
        target_service=hypothesis.implicated_service,
        reason=hypothesis.description,
        # Risk describes the action itself, never the incident's severity —
        # see the build-journal entry on why this is deliberate.
        risk=ActionRisk.HIGH,
    )

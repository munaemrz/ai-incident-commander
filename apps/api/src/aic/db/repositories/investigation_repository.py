"""Persists an investigation's lifecycle and its final results. Evidence,
hypotheses, and recommended actions are written once, when the
investigation finishes — see `aic.orchestration.InvestigationRunner`: live
progress is delivered over the event bus, not by polling the database
mid-investigation, so there's no partial-write state to reconcile here.

Also keeps `IncidentRecord.affected_services`/`time_window` in sync with
what Triage actually decided to investigate — see the comment in
`save_result` for why this lives here instead of a duplicate column set on
`investigations`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aic.core.enums import InvestigationStatus
from aic.db.models import (
    EvidenceRecord,
    HypothesisRecord,
    IncidentRecord,
    InvestigationRecord,
    RemediationActionRecord,
)
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis
from aic.domain.investigation_state import InvestigationState
from aic.domain.remediation import RemediationAction

_TERMINAL_STATUSES = {
    InvestigationStatus.COMPLETED,
    InvestigationStatus.INSUFFICIENT_EVIDENCE,
    InvestigationStatus.FAILED,
}


def _evidence_to_domain(record: EvidenceRecord) -> Evidence:
    return Evidence(
        id=record.id,
        incident_id=record.incident_id,
        source_type=record.source_type,
        source_name=record.source_name,
        service=record.service,
        timestamp=record.timestamp,
        collected_at=record.collected_at,
        summary=record.summary,
        raw_reference=record.raw_reference,
        attributes=dict(record.attributes),
        collected_by=record.collected_by,
        tool_call_id=record.tool_call_id,
    )


def _hypothesis_to_domain(record: HypothesisRecord) -> RootCauseHypothesis:
    return RootCauseHypothesis(
        id=record.id,
        incident_id=record.incident_id,
        title=record.title,
        description=record.description,
        confidence=record.confidence,
        implicated_service=record.implicated_service,
        evidence_ids=[UUID(x) for x in record.evidence_ids],
        supporting_reasoning=record.supporting_reasoning,
        contradicting_evidence=[UUID(x) for x in record.contradicting_evidence],
        status=record.status,
        generated_by=record.generated_by,
    )


def _action_to_domain(record: RemediationActionRecord) -> RemediationAction:
    return RemediationAction(
        id=record.id,
        incident_id=record.incident_id,
        hypothesis_id=record.hypothesis_id,
        action_type=record.action_type,
        target_service=record.target_service,
        parameters=dict(record.parameters),
        reason=record.reason,
        risk=record.risk,
        supporting_evidence_ids=[UUID(x) for x in record.supporting_evidence_ids],
        status=record.status,
        recommended_by=record.recommended_by,
        approved_by=record.approved_by,
        approved_at=record.approved_at,
        rejected_by=record.rejected_by,
        rejected_at=record.rejected_at,
        rejection_reason=record.rejection_reason,
        executed_at=record.executed_at,
        execution_result=record.execution_result,
        version=record.version,
    )


class InvestigationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, state: InvestigationState) -> None:
        record = InvestigationRecord(
            id=state.investigation_id,
            incident_id=state.incident_id,
            status=state.status,
            started_at=state.started_at,
            investigation_plan=(
                state.investigation_plan.model_dump(mode="json")
                if state.investigation_plan
                else None
            ),
            iteration_count=state.iteration_count,
            prompt_tokens=state.token_usage.prompt_tokens,
            completion_tokens=state.token_usage.completion_tokens,
            estimated_cost_usd=state.estimated_cost_usd,
            errors=state.errors,
        )
        self._session.add(record)
        await self._session.commit()

    async def save_result(self, state: InvestigationState) -> None:
        record = await self._session.get(InvestigationRecord, state.investigation_id)
        if record is None:
            # create() should always have run first; defend anyway rather
            # than losing a completed investigation's results.
            record = InvestigationRecord(
                id=state.investigation_id,
                incident_id=state.incident_id,
                started_at=state.started_at,
            )
            self._session.add(record)

        record.status = state.status
        record.completed_at = datetime.now(UTC) if state.status in _TERMINAL_STATUSES else None
        record.investigation_plan = (
            state.investigation_plan.model_dump(mode="json") if state.investigation_plan else None
        )
        record.iteration_count = state.iteration_count
        record.prompt_tokens = state.token_usage.prompt_tokens
        record.completion_tokens = state.token_usage.completion_tokens
        record.estimated_cost_usd = state.estimated_cost_usd
        record.errors = state.errors

        for evidence in state.evidence:
            self._session.add(
                EvidenceRecord(
                    id=evidence.id,
                    incident_id=evidence.incident_id,
                    investigation_id=state.investigation_id,
                    source_type=evidence.source_type,
                    source_name=evidence.source_name,
                    service=evidence.service,
                    timestamp=evidence.timestamp,
                    collected_at=evidence.collected_at,
                    summary=evidence.summary,
                    raw_reference=evidence.raw_reference,
                    attributes=evidence.attributes,
                    collected_by=evidence.collected_by,
                    tool_call_id=evidence.tool_call_id,
                )
            )
        for hyp in state.hypotheses:
            self._session.add(
                HypothesisRecord(
                    id=hyp.id,
                    incident_id=hyp.incident_id,
                    investigation_id=state.investigation_id,
                    title=hyp.title,
                    description=hyp.description,
                    confidence=hyp.confidence,
                    implicated_service=hyp.implicated_service,
                    evidence_ids=[str(x) for x in hyp.evidence_ids],
                    supporting_reasoning=hyp.supporting_reasoning,
                    contradicting_evidence=[str(x) for x in hyp.contradicting_evidence],
                    status=hyp.status,
                    generated_by=hyp.generated_by,
                )
            )
        for action in state.recommended_actions:
            self._session.add(
                RemediationActionRecord(
                    id=action.id,
                    incident_id=action.incident_id,
                    hypothesis_id=action.hypothesis_id,
                    action_type=action.action_type,
                    target_service=action.target_service,
                    parameters=action.parameters,
                    reason=action.reason,
                    risk=action.risk,
                    supporting_evidence_ids=[str(x) for x in action.supporting_evidence_ids],
                    status=action.status,
                    recommended_by=action.recommended_by,
                    version=action.version,
                )
            )

        # The incident's own affected_services/time_window reflect what
        # Triage actually decided to look at, which can differ from what
        # was originally reported — no separate column set on
        # `investigations` for this; the incident record is kept as the
        # single source of truth, updated on each completed investigation.
        incident_record = await self._session.get(IncidentRecord, state.incident_id)
        if incident_record is not None:
            incident_record.affected_services = state.affected_services
            incident_record.time_window_start = state.time_window.start
            incident_record.time_window_end = state.time_window.end
            incident_record.updated_at = datetime.now(UTC)

        await self._session.commit()

    async def get_evidence(self, incident_id: UUID) -> list[Evidence]:
        result = await self._session.execute(
            select(EvidenceRecord)
            .where(EvidenceRecord.incident_id == incident_id)
            .order_by(EvidenceRecord.timestamp)
        )
        return [_evidence_to_domain(r) for r in result.scalars().all()]

    async def get_hypotheses(self, incident_id: UUID) -> list[RootCauseHypothesis]:
        result = await self._session.execute(
            select(HypothesisRecord)
            .where(HypothesisRecord.incident_id == incident_id)
            .order_by(HypothesisRecord.confidence.desc())
        )
        return [_hypothesis_to_domain(r) for r in result.scalars().all()]

    async def get_actions(self, incident_id: UUID) -> list[RemediationAction]:
        result = await self._session.execute(
            select(RemediationActionRecord).where(
                RemediationActionRecord.incident_id == incident_id
            )
        )
        return [_action_to_domain(r) for r in result.scalars().all()]

"""Repository round-trip tests against real Postgres — Postgres-specific
behavior (optimistic locking races, real constraint enforcement) that
SQLite's unit-test schema can't exercise faithfully."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from aic.core.enums import EvidenceSourceType, IncidentSeverity, IncidentStatus
from aic.core.exceptions import ConcurrencyConflictError
from aic.db.repositories.incident_repository import IncidentRepository
from aic.db.repositories.investigation_repository import InvestigationRepository
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis
from aic.domain.incident import Incident, TimeWindow
from aic.domain.investigation_state import InvestigationState


def _incident(**overrides: object) -> Incident:
    defaults: dict[str, object] = dict(
        title="Checkout latency spike",
        severity=IncidentSeverity.SEV2,
        affected_services=["checkout-service"],
        created_by="alice@example.com",
    )
    defaults.update(overrides)
    return Incident.model_validate(defaults)


class TestIncidentRepository:
    async def test_create_and_get_round_trips(self, db_session: AsyncSession) -> None:
        repo = IncidentRepository(db_session)
        incident = _incident()

        await repo.create(incident)
        fetched = await repo.get(incident.id)

        assert fetched is not None
        assert fetched.title == incident.title
        assert fetched.affected_services == incident.affected_services
        assert fetched.version == 0

    async def test_get_missing_returns_none(self, db_session: AsyncSession) -> None:
        repo = IncidentRepository(db_session)
        assert await repo.get(uuid4()) is None

    async def test_update_status_bumps_version(self, db_session: AsyncSession) -> None:
        repo = IncidentRepository(db_session)
        incident = _incident()
        await repo.create(incident)

        updated = await repo.update_status(
            incident.id, expected_version=0, status=IncidentStatus.INVESTIGATING
        )
        assert updated.status == IncidentStatus.INVESTIGATING
        assert updated.version == 1

    async def test_update_status_with_stale_version_conflicts(
        self, db_session: AsyncSession
    ) -> None:
        repo = IncidentRepository(db_session)
        incident = _incident()
        await repo.create(incident)
        await repo.update_status(
            incident.id, expected_version=0, status=IncidentStatus.INVESTIGATING
        )

        try:
            await repo.update_status(
                incident.id, expected_version=0, status=IncidentStatus.MITIGATED
            )
            raise AssertionError("expected ConcurrencyConflictError")
        except ConcurrencyConflictError:
            pass

    async def test_list_filters_by_status(self, db_session: AsyncSession) -> None:
        repo = IncidentRepository(db_session)
        open_incident = _incident(title="Open one")
        await repo.create(open_incident)
        resolved_incident = _incident(title="Resolved one", status=IncidentStatus.RESOLVED)
        await repo.create(resolved_incident)

        open_results = await repo.list(status=IncidentStatus.OPEN)
        assert any(i.id == open_incident.id for i in open_results)
        assert not any(i.id == resolved_incident.id for i in open_results)


class TestInvestigationRepository:
    async def test_save_result_persists_evidence_hypotheses_and_actions(
        self, db_session: AsyncSession
    ) -> None:
        incident_repo = IncidentRepository(db_session)
        investigation_repo = InvestigationRepository(db_session)

        incident = _incident()
        await incident_repo.create(incident)

        now = datetime.now(UTC)
        evidence = Evidence(
            incident_id=incident.id,
            source_type=EvidenceSourceType.DEPLOYMENT,
            source_name="demo",
            service="checkout-service",
            timestamp=now,
            summary="deployed v1",
            raw_reference="checkout-service@v1",
            collected_by="deployment",
            tool_call_id=uuid4(),
        )
        hypothesis = RootCauseHypothesis(
            incident_id=incident.id,
            title="test hypothesis",
            description="a deployment caused this",
            confidence=0.9,
            implicated_service="checkout-service",
            evidence_ids=[evidence.id],
            supporting_reasoning="because evidence",
        )
        state = InvestigationState(
            incident_id=incident.id,
            incident_title=incident.title,
            severity=incident.severity,
            time_window=TimeWindow(start=now, end=now),
            affected_services=["checkout-service"],
            evidence=[evidence],
            hypotheses=[hypothesis],
        )

        await investigation_repo.create(state)
        await investigation_repo.save_result(state)

        stored_evidence = await investigation_repo.get_evidence(incident.id)
        stored_hypotheses = await investigation_repo.get_hypotheses(incident.id)
        assert len(stored_evidence) == 1
        assert stored_evidence[0].summary == "deployed v1"
        assert len(stored_hypotheses) == 1
        assert stored_hypotheses[0].implicated_service == "checkout-service"
        assert stored_hypotheses[0].evidence_ids == [evidence.id]

    async def test_save_result_syncs_incident_time_window_and_services(
        self, db_session: AsyncSession
    ) -> None:
        incident_repo = IncidentRepository(db_session)
        investigation_repo = InvestigationRepository(db_session)

        incident = _incident(affected_services=[])
        await incident_repo.create(incident)

        now = datetime.now(UTC)
        state = InvestigationState(
            incident_id=incident.id,
            incident_title=incident.title,
            severity=incident.severity,
            time_window=TimeWindow(start=now, end=now),
            affected_services=["checkout-service", "api-gateway"],
        )
        await investigation_repo.create(state)
        await investigation_repo.save_result(state)

        updated = await incident_repo.get(incident.id)
        assert updated is not None
        assert updated.affected_services == ["checkout-service", "api-gateway"]
        assert updated.time_window is not None

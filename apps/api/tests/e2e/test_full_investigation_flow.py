"""Section 22's required integration test: incident creation ->
investigation -> evidence collection -> hypothesis generation ->
remediation recommendation, driven purely over HTTP against the real app
and real Postgres — no approval/execution yet (Phase 5).

`POST .../investigate` schedules the investigation via FastAPI's
`BackgroundTasks`, which Starlette runs to completion as part of finishing
the ASGI response cycle — so by the time this synchronous `TestClient`
call returns, the investigation has already finished; no polling/sleeping
needed to observe the result.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _create_incident(client: TestClient, **overrides: object) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Checkout latency spike",
        "description": "Customers report slow/failing checkout",
        "severity": "sev2",
        "affected_services": ["checkout-service"],
    }
    body.update(overrides)
    response = client.post("/api/v1/incidents", json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


class TestFullInvestigationFlow:
    def test_incident_to_remediation_recommendation(self, client: TestClient) -> None:
        incident = _create_incident(client)
        incident_id = incident["id"]
        assert incident["status"] == "open"

        investigate_response = client.post(f"/api/v1/incidents/{incident_id}/investigate")
        assert investigate_response.status_code == 202, investigate_response.text
        assert investigate_response.json()["status"] == "pending"

        # The incident's own status moved to "investigating" immediately —
        # separate from whether the investigation has finished yet.
        updated_incident = client.get(f"/api/v1/incidents/{incident_id}").json()
        assert updated_incident["status"] == "investigating"

        evidence = client.get(f"/api/v1/incidents/{incident_id}/evidence").json()
        assert len(evidence) > 5
        assert any(
            e["source_type"] == "deployment" and e["service"] == "checkout-service"
            for e in evidence
        )

        hypotheses = client.get(f"/api/v1/incidents/{incident_id}/hypotheses").json()
        assert len(hypotheses) == 1
        assert hypotheses[0]["implicated_service"] == "checkout-service"
        assert hypotheses[0]["confidence"] >= 0.6
        assert hypotheses[0]["evidence_ids"]  # ADR-0004: never empty

        actions = client.get(f"/api/v1/incidents/{incident_id}/actions").json()
        assert len(actions) == 1
        assert actions[0]["status"] == "proposed"  # never auto-executed
        assert actions[0]["risk"] == "high"

        audit_events = client.get(f"/api/v1/audit-events?incident_id={incident_id}").json()
        assert len(audit_events) > 0

    def test_uninvolved_service_yields_no_hypotheses(self, client: TestClient) -> None:
        incident = _create_incident(
            client, title="Routine check", affected_services=["payment-service"], severity="sev4"
        )
        incident_id = incident["id"]

        client.post(f"/api/v1/incidents/{incident_id}/investigate")

        hypotheses = client.get(f"/api/v1/incidents/{incident_id}/hypotheses").json()
        actions = client.get(f"/api/v1/incidents/{incident_id}/actions").json()
        assert hypotheses == []
        assert actions == []

    def test_investigating_an_unknown_incident_404s(self, client: TestClient) -> None:
        import uuid

        response = client.post(f"/api/v1/incidents/{uuid.uuid4()}/investigate")
        assert response.status_code == 404

    def test_incident_list_and_filtering(self, client: TestClient) -> None:
        _create_incident(client, title="Incident A")
        _create_incident(client, title="Incident B")

        all_incidents = client.get("/api/v1/incidents").json()
        assert len(all_incidents) >= 2

        open_incidents = client.get("/api/v1/incidents?status=open").json()
        assert all(i["status"] == "open" for i in open_incidents)

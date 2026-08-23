from __future__ import annotations

from aic.agents.prompts.common import GROUNDING_RULES
from aic.core.enums import IncidentSeverity


def build_triage_prompt(
    *,
    title: str,
    description: str,
    severity: IncidentSeverity,
    reported_services: list[str],
    known_services: list[str],
    topology_edges: list[tuple[str, str]],
) -> tuple[str, str]:
    system = GROUNDING_RULES + (
        "\nYou are the Triage agent. Given an incident report and the service "
        "topology, determine which services are likely affected, how far back "
        "to look for evidence, and which investigation agents should run."
    )
    prompt = (
        f"Incident: {title}\n"
        f"Description: {description or '(none provided)'}\n"
        f"Severity: {severity.value}\n"
        f"Reported affected services: {reported_services or '(none specified)'}\n"
        f"Known services (topology): {known_services}\n"
        f"Service dependencies: {topology_edges}\n"
    )
    return system, prompt

from __future__ import annotations

from aic.agents.prompts.common import GROUNDING_RULES
from aic.core.enums import AgentName
from aic.domain.evidence import Evidence

_ROLE_DESCRIPTIONS = {
    AgentName.LOGS: "You investigate application logs for errors and anomalous patterns.",
    AgentName.METRICS: "You investigate metrics for anomalies and correlated changes.",
    AgentName.TRACE: "You investigate distributed traces for slow or failing spans.",
    AgentName.DEPLOYMENT: "You investigate recent deployments for changes that could cause this.",
}


def build_investigator_summary_prompt(
    agent: AgentName, evidence: list[Evidence]
) -> tuple[str, str]:
    system = (
        GROUNDING_RULES + f"\nYou are the {agent.value.title()} agent. {_ROLE_DESCRIPTIONS[agent]}"
    )
    if not evidence:
        prompt = "You found no evidence in the requested time window and services."
    else:
        lines = "\n".join(
            f"- {e.timestamp.isoformat()} [{e.service}] {e.summary}" for e in evidence
        )
        prompt = (
            f"Evidence you collected:\n{lines}\n\nSummarize what you found in one or two sentences."
        )
    return system, prompt

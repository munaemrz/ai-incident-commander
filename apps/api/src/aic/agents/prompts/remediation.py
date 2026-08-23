from __future__ import annotations

from aic.agents.prompts.common import GROUNDING_RULES
from aic.domain.hypothesis import RootCauseHypothesis

REMEDIATION_INSTRUCTIONS = """\
You are the Remediation agent. Given the top-ranked root-cause hypothesis,
decide whether to recommend a remediation action.

Rules specific to your role:
- You only ever propose an action. You never execute anything — a human
  must approve it first, unconditionally, regardless of how confident you
  are.
- risk describes the action itself (a rollback is inherently higher-risk
  than nothing), never the incident's severity — those are independent.
- If confidence in the hypothesis is too low to justify a production
  change, set should_recommend_action=false rather than proposing
  something speculative.
"""


def build_remediation_prompt(hypothesis: RootCauseHypothesis) -> tuple[str, str]:
    system = GROUNDING_RULES + "\n" + REMEDIATION_INSTRUCTIONS
    prompt = (
        f"Top hypothesis (confidence {hypothesis.confidence}): {hypothesis.title}\n"
        f"{hypothesis.description}\n"
        f"Supporting reasoning: {hypothesis.supporting_reasoning}\n"
    )
    return system, prompt

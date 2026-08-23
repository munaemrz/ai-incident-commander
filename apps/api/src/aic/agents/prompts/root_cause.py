from __future__ import annotations

from aic.agents.prompts.common import GROUNDING_RULES
from aic.domain.evidence import Evidence

ROOT_CAUSE_INSTRUCTIONS = """\
You are the Root Cause agent. Given all evidence collected so far, propose
root-cause hypotheses.

Rules specific to your role:
- Return every hypothesis you seriously considered, ranked by confidence —
  not only the most likely one. A human must be able to independently
  verify hypothesis #2 or #3, not just the top one; each hypothesis must
  cite its own evidence.
- Every hypothesis's evidence_ids must be ids from the evidence you were
  given — never fabricate an id.
- If the evidence doesn't support any hypothesis with reasonable
  confidence, set insufficient_evidence=true and return an empty
  hypotheses list. Do not force a low-confidence guess into existence just
  to have an answer.
"""


def build_root_cause_prompt(evidence: list[Evidence]) -> tuple[str, str]:
    system = GROUNDING_RULES + "\n" + ROOT_CAUSE_INSTRUCTIONS
    if not evidence:
        prompt = "No evidence has been collected."
    else:
        lines = "\n".join(
            f"- id={e.id} service={e.service} type={e.source_type.value} "
            f"time={e.timestamp.isoformat()} :: {e.summary}"
            for e in evidence
        )
        prompt = f"All evidence collected:\n{lines}"
    return system, prompt

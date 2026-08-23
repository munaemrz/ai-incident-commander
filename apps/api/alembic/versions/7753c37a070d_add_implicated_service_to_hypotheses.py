"""add implicated_service to hypotheses

Revision ID: 7753c37a070d
Revises: 9583623b55b0
Create Date: 2026-08-23 20:59:35.578740

NOTE: hand-corrected. The autogenerate run that produced this revision ran
against a local dev database that a since-fixed test-fixture bug (see
tests/integration/conftest.py and the Phase 4 build journal) had silently
dropped down to empty — so Alembic saw "everything is new" and generated a
migration that recreates the *entire* schema, not just this one column. It
only applied cleanly locally because that same dev database happened to be
empty at the time; against any genuinely fresh database (CI's, or anyone
else's first `alembic upgrade head`) it fails on `CREATE TABLE incidents`
with `DuplicateTableError`, since migration 9583623b55b0 already created
it. Rewritten by hand to do only what the message says.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7753c37a070d"
down_revision: str | Sequence[str] | None = "9583623b55b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "hypotheses",
        sa.Column("implicated_service", sa.String(length=100), nullable=False, server_default=""),
    )
    # The default only exists to satisfy NOT NULL on a (today, always
    # empty) existing table; new rows always supply a real value via
    # aic.domain.hypothesis.RootCauseHypothesis, so the column doesn't
    # need to stay defaultable going forward.
    op.alter_column("hypotheses", "implicated_service", server_default=None)


def downgrade() -> None:
    op.drop_column("hypotheses", "implicated_service")

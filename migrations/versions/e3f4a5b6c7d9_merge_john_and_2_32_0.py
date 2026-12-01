"""John's build on 2.32.0: join its own migrations (ending with its 2.31.14
merge, d2e3f4a5b6c8) and Slowbooks 2.32.0's (ending with the estimate void,
c1128e5a7d0f). Nothing changes in the database.

Revision ID: e3f4a5b6c7d9
Revises: d2e3f4a5b6c8, c1128e5a7d0f
"""

revision = "e3f4a5b6c7d9"
down_revision = ("d2e3f4a5b6c8", "c1128e5a7d0f")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

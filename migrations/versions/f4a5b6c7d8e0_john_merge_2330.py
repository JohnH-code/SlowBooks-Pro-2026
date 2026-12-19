"""John's build on 2.33.0: join its own migrations (ending with its 2.32.0
merge, e3f4a5b6c7d9) and Slowbooks 2.33.0's (ending with lien waivers
received and program holds, a1569c3e7d2b). Nothing changes in the database.

Revision ID: f4a5b6c7d8e0
Revises: e3f4a5b6c7d9, a1569c3e7d2b
"""

revision = "f4a5b6c7d8e0"
down_revision = ("e3f4a5b6c7d9", "a1569c3e7d2b")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

"""Initial schema for this service's database.

The baseline revision builds every table declared in app/models.py, so the
migration can never drift from the SQLAlchemy models. Later schema changes are
added as normal revisions with:

    alembic revision --autogenerate -m "describe change"
    alembic upgrade head

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-14
"""
from alembic import op

from app.core.database import Base
import app.models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())

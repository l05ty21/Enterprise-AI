"""billing order manual confirm audit fields

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-03-09
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT = mysql.BIGINT(unsigned=True).with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("billing_orders", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "payment_channel",
                sa.String(length=16),
                nullable=True,
                comment="alipay / manual / mock",
            )
        )
        batch_op.add_column(
            sa.Column(
                "confirm_note",
                sa.String(length=255),
                nullable=True,
                comment="后台确认备注",
            )
        )
        batch_op.add_column(
            sa.Column("confirmed_by", BIGINT, nullable=True, comment="确认人用户 ID")
        )


def downgrade() -> None:
    with op.batch_alter_table("billing_orders", schema=None) as batch_op:
        batch_op.drop_column("confirmed_by")
        batch_op.drop_column("confirm_note")
        batch_op.drop_column("payment_channel")

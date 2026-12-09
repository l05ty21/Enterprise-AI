"""add billing plans/orders and organization subscription fields

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-09
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT = mysql.BIGINT(unsigned=True).with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("plan_code", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column("seat_limit", sa.Integer(), nullable=False, server_default="20")
        )
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "billing_status",
                sa.String(length=16),
                nullable=False,
                server_default="trial",
            )
        )

    op.create_table(
        "billing_plans",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("billing_period", sa.String(length=16), nullable=False),
        sa.Column("price_cent", sa.Integer(), nullable=False),
        sa.Column("seat_limit", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_enabled", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_billing_plans")),
        sa.UniqueConstraint(
            "code", "billing_period", name="uk_billing_plan_code_period"
        ),
    )
    with op.batch_alter_table("billing_plans", schema=None) as batch_op:
        batch_op.create_index("idx_billing_plan_enabled", ["is_enabled"], unique=False)

    op.create_table(
        "billing_orders",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("order_no", sa.String(length=64), nullable=False),
        sa.Column("organization_id", BIGINT, nullable=False),
        sa.Column("plan_id", BIGINT, nullable=False),
        sa.Column("amount_cent", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("alipay_trade_no", sa.String(length=64), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", BIGINT, nullable=True),
        sa.Column("subject", sa.String(length=128), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_billing_orders_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["billing_plans.id"],
            name=op.f("fk_billing_orders_plan_id_billing_plans"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_billing_orders")),
        sa.UniqueConstraint("order_no", name=op.f("uq_billing_orders_order_no")),
    )
    with op.batch_alter_table("billing_orders", schema=None) as batch_op:
        batch_op.create_index(
            "idx_billing_order_org", ["organization_id", "created_at"], unique=False
        )
        batch_op.create_index("idx_billing_order_status", ["status"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("billing_orders", schema=None) as batch_op:
        batch_op.drop_index("idx_billing_order_status")
        batch_op.drop_index("idx_billing_order_org")
    op.drop_table("billing_orders")

    with op.batch_alter_table("billing_plans", schema=None) as batch_op:
        batch_op.drop_index("idx_billing_plan_enabled")
    op.drop_table("billing_plans")

    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.drop_column("billing_status")
        batch_op.drop_column("expires_at")
        batch_op.drop_column("seat_limit")
        batch_op.drop_column("plan_code")

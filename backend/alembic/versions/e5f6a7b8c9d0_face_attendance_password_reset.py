"""face profile, attendance, password reset; phone unique

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-03-09
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT = mysql.BIGINT(unsigned=True).with_variant(sa.Integer(), "sqlite")
MEDIUMTEXT = mysql.MEDIUMTEXT().with_variant(sa.Text(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "user_face_profiles",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("organization_id", BIGINT, nullable=False),
        sa.Column("user_id", BIGINT, nullable=False),
        sa.Column("face_image_base64", MEDIUMTEXT, nullable=False),
        sa.Column("liveness_passed", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("liveness_actions", sa.String(length=255), nullable=True),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_face_profiles")),
        sa.UniqueConstraint("user_id", name="uk_user_face_user"),
    )
    with op.batch_alter_table("user_face_profiles", schema=None) as batch_op:
        batch_op.create_index("idx_user_face_org", ["organization_id"], unique=False)

    op.create_table(
        "attendance_records",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("organization_id", BIGINT, nullable=False),
        sa.Column("user_id", BIGINT, nullable=False),
        sa.Column(
            "check_type",
            sa.String(length=16),
            nullable=False,
            server_default="check_in",
            comment="check_in / check_out",
        ),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("face_image_base64", MEDIUMTEXT, nullable=False),
        sa.Column("liveness_passed", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("liveness_actions", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ok"),
        sa.Column("remark", sa.String(length=255), nullable=True),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_records")),
    )
    with op.batch_alter_table("attendance_records", schema=None) as batch_op:
        batch_op.create_index(
            "idx_attendance_org_user_time",
            ["organization_id", "user_id", "checked_at"],
            unique=False,
        )

    op.create_table(
        "password_reset_codes",
        sa.Column("id", BIGINT, autoincrement=True, nullable=False),
        sa.Column("organization_id", BIGINT, nullable=False),
        sa.Column("user_id", BIGINT, nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False, comment="email / phone"),
        sa.Column("target", sa.String(length=128), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used", sa.SmallInteger(), nullable=False, server_default="0"),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_codes")),
    )
    with op.batch_alter_table("password_reset_codes", schema=None) as batch_op:
        batch_op.create_index(
            "idx_pwd_reset_user_channel",
            ["user_id", "channel", "used"],
            unique=False,
        )

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.create_index("uk_user_org_phone", ["organization_id", "phone"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index("uk_user_org_phone")
    op.drop_table("password_reset_codes")
    op.drop_table("attendance_records")
    op.drop_table("user_face_profiles")

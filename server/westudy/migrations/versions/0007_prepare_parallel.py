"""同时整理几节课：model_config.prepare_parallel（主模型那一行），默认 1

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'model_config', sa.Column('prepare_parallel', sa.Integer(), nullable=False, server_default='1')
    )


def downgrade() -> None:
    with op.batch_alter_table('model_config', schema=None) as batch_op:
        batch_op.drop_column('prepare_parallel')

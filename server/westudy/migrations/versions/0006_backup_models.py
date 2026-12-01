"""备用模型：model_config 除了 id=1 的主模型，其余的行是备用模型，按 position 排

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('model_config', sa.Column('position', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    with op.batch_alter_table('model_config', schema=None) as batch_op:
        batch_op.drop_column('position')

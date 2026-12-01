"""新版讲义：课时概要、单元的重要程度、每个单元的用时

lessons.summary：划分单元时模型写的一两句，这节课讲什么、重点在哪。
units.importance：key 重点 | skim 了解 | 空 一般。
progress.unit_seconds：{"版本:序号": 秒}，每个单元实际学了多久。

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('lessons', sa.Column('summary', sa.Text(), nullable=False, server_default=''))
    op.add_column('units', sa.Column('importance', sa.String(length=8), nullable=False, server_default=''))
    op.add_column('progress', sa.Column('unit_seconds', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    with op.batch_alter_table('progress', schema=None) as batch_op:
        batch_op.drop_column('unit_seconds')
    with op.batch_alter_table('units', schema=None) as batch_op:
        batch_op.drop_column('importance')
    with op.batch_alter_table('lessons', schema=None) as batch_op:
        batch_op.drop_column('summary')

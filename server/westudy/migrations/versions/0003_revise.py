"""attempts、practice_drafts：接着改（上一次的作答、手写笔迹、改得怎样）

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 只加列：SQLite 可以直接 ADD COLUMN（带 REFERENCES 的列默认值是 NULL 就行），
    # 不用整表重建，作答多的库也是一下子的事
    op.execute(
        'ALTER TABLE attempts ADD COLUMN previous_id INTEGER '
        'REFERENCES attempts (id) ON DELETE SET NULL'
    )
    op.add_column('attempts', sa.Column('strokes', sa.Text(), nullable=False, server_default=''))
    op.add_column('attempts', sa.Column('change', sa.Text(), nullable=False, server_default=''))
    op.execute(
        'ALTER TABLE practice_drafts ADD COLUMN base_attempt_id INTEGER '
        'REFERENCES attempts (id) ON DELETE SET NULL'
    )


def downgrade() -> None:
    with op.batch_alter_table('practice_drafts', schema=None) as batch_op:
        batch_op.drop_column('base_attempt_id')
    with op.batch_alter_table(
        'attempts', schema=None, table_kwargs={'sqlite_autoincrement': True}
    ) as batch_op:
        batch_op.drop_column('change')
        batch_op.drop_column('strokes')
        batch_op.drop_column('previous_id')

"""progress.watched：视频实际播放过的几段（看视频也算学习）

以前没记播放过哪些段：最后停在视频视图的课时，按停在哪里算前面都看过了，
再按“单元那一段看过八成算已学；没有单元的课看过九成算学完”补上已学。

Revision ID: 0004
Revises: 0003
"""

import json
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

WATCHED_UNIT = 0.8
WATCHED_LESSON = 0.9


def upgrade() -> None:
    op.add_column('progress', sa.Column('watched', sa.JSON(), nullable=False, server_default='[]'))
    bind = op.get_bind()
    now = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=' ')
    rows = bind.execute(sa.text(
        "SELECT p.user_id, p.lesson_id, p.version, p.video_ms, p.learned, p.finished_at, l.duration_ms "
        "FROM progress p JOIN lessons l ON l.id = p.lesson_id "
        "WHERE p.view = 'video' AND p.video_ms >= 60000"
    )).all()
    for user_id, lesson_id, version, video_ms, learned_text, finished_at, duration_ms in rows:
        units = bind.execute(
            sa.text("SELECT idx, start_ms, end_ms FROM units WHERE lesson_id = :lesson AND version = :version"),
            {'lesson': lesson_id, 'version': version},
        ).all()
        learned = set(json.loads(learned_text or '[]'))
        for idx, start, end in units:
            if end > start and min(end, video_ms) - start >= WATCHED_UNIT * (end - start):
                learned.add(idx)
        if units:
            finished = all(idx in learned for idx, _, _ in units)
        else:
            finished = bool(duration_ms) and video_ms >= WATCHED_LESSON * duration_ms
        bind.execute(
            sa.text(
                "UPDATE progress SET watched = :watched, learned = :learned, "
                "finished_at = COALESCE(finished_at, :finished) "
                "WHERE user_id = :user AND lesson_id = :lesson"
            ),
            {
                'watched': json.dumps([[0, video_ms]]),
                'learned': json.dumps(sorted(learned)),
                'finished': now if finished and finished_at is None else None,
                'user': user_id,
                'lesson': lesson_id,
            },
        )


def downgrade() -> None:
    with op.batch_alter_table('progress', schema=None) as batch_op:
        batch_op.drop_column('watched')

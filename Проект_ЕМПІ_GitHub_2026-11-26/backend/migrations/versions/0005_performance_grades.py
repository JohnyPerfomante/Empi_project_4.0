"""Add review points and explicit final course grades without rewriting history."""

import sqlalchemy as sa
from alembic import op

revision = "0005_performance_grades"
down_revision = "0004_embedding_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("teacher_reviews", sa.Column("score", sa.Float(), nullable=True))
    op.create_check_constraint("review_score_range", "teacher_reviews",
                               "score IS NULL OR (score >= 0 AND score <= 100)")
    op.create_table(
        "course_grades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.UniqueConstraint("course_id", "student_id"),
        sa.CheckConstraint("score IS NULL OR (score >= 0 AND score <= 100)", name="course_grade_score_range"),
    )
    op.create_index("ix_course_grades_course_id", "course_grades", ["course_id"])
    op.create_index("ix_course_grades_student_id", "course_grades", ["student_id"])


def downgrade():
    op.drop_table("course_grades")
    op.drop_constraint("review_score_range", "teacher_reviews", type_="check")
    op.drop_column("teacher_reviews", "score")

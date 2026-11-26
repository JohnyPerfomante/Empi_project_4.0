from datetime import datetime

from pydantic import BaseModel, Field

from app.models import Category, Decision, SubmissionStatus
from app.schemas.common import Description, Input


class CourseGradeIn(Input):
    score: float | None = Field(..., ge=0, le=100, allow_inf_nan=False)
    comment: Description = ""


class CourseGradeView(BaseModel):
    score: float | None
    comment: str
    updated_at: datetime


class ErrorStatistic(BaseModel):
    code: str
    label: str
    count: int


class PerformanceMetrics(BaseModel):
    attempts: int = 0
    answered_questions: int = 0
    reviewed_questions: int = 0
    pending_questions: int = 0
    correct: int = 0
    partial: int = 0
    incorrect: int = 0
    minimum_score: float | None = None
    maximum_score: float | None = None
    average_score: float | None = None
    automatic_count: int = 0
    automatic_minimum: float | None = None
    automatic_maximum: float | None = None
    automatic_average: float | None = None
    error_stats: list[ErrorStatistic] = Field(default_factory=list)


class PerformanceAnswer(BaseModel):
    question_id: int
    question_text: str
    submission_id: int
    graded_submission_id: int | None
    status: SubmissionStatus
    decision: Decision | None
    score: float | None
    score_from_legacy_decision: bool
    automatic_score: float | None
    automatic_category: Category | None


class CoursePerformance(PerformanceMetrics):
    course_id: int
    course_name: str
    academic_year: str
    student_id: int
    student_name: str
    group_name: str
    available_questions: int
    rank: int | None
    results_hidden: bool
    final_grade: CourseGradeView | None
    answers: list[PerformanceAnswer] = Field(default_factory=list)


class PerformanceSummary(PerformanceMetrics):
    students: int
    courses: int
    course_average: float | None
    final_grade_average: float | None


class PerformanceReport(BaseModel):
    items: list[CoursePerformance]
    total: int
    offset: int
    limit: int
    summary: PerformanceSummary
    scale: int = 100
    grading_policy: str

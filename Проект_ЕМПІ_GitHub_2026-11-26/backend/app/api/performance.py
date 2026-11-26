from fastapi import APIRouter
from sqlalchemy import select

from app.api.common import Limit, Offset, Search
from app.core.errors import missing
from app.models import CourseGrade, CourseMembership, Role, User
from app.schemas.performance import CourseGradeIn, CourseGradeView, PerformanceReport
from app.security.auth import DB, Actor, Staff
from app.services.access import get_course
from app.services.audit import audit
from app.services.performance import performance_report

router = APIRouter(tags=["Рейтинг успішності"])


@router.get("/reports/performance", response_model=PerformanceReport)
def performance(db: DB, actor: Actor, course_id: int | None = None, student_id: int | None = None,
                group_id: int | None = None, q: Search = None, offset: Offset = 0, limit: Limit = 25):
    return performance_report(db, actor, course_id=course_id, student_id=student_id,
                              group_id=group_id, q=q, offset=offset, limit=limit)


@router.put("/courses/{course_id}/students/{student_id}/grade", response_model=CourseGradeView)
def set_course_grade(course_id: int, student_id: int, body: CourseGradeIn, db: DB, actor: Staff):
    get_course(db, actor, course_id)
    member = db.scalar(select(CourseMembership).join(User, User.id == CourseMembership.student_id)
                       .where(CourseMembership.course_id == course_id, CourseMembership.student_id == student_id,
                              CourseMembership.active.is_(True), User.active.is_(True), User.role == Role.STUDENT)
                       .with_for_update(of=CourseMembership))
    if member is None:
        missing()
    grade = db.scalar(select(CourseGrade).where(CourseGrade.course_id == course_id,
                                               CourseGrade.student_id == student_id).with_for_update())
    previous = grade.score if grade else None
    previous_comment = grade.comment if grade else None
    if grade is None:
        grade = CourseGrade(course_id=course_id, student_id=student_id, teacher_id=actor.id)
        db.add(grade)
    grade.score, grade.comment, grade.teacher_id = body.score, body.comment, actor.id
    audit(db, actor.id, "set_course_grade", "course", course_id,
          student_id=student_id, previous_score=previous, previous_comment=previous_comment,
          score=body.score, comment=body.comment)
    db.commit()
    db.refresh(grade)
    return CourseGradeView.model_validate(grade, from_attributes=True)

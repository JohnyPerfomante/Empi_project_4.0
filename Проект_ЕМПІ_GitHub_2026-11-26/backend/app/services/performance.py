from collections import Counter, defaultdict
from statistics import mean

from sqlalchemy import and_, select

from app.core.errors import missing
from app.models import (
    AnalysisResult,
    Category,
    Course,
    CourseGrade,
    CourseMembership,
    Decision,
    Question,
    QuestionStatus,
    Role,
    StudentGroup,
    Submission,
    SubmissionStatus,
    TeacherReview,
    User,
)
from app.services.access import course_scope, get_course
from app.services.grading import review_score
from app.services.submissions import with_status

ERROR_LABELS = {
    "off_topic": "Не підтверджено зв’язку з темою",
    "missing_concepts": "Пропущені ключові поняття",
    "negation": "Заперечення потребує перевірки",
    "contradiction": "Критична змістова суперечність",
    "terminology": "Помилка у термінах",
    "low_match": "Низька змістова відповідність",
    "partial_match": "Часткова змістова відповідність",
}
POLICY = (
    "Бали викладача за шкалою 0–100. Для старих рішень без числового бала: правильно — 100, "
    "частково правильно — 50, неправильно — 0. Для кожного питання враховується остання оцінена "
    "спроба; нова неоцінена спроба не скасовує попередню оцінку. Повторний аналіз не додає спроб. "
    "Підсумкову оцінку за дисципліну викладач виставляє окремо. Автоматичні показники не є оцінками."
)


def rounded_average(values):
    return round(mean(values), 2) if values else None


def metrics(scores, automatic, errors, **counts):
    return {
        **counts,
        "minimum_score": min(scores) if scores else None,
        "maximum_score": max(scores) if scores else None,
        "average_score": rounded_average(scores),
        "automatic_count": len(automatic),
        "automatic_minimum": min(automatic) if automatic else None,
        "automatic_maximum": max(automatic) if automatic else None,
        "automatic_average": rounded_average(automatic),
        "error_stats": [{"code": code, "label": ERROR_LABELS[code], "count": count}
                        for code, count in sorted(errors.items(), key=lambda pair: (-pair[1], pair[0]))],
    }


def error_codes(analysis):
    codes = {warning.get("code") for warning in analysis.warnings}
    if analysis.missing or "required_concepts" in codes:
        codes.add("missing_concepts")
    codes &= ERROR_LABELS.keys()
    if not codes and analysis.category == Category.LOW_MATCH:
        codes.add("low_match")
    elif not codes and analysis.category == Category.NEEDS_REVIEW:
        codes.add("partial_match")
    return codes


def performance_report(db, actor, *, course_id=None, student_id=None, group_id=None,
                       q=None, offset=0, limit=25):
    student_view = actor.role == Role.STUDENT
    if student_view and student_id is not None and student_id != actor.id:
        missing()
    if course_id is not None:
        get_course(db, actor, course_id)
    cohort_query = (
        select(CourseMembership.student_id, CourseMembership.course_id, Course.name.label("course_name"),
               Course.academic_year, Course.result_visibility, User.full_name.label("student_name"),
               StudentGroup.name.label("group_name"))
        .select_from(CourseMembership)
        .join(Course, Course.id == CourseMembership.course_id)
        .join(User, User.id == CourseMembership.student_id)
        .join(StudentGroup, StudentGroup.id == CourseMembership.group_id)
        .where(Course.id.in_(course_scope(actor, active_only=student_view)),
               CourseMembership.active.is_(True), User.active.is_(True), User.role == Role.STUDENT)
    )
    if student_view:
        cohort_query = cohort_query.where(User.id == actor.id)
    if course_id is not None:
        cohort_query = cohort_query.where(Course.id == course_id)
    if group_id is not None:
        cohort_query = cohort_query.where(CourseMembership.group_id == group_id)
    cohort = cohort_query.cte("performance_cohort")
    buckets = {}
    for row in db.execute(select(cohort)):
        info = row._asdict()
        buckets[(row.student_id, row.course_id)] = {
            **info, "attempts": 0, "latest": {}, "graded": {},
        }
    if student_id is not None and not student_view and not any(key[0] == student_id for key in buckets):
        missing()
    query = (
        select(Submission, Question.course_id, AnalysisResult, TeacherReview)
        .select_from(Submission)
        .join(Question, Question.id == Submission.question_id)
        .join(cohort, and_(cohort.c.student_id == Submission.student_id, cohort.c.course_id == Question.course_id))
    )
    query, latest, review = with_status(query)
    query = (query.outerjoin(AnalysisResult, AnalysisResult.id == latest.c.id)
             .outerjoin(TeacherReview, TeacherReview.id == review.c.id)
             .order_by(Submission.created_at.desc(), Submission.id.desc()))
    for submission, identifier, analysis, reviewed in db.execute(query):
        bucket = buckets[(submission.student_id, identifier)]
        bucket["attempts"] += 1
        bucket["latest"].setdefault(submission.question_id, (submission, analysis, reviewed))
        if reviewed is not None:
            bucket["graded"].setdefault(submission.question_id, (submission, reviewed))
    course_ids = {key[1] for key in buckets}
    published = defaultdict(set)
    for identifier, question_id in db.execute(
        select(Question.course_id, Question.id).where(Question.course_id.in_(course_ids),
                                                     Question.status == QuestionStatus.PUBLISHED)
    ):
        published[identifier].add(question_id)
    final_grades = {
        (grade.student_id, grade.course_id): grade
        for grade in db.scalars(select(CourseGrade).join(
            cohort, and_(cohort.c.student_id == CourseGrade.student_id, cohort.c.course_id == CourseGrade.course_id)
        ))
    }
    rows, all_scores, all_automatic = [], [], []
    for key, bucket in buckets.items():
        hidden = student_view and bucket["result_visibility"] == "hidden"
        grades = {} if hidden else bucket["graded"]
        scores = [review_score(reviewed) for _, reviewed in grades.values()]
        decisions = Counter(reviewed.decision for _, reviewed in grades.values())
        automatic, errors, answers = [], Counter(), []
        for question_id, (submission, analysis, reviewed) in bucket["latest"].items():
            visible = (not hidden and analysis is not None and submission.status == SubmissionStatus.ANALYZED
                       and (not student_view or bucket["result_visibility"] == "automatic"
                            or (reviewed is not None and reviewed.analysis_result_id == analysis.id)))
            if visible:
                automatic.append(round(analysis.final_similarity * 100, 2))
                errors.update(error_codes(analysis))
            graded = grades.get(question_id)
            if student_view or student_id is not None:
                answers.append({
                    "question_id": question_id, "question_text": submission.question_text,
                    "submission_id": submission.id,
                    "graded_submission_id": graded[0].id if graded else None,
                    "status": submission.status,
                    "decision": graded[1].decision if graded else None,
                    "score": review_score(graded[1]) if graded else None,
                    "score_from_legacy_decision": graded[1].score is None if graded else False,
                    "automatic_score": round(analysis.final_similarity * 100, 2) if visible else None,
                    "automatic_category": analysis.category if visible else None,
                })
        grade = None if hidden else final_grades.get(key)
        row = {
            **{name: bucket[name] for name in ["course_id", "course_name", "academic_year", "student_id",
                                              "student_name", "group_name"]},
            **metrics(scores, automatic, errors, attempts=bucket["attempts"],
                      answered_questions=len(bucket["latest"]), reviewed_questions=len(grades),
                      pending_questions=sum(entry[2] is None for entry in bucket["latest"].values()),
                      correct=decisions[Decision.APPROVED], partial=decisions[Decision.PARTIAL],
                      incorrect=decisions[Decision.REJECTED]),
            "available_questions": len(published[key[1]] | bucket["latest"].keys()),
            "rank": None, "results_hidden": hidden,
            "final_grade": {"score": grade.score, "comment": grade.comment, "updated_at": grade.updated_at}
            if grade and grade.score is not None else None,
            "answers": sorted(answers, key=lambda answer: answer["question_id"]),
            "_scores": scores, "_automatic": automatic, "_errors": errors,
        }
        rows.append(row)
    by_course = defaultdict(list)
    for row in rows:
        by_course[row["course_id"]].append(row)
    for group in by_course.values():
        ordered_scores = sorted({row["average_score"] for row in group if row["average_score"] is not None}, reverse=True)
        ranks = {value: index + 1 for index, value in enumerate(ordered_scores)}
        if not student_view:
            for row in group:
                row["rank"] = ranks.get(row["average_score"])
    selected = [row for row in rows if (student_id is None or row["student_id"] == student_id)
                and (not q or q.casefold() in row["student_name"].casefold())]
    selected.sort(key=lambda row: (row["course_name"], row["course_id"],
                                  row["average_score"] is None, -(row["average_score"] or 0),
                                  row["student_name"], row["student_id"]))
    all_errors = Counter()
    for row in selected:
        all_scores.extend(row["_scores"])
        all_automatic.extend(row["_automatic"])
        all_errors.update(row["_errors"])
    count_fields = ["attempts", "answered_questions", "reviewed_questions", "pending_questions",
                    "correct", "partial", "incorrect"]
    summary = {
        **metrics(all_scores, all_automatic, all_errors,
                  **{field: sum(row[field] for row in selected) for field in count_fields}),
        "students": len({row["student_id"] for row in selected}),
        "courses": len({row["course_id"] for row in selected}),
        "course_average": rounded_average([row["average_score"] for row in selected if row["average_score"] is not None]),
        "final_grade_average": rounded_average([row["final_grade"]["score"] for row in selected if row["final_grade"]]),
    }
    for row in rows:
        for key in ["_scores", "_automatic", "_errors"]:
            row.pop(key)
    return {"items": selected[offset:offset + limit], "total": len(selected), "offset": offset,
            "limit": limit, "summary": summary, "scale": 100, "grading_policy": POLICY}

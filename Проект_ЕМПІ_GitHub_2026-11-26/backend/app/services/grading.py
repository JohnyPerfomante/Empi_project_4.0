from app.models import Decision

DEFAULT_REVIEW_SCORES = {Decision.APPROVED: 100.0, Decision.PARTIAL: 50.0, Decision.REJECTED: 0.0}


def review_score(review):
    return float(review.score) if review.score is not None else DEFAULT_REVIEW_SCORES[review.decision]

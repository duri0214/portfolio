from django.urls import include, path

from ai_agent.due_diligence_views import (
    CorporateCandidateView,
    DueDiligenceView,
    InvestigationRetryView,
)
from ai_agent.evaluation_views import EvaluationView

app_name = "agt"

urlpatterns = [
    path("due-diligence/", DueDiligenceView.as_view(), name="due_diligence"),
    path(
        "due-diligence/<str:run_id>/candidates/",
        CorporateCandidateView.as_view(),
        name="corporate_candidates",
    ),
    path(
        "due-diligence/<str:run_id>/retry/",
        InvestigationRetryView.as_view(),
        name="due_diligence_retry",
    ),
    path(
        "due-diligence/<str:run_id>/",
        DueDiligenceView.as_view(),
        name="due_diligence_result",
    ),
    path("evaluation/", EvaluationView.as_view(), name="evaluation"),
    path("", include("ai_agent.game_urls")),
]

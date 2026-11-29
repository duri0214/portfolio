from django.urls import include, path

from ai_agent.due_diligence_views import DueDiligenceView
from ai_agent.evaluation_views import EvaluationView

app_name = "agt"

urlpatterns = [
    path("due-diligence/", DueDiligenceView.as_view(), name="due_diligence"),
    path("dd/", DueDiligenceView.as_view(), name="legacy_investigation"),
    path(
        "due-diligence/<str:run_id>/",
        DueDiligenceView.as_view(),
        name="due_diligence_result",
    ),
    path(
        "dd/<str:run_id>/",
        DueDiligenceView.as_view(),
        name="legacy_investigation_result",
    ),
    path("evaluation/", EvaluationView.as_view(), name="evaluation"),
    path("", include("ai_agent.game_urls")),
]

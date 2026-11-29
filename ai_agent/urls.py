from django.urls import include, path

from ai_agent.dd_views import DueDiligenceView
from ai_agent.evaluation_views import EvaluationView

app_name = "agt"

urlpatterns = [
    path("dd/", DueDiligenceView.as_view(), name="dd"),
    path("dd/<str:run_id>/", DueDiligenceView.as_view(), name="dd_result"),
    path("evaluation/", EvaluationView.as_view(), name="evaluation"),
    path("", include("ai_agent.game_urls")),
]

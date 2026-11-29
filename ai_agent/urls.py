from django.urls import include, path

from ai_agent.evaluation_views import EvaluationView

app_name = "agt"

urlpatterns = [
    path("evaluation/", EvaluationView.as_view(), name="evaluation"),
    path("", include("ai_agent.game_urls")),
]

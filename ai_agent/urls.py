from django.urls import path

from ai_agent.views import EvaluationView, IndexView

app_name = "agt"

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    path("evaluation/", EvaluationView.as_view(), name="evaluation"),
]

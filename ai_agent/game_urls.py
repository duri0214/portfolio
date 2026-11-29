from django.urls import path

from ai_agent.game_views import IndexView

urlpatterns = [path("", IndexView.as_view(), name="index")]

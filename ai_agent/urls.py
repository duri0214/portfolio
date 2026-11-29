from django.urls import include, path

app_name = "agt"

urlpatterns = [path("", include("ai_agent.game_urls"))]

from django.urls import path

from space_game.team.views import TeamView

app_name = "team"
urlpatterns = [path("", TeamView.as_view(), name="index")]

"""Маршруты кампаний и задач."""
from django.urls import path

from . import views

app_name = "campaigns"
urlpatterns = [
    path("", views.CampaignListView.as_view(), name="list"),
    path("new/", views.CampaignCreateView.as_view(), name="create"),
    path("<int:pk>/", views.CampaignDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.CampaignUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.CampaignDeleteView.as_view(), name="delete"),
    path("<int:campaign_pk>/tasks/new/", views.TaskCreateView.as_view(), name="task_create"),
    path("tasks/board/", views.TaskBoardView.as_view(), name="board"),
    path("tasks/<int:pk>/move/", views.task_move, name="task_move"),
    path("tasks/<int:pk>/edit/", views.TaskUpdateView.as_view(), name="task_update"),
    path("tasks/<int:pk>/delete/", views.TaskDeleteView.as_view(), name="task_delete"),
]

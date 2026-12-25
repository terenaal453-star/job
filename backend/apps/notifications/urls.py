from django.urls import path
from . import views

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notifications-list"),
    path("mark-read/", views.NotificationMarkReadView.as_view(), name="notifications-mark-all-read"),
    path("<uuid:pk>/read/", views.NotificationMarkReadView.as_view(), name="notifications-mark-read"),
    path("tasks/", views.AutomationTaskListCreateView.as_view(), name="automation-tasks"),
    path("tasks/<uuid:pk>/", views.AutomationTaskDetailView.as_view(), name="automation-task-detail"),
    path("runs/", views.AutomationRunListView.as_view(), name="automation-runs"),
    path("run-now/", views.AutomationTriggerView.as_view(), name="automation-run-now"),
]

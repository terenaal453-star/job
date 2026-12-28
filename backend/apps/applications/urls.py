from django.urls import path
from . import views

urlpatterns = [
    path("", views.ApplicationListView.as_view(), name="application-list"),
    path("apply/", views.ApplyToJobView.as_view(), name="application-apply"),
    path("excel/download/", views.ExcelWorkbookDownloadView.as_view(), name="application-excel-download"),
    path("excel/refresh/", views.ExcelWorkbookRefreshView.as_view(), name="application-excel-refresh"),
    path("<uuid:pk>/", views.ApplicationDetailView.as_view(), name="application-detail"),
    path("<uuid:pk>/live/", views.ApplicationLiveStatusView.as_view(), name="application-live"),
    path("<uuid:pk>/live/frame/", views.ApplicationLiveFrameView.as_view(), name="application-live-frame"),
    path("<uuid:pk>/live/events/", views.ApplicationLiveEventsView.as_view(), name="application-live-events"),
    path("<uuid:pk>/submit-answers/", views.SubmitApplicationAnswersView.as_view(), name="application-submit-answers"),
    path("<uuid:pk>/confirm-submit/", views.ConfirmSubmitApplicationView.as_view(), name="application-confirm-submit"),
]

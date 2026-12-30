from django.urls import path

from . import admin_views as views

urlpatterns = [
    path("access-logs/", views.AccessLogView.as_view()),
    path("access-logs/<int:pk>/photo/", views.AccessLogPhotoView.as_view()),
    path("inspections/", views.InspectionView.as_view()),
    path("inspections/<int:pk>/review/", views.ReviewView.as_view()),
    path("inspections/<int:pk>/photo/<str:moment>/", views.InspectionPhotoView.as_view()),
    path("summary/", views.SummaryView.as_view()),
    path("rooms/", views.RoomStatusView.as_view()),
    path("rooms/<int:pk>/pi/", views.PiView.as_view()),
    path("rooms/<int:pk>/pi/photo/<int:scan>/", views.PiPhotoView.as_view()),
]

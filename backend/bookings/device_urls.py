from django.urls import path

from . import device_views as views

urlpatterns = [
    path("sync/", views.SyncView.as_view()),
    path("snapshot/", views.SnapshotView.as_view()),
    path("room-photo/", views.RoomPhotoView.as_view()),
]

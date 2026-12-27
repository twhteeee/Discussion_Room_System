from rest_framework.permissions import BasePermission


def is_admin(user):
    return bool(user.is_authenticated and (user.is_staff or user.role == "ADMIN"))


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user)

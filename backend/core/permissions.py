from rest_framework import permissions


class IsOwnerOrAdmin(permissions.BasePermission):
    """Strict object-level ownership check for user-owned resources."""

    def has_object_permission(self, request, view, obj):
        if request.user and request.user.is_staff:
            return True
        if hasattr(obj, "user_id"):
            return obj.user_id == request.user.id
        if hasattr(obj, "profile") and hasattr(obj.profile, "user_id"):
            return obj.profile.user_id == request.user.id
        if hasattr(obj, "owner_id"):
            return obj.owner_id == request.user.id
        return False


class IsCompanyOwnerOrReadOnly(permissions.BasePermission):
    """
    Allow any authenticated user to view companies, but only the user who added
    a company (or staff) can modify or delete it.
    """

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user and request.user.is_staff:
            return True
        return obj.added_by_id is not None and obj.added_by_id == request.user.id

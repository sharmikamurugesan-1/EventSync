from rest_framework.permissions import BasePermission
from apps.permissions.models import EventAssignment, Role


class HasRole(BasePermission):
    """Base DRF permission checking if user holds any of `allowed_roles`."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        roles = getattr(view, "allowed_roles", self.allowed_roles)
        if not roles:
            return True
        return user.has_role(*roles)


class IsSuperAdmin(HasRole):
    allowed_roles = (Role.SUPER_ADMIN,)


class IsAdminOrAbove(HasRole):
    allowed_roles = (Role.SUPER_ADMIN, Role.ADMIN)


class IsOrganizerOrAbove(HasRole):
    allowed_roles = (Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER)


class IsStaffOrAbove(HasRole):
    allowed_roles = (Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF)


class IsVolunteerOrAbove(HasRole):
    allowed_roles = (Role.SUPER_ADMIN, Role.ADMIN, Role.ORGANIZER, Role.STAFF, Role.VOLUNTEER)


def user_can_access_event(user, event_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
        return True
    return EventAssignment.objects.filter(user=user, event_id=event_id).exists()

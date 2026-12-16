from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.permissions.drf_permissions import IsAdminOrAbove
from apps.permissions.models import Role, UserRole

User = get_user_model()


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "name", "description"]


class AssignRoleSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()
    role_name = serializers.ChoiceField(choices=[c[0] for c in Role.CHOICES])


class RoleListView(APIView):
    permission_classes = [IsAdminOrAbove]

    @extend_schema(summary="List all six platform roles", tags=["RBAC"])
    def get(self, request):
        roles = Role.objects.all().order_by("id")
        return Response({"roles": RoleSerializer(roles, many=True).data})


class AssignRoleView(APIView):
    permission_classes = [IsAdminOrAbove]

    @extend_schema(request=AssignRoleSerializer, summary="Assign a role to a user (Admin/Super Admin)", tags=["RBAC"])
    def post(self, request):
        serializer = AssignRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_user = User.objects.filter(id=serializer.validated_data["user_id"]).first()
        if not target_user:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        role_name = serializer.validated_data["role_name"]
        if role_name == Role.SUPER_ADMIN and not request.user.has_role(Role.SUPER_ADMIN):
            log_audit_event(
                action="role_escalation_rejected",
                entity="user",
                entity_id=target_user.public_id,
                result=AuditLog.RESULT_REJECTED,
                user=request.user,
                reason="Non-super_admin attempted to assign super_admin",
                request=request,
            )
            return Response({"error": "Only Super Admin can assign the Super Admin role."}, status=status.HTTP_403_FORBIDDEN)

        role, _ = Role.objects.get_or_create(name=role_name)
        UserRole.objects.get_or_create(
            user=target_user,
            role=role,
            organisation=target_user.organisation,
            defaults={"assigned_by": request.user},
        )
        log_audit_event(
            action="user_role_assigned",
            entity="user",
            entity_id=target_user.public_id,
            result=AuditLog.RESULT_SUCCESS,
            user=request.user,
            metadata={"assigned_role": role_name},
            request=request,
        )
        return Response({"message": f"Role '{role_name}' assigned to {target_user.email}.", "roles": target_user.get_role_names()})

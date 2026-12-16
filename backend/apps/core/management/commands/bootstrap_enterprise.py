from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from apps.permissions.models import Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org

User = get_user_model()


class Command(BaseCommand):
    help = "Seed default organisation, 6 RBAC roles, and 6 local demo accounts."

    def handle(self, *args, **options):
        org = ensure_default_roles_and_org()

        demo_users = [
            ("superadmin@eventsync.local", "Super Admin Demo", Role.SUPER_ADMIN, "SuperAdmin@123", True),
            ("admin@eventsync.local", "Admin Demo", Role.ADMIN, "Admin@123", True),
            ("organizer@eventsync.local", "Organizer Demo", Role.ORGANIZER, "Organizer@123", False),
            ("staff@eventsync.local", "Staff Demo", Role.STAFF, "Staff@123", False),
            ("volunteer@eventsync.local", "Volunteer Demo", Role.VOLUNTEER, "Volunteer@123", False),
            ("participant@eventsync.local", "Participant Demo", Role.PARTICIPANT, "Participant@123", False),
        ]

        created_count = 0
        for email, full_name, role_name, password, is_staff in demo_users:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "organisation": org,
                    "is_email_verified": True,
                    "is_staff": is_staff,
                    "is_superuser": role_name == Role.SUPER_ADMIN,
                    "is_demo": True,
                },
            )
            if created:
                user.set_password(password)
                user.save()
                created_count += 1

            role = Role.objects.get(name=role_name)
            UserRole.objects.get_or_create(user=user, role=role, organisation=org)

        self.stdout.write(self.style.SUCCESS(f"Bootstrap complete. Created {created_count} demo users across 6 roles."))

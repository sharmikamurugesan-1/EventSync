from apps.organisations.models import Organisation
from apps.permissions.models import Role


def ensure_default_roles_and_org() -> Organisation:
    role_descriptions = {
        Role.SUPER_ADMIN: "Complete platform control, security monitoring, global settings, and audit access.",
        Role.ADMIN: "Organisation-level management of events, organisers, staff, volunteers, and analytics.",
        Role.ORGANIZER: "Create and manage assigned events, sessions, speakers, waitlists, and certificates.",
        Role.STAFF: "Assigned event operations, QR check-in, manual lookup, and permitted corrections.",
        Role.VOLUNTEER: "Assigned volunteer tasks, shifts, and restricted check-in operations.",
        Role.PARTICIPANT: "Discover events, register, access QR tickets, attendance history, and certificates.",
    }
    for name, desc in role_descriptions.items():
        Role.objects.get_or_create(name=name, defaults={"description": desc})

    org, _ = Organisation.objects.get_or_create(
        slug="eventsync-default",
        defaults={
            "name": "EventSync Default Organisation",
            "contact_email": "org@eventsync.local",
            "timezone": "Asia/Kolkata",
        },
    )
    return org

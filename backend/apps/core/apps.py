from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _auto_bootstrap_if_empty(sender, **kwargs):
    from django.core.management import call_command
    from apps.events.models import Event
    from apps.permissions.models import Role
    from apps.permissions.services import ensure_default_roles_and_org
    from apps.registrations.models import ImportJob
    from apps.reports.models import GeneratedReport

    try:
        if Role.objects.count() == 0:
            ensure_default_roles_and_org()
        if Event.objects.count() == 0 or ImportJob.objects.count() == 0 or GeneratedReport.objects.count() == 0:
            call_command("bootstrap_enterprise")
    except Exception:
        # Never break migrations if tables are not all created yet
        pass


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"

    def ready(self):
        post_migrate.connect(_auto_bootstrap_if_empty, sender=self)

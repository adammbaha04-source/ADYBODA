from datetime import timedelta
from zoneinfo import ZoneInfo
import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from fleet.models import MaintenanceNotification, MaintenanceSchedule, Membership, PushSubscription


class Command(BaseCommand):
    help = "Create and send daily maintenance reminders."

    def handle(self, *args, **options):
        today = timezone.now().astimezone(ZoneInfo("Africa/Dar_es_Salaam")).date()
        created_count = 0
        push_count = 0
        schedules = MaintenanceSchedule.objects.filter(
            status__in=["scheduled", "in_progress"],
            scheduled_date__lte=today + timedelta(days=3),
        ).select_related("vehicle", "vehicle__owner")

        for item in schedules.iterator():
            days_left = (item.scheduled_date - today).days
            if days_left == 3:
                kind, title = "upcoming", "Service inakaribia"
                body = f"{item.vehicle.name}: {item.title} imepangwa baada ya siku 3 ({item.scheduled_date})."
            elif days_left == 0:
                kind, title = "due_today", "Leo ni siku ya service"
                body = f"{item.vehicle.name}: {item.title} imepangwa kufanyika leo."
            elif days_left < 0:
                kind, title = "overdue", "Service imechelewa"
                body = f"{item.vehicle.name}: {item.title} ilipangwa {item.scheduled_date}; bado haijakamilika."
            else:
                continue

            recipients = {item.vehicle.owner_id: item.vehicle.owner}
            for member in Membership.objects.filter(vehicles=item.vehicle).select_related("user"):
                recipients[member.user_id] = member.user

            for user in recipients.values():
                _, created = MaintenanceNotification.objects.get_or_create(
                    user=user, maintenance=item, kind=kind, event_date=today,
                    defaults={"title": title, "body": body},
                )
                if created:
                    created_count += 1
                    if self._send_push(user, title, body, item.id):
                        push_count += 1

        self.stdout.write(self.style.SUCCESS(
            f"Maintenance reminders created: {created_count}; push messages sent: {push_count}."
        ))

    def _send_push(self, user, title, body, maintenance_id):
        private_key = getattr(settings, "VAPID_PRIVATE_KEY", "")
        if not private_key:
            return False
        from pywebpush import WebPushException, webpush

        sent = False
        for sub in PushSubscription.objects.filter(user=user):
            try:
                webpush(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=json.dumps({"title": title, "body": body, "url": f"/?maintenance={maintenance_id}"}),
                    vapid_private_key=private_key,
                    vapid_claims={"sub": getattr(settings, "VAPID_SUBJECT", "mailto:admin@usafiri360.co.tz")},
                )
                sent = True
            except WebPushException as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):
                    sub.delete()
                else:
                    self.stderr.write(f"Push delivery failed for subscription {sub.pk}: {exc}")
            except Exception as exc:
                self.stderr.write(f"Push delivery failed for subscription {sub.pk}: {exc}")
        return sent

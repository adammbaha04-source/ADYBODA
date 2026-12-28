from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from fleet.models import MaintenanceNotification, MaintenanceSchedule, Membership, Vehicle


class MaintenanceReminderCommandTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="reminder-owner", password="test-password")
        self.manager = User.objects.create_user(username="reminder-manager", password="test-password")
        self.vehicle = Vehicle.objects.create(owner=self.owner, name="Reminder-Bajaj", daily_target=16000)
        member = Membership.objects.create(user=self.manager, business_owner=self.owner, role="manager")
        member.vehicles.add(self.vehicle)

    @patch("fleet.management.commands.send_maintenance_reminders.timezone.now")
    def test_three_day_reminder_goes_to_owner_and_assigned_manager(self, mocked_now):
        today = date(2026, 12, 28)
        mocked_now.return_value = timezone.make_aware(timezone.datetime(2026, 12, 28, 3, 0))
        item = MaintenanceSchedule.objects.create(vehicle=self.vehicle, title="Badili oil", category="oil", scheduled_date=today + timedelta(days=3))
        call_command("send_maintenance_reminders")
        self.assertEqual(MaintenanceNotification.objects.filter(maintenance=item, kind="upcoming").count(), 2)

    @patch("fleet.management.commands.send_maintenance_reminders.timezone.now")
    def test_overdue_reminder_is_daily_and_stops_after_completion(self, mocked_now):
        today = date(2026, 12, 28)
        mocked_now.return_value = timezone.make_aware(timezone.datetime(2026, 12, 28, 3, 0))
        item = MaintenanceSchedule.objects.create(vehicle=self.vehicle, title="Brake check", category="brakes", scheduled_date=today - timedelta(days=1))
        call_command("send_maintenance_reminders")
        call_command("send_maintenance_reminders")
        self.assertEqual(MaintenanceNotification.objects.filter(maintenance=item, kind="overdue").count(), 2)
        mocked_now.return_value = timezone.make_aware(timezone.datetime(2026, 12, 29, 3, 0))
        call_command("send_maintenance_reminders")
        self.assertEqual(MaintenanceNotification.objects.filter(maintenance=item, kind="overdue").count(), 4)
        item.status = "completed"
        item.save(update_fields=["status", "updated_at"])
        mocked_now.return_value = timezone.make_aware(timezone.datetime(2026, 12, 30, 3, 0))
        call_command("send_maintenance_reminders")
        self.assertEqual(MaintenanceNotification.objects.filter(maintenance=item, kind="overdue").count(), 4)

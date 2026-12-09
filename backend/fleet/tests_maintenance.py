from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from fleet.models import MaintenanceSchedule, ServiceRecord, Vehicle


class MaintenanceCompletionTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="maintenance-owner", password="test-password")
        self.vehicle = Vehicle.objects.create(owner=self.owner, name="Bajaj-01", daily_target=16000)
        self.item = MaintenanceSchedule.objects.create(
            vehicle=self.vehicle,
            title="Change engine oil",
            category="oil",
            scheduled_date=date(2026, 12, 10),
            repeat_type="weekly",
            estimated_cost=25000,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        self.complete_url = reverse("maintenance-complete", args=[self.item.pk])

    def test_completion_creates_only_one_service_record_and_next_occurrence(self):
        response = self.client.post(
            self.complete_url,
            {
                "actual_cost": 22000,
                "completed_date": "2026-12-10",
                "create_service_record": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ServiceRecord.objects.filter(vehicle=self.vehicle).count(), 1)
        self.assertEqual(
            MaintenanceSchedule.objects.filter(vehicle=self.vehicle, status="scheduled").count(),
            1,
        )

        repeated = self.client.post(
            self.complete_url,
            {
                "actual_cost": 22000,
                "completed_date": "2026-12-10",
                "create_service_record": True,
            },
            format="json",
        )
        self.assertEqual(repeated.status_code, 400)
        self.assertEqual(ServiceRecord.objects.filter(vehicle=self.vehicle).count(), 1)
        self.assertEqual(MaintenanceSchedule.objects.filter(vehicle=self.vehicle).count(), 2)

    def test_status_cannot_be_changed_through_patch(self):
        response = self.client.patch(
            reverse("maintenance-detail", args=[self.item.pk]),
            {"status": "completed"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, "scheduled")

    def test_completion_does_not_create_service_record_without_opt_in(self):
        response = self.client.post(
            self.complete_url,
            {"actual_cost": 0, "completed_date": "2026-12-10", "create_service_record": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ServiceRecord.objects.filter(vehicle=self.vehicle).count(), 0)

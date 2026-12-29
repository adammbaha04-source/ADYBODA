from datetime import date
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from fleet.models import Vehicle, Membership, Return

User = get_user_model()


class RolesTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("boss", password="x")
        self.other_owner = User.objects.create_user("boss2", password="x")
        self.v1 = Vehicle.objects.create(owner=self.owner, name="V1", daily_target=16000, working_days_count=6)
        self.v2 = Vehicle.objects.create(owner=self.owner, name="V2", daily_target=16000, working_days_count=6)
        self.foreign = Vehicle.objects.create(owner=self.other_owner, name="X1", daily_target=16000, working_days_count=6)
        self.manager = User.objects.create_user("mgr", password="x")
        self.mgr = Membership.objects.create(user=self.manager, business_owner=self.owner, role="manager")
        self.mgr.vehicles.set([self.v1])
        self.driver = User.objects.create_user("drv", password="x")
        self.drv = Membership.objects.create(user=self.driver, business_owner=self.owner, role="driver", phone="0655")
        self.drv.vehicles.set([self.v2])
        self.r_v2 = Return.objects.create(vehicle=self.v2, day=date(2026, 10, 5), amount=16000)

    def test_owner_sees_all_own_vehicles_only(self):
        self.client.force_authenticate(self.owner)
        ids = [v["id"] for v in self.client.get("/api/vehicles/").data]
        self.assertIn(self.v1.id, ids); self.assertIn(self.v2.id, ids); self.assertNotIn(self.foreign.id, ids)

    def test_manager_sees_only_assigned_vehicle_and_can_record(self):
        self.client.force_authenticate(self.manager)
        ids = [v["id"] for v in self.client.get("/api/vehicles/").data]
        self.assertEqual(ids, [self.v1.id])
        r = self.client.post("/api/returns/", {"vehicle": self.v1.id, "day": "2026-10-06", "amount": 5000}, format="json")
        self.assertEqual(r.status_code, 201)
        r = self.client.post("/api/returns/", {"vehicle": self.v2.id, "day": "2026-10-06", "amount": 5000}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_manager_cannot_create_vehicle_or_team(self):
        self.client.force_authenticate(self.manager)
        r = self.client.post("/api/vehicles/", {"name": "NEW", "daily_target": 1, "working_days_count": 6}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get("/api/team/").status_code, 403)

    def test_driver_sees_only_own_vehicle_and_is_read_only(self):
        self.client.force_authenticate(self.driver)
        ids = [v["id"] for v in self.client.get("/api/vehicles/").data]
        self.assertEqual(ids, [self.v2.id])
        r = self.client.post("/api/returns/", {"vehicle": self.v2.id, "day": "2026-10-06", "amount": 1}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.client.delete(f"/api/returns/{self.r_v2.id}/")
        self.assertEqual(r.status_code, 403)

    def test_driver_confirms_only_own_record_and_manager_cannot(self):
        self.client.force_authenticate(self.driver)
        r = self.client.post(f"/api/returns/{self.r_v2.id}/confirm/")
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.data["confirmed_at"])
        mine_v1 = Return.objects.create(vehicle=self.v1, day=date(2026, 10, 5), amount=1)
        r = self.client.post(f"/api/returns/{mine_v1.id}/confirm/")
        self.assertEqual(r.status_code, 404)
        self.client.force_authenticate(self.manager)
        r = self.client.post(f"/api/returns/{self.r_v2.id}/confirm/")
        self.assertIn(r.status_code, (403, 404))

    def test_owner_creates_separate_manager_and_driver_accounts(self):
        self.client.force_authenticate(self.owner)
        manager_response = self.client.post("/api/team/", {
            "username": "profile_manager", "password": "N3w!ManagerPass2026", "role": "manager",
            "phone": "0711", "vehicles": [],
            "first_name": "Juma", "middle_name": "Amani", "last_name": "Mussa",
            "identity_type": "nida", "identity_number": "19900101-12345-00001-11",
            "residence": "Tunduru", "has_family": True,
            "witness_name": "Asha Mussa", "witness_phone": "0712",
            "witness_nida": "19910101-12345-00001-11", "witness_residence": "Tunduru",
        }, format="json")
        self.assertEqual(manager_response.status_code, 201)
        manager_id = manager_response.data["id"]
        driver_response = self.client.post("/api/team/", {
            "username": "newdrv", "password": "N3w!DriverPass2026", "role": "driver",
            "phone": "0711", "vehicles": [self.v1.id], "manager_profile_id": manager_id,
        }, format="json")
        self.assertEqual(driver_response.status_code, 201)
        u = User.objects.get(username="newdrv")
        self.client.force_authenticate(u)
        me = self.client.get("/api/me/").data
        self.assertEqual(me["role"], "driver")
        self.assertEqual([v["id"] for v in me["vehicles"]], [self.v1.id])
        self.assertNotIn("identity_number", me)
        self.client.force_authenticate(self.owner)
        rows = self.client.get("/api/team/").data
        driver = next(x for x in rows if x["username"] == "newdrv")
        self.assertEqual(driver["full_name"], "Juma Amani Mussa")
        self.assertEqual(driver["identity_number"], "19900101-12345-00001-11")
        self.assertEqual(driver["manager_profile_id"], manager_id)

    def test_assigned_vehicle_is_rejected_for_second_active_driver(self):
        self.client.force_authenticate(self.owner)
        payload = {
            "username": "second_driver", "password": "N3w!DriverPass2026", "role": "driver",
            "phone": "0713", "vehicles": [self.v2.id],
            "first_name": "Ali", "middle_name": "Hassan", "last_name": "Juma",
            "identity_type": "licence", "identity_number": "DL-123456",
            "residence": "Tunduru", "has_family": False,
            "witness_name": "Rehema Ali", "witness_phone": "0714",
            "witness_nida": "NIDA-123", "witness_residence": "Tunduru",
        }
        response = self.client.post("/api/team/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("vehicles", response.data)

    def test_driver_profile_is_visible_to_owner_but_not_driver_me_endpoint(self):
        self.client.force_authenticate(self.owner)
        manager = self.client.post("/api/team/", {
            "username": "profile_owner", "password": "N3w!ManagerPass2026", "role": "manager",
            "phone": "0715", "vehicles": [],
            "first_name": "Peter", "middle_name": "John", "last_name": "Mushi",
            "identity_type": "nida", "identity_number": "NIDA-456",
            "residence": "Moshi", "has_family": True,
            "witness_name": "Grace Mushi", "witness_phone": "0716",
            "witness_nida": "NIDA-789", "witness_residence": "Moshi",
        }, format="json")
        self.assertEqual(manager.status_code, 201)
        created = self.client.post("/api/team/", {
            "username": "profile_driver", "password": "N3w!DriverPass2026", "role": "driver",
            "phone": "0715", "vehicles": [self.v1.id], "manager_profile_id": manager.data["id"],
        }, format="json")
        self.assertEqual(created.status_code, 201)
        listed = self.client.get("/api/team/")
        member = next(x for x in listed.data if x["username"] == "profile_driver")
        self.assertEqual(member["full_name"], "Peter John Mushi")
        self.assertEqual(member["identity_number"], "NIDA-456")
        self.client.force_authenticate(User.objects.get(username="profile_driver"))
        me = self.client.get("/api/me/").data
        self.assertNotIn("identity_number", me)
        self.assertNotIn("witness_nida", me)

    def test_staff_cannot_see_reports_or_personal_expenses(self):
        self.client.force_authenticate(self.driver)
        self.assertEqual(self.client.get("/api/reports/", {"from": "2026-10", "to": "2026-10"}).status_code, 403)
        self.assertEqual(self.client.get("/api/expense-summary/", {"month": "2026-10"}).status_code, 403)


class ManagerSettingsTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("boss3", password="x")
        self.v1 = Vehicle.objects.create(owner=self.owner, name="M1", daily_target=16000, working_days_count=6)
        self.v2 = Vehicle.objects.create(owner=self.owner, name="M2", daily_target=16000, working_days_count=6)
        self.manager = User.objects.create_user("mgr2", password="x")
        self.mgr = Membership.objects.create(user=self.manager, business_owner=self.owner, role="manager")
        self.mgr.vehicles.set([self.v1])
        self.driver = User.objects.create_user("drv3", password="x")
        self.drv = Membership.objects.create(user=self.driver, business_owner=self.owner, role="driver")
        self.drv.vehicles.set([self.v1])

    def test_manager_can_toggle_week5_and_carry_on_assigned_vehicle(self):
        self.client.force_authenticate(self.manager)
        r = self.client.patch(f"/api/vehicles/{self.v1.id}/", {"include_week5": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.v1.refresh_from_db()
        self.assertTrue(self.v1.include_week5)
        r = self.client.post(f"/api/vehicles/{self.v1.id}/carry/", {"month": "2026-10", "carry": False}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("2026-10", r.data["no_carry_months"])

    def test_manager_can_set_week_target_on_assigned_vehicle(self):
        self.client.force_authenticate(self.manager)
        r = self.client.post(f"/api/vehicles/{self.v1.id}/week-plan/",
                             {"month": "2026-10", "week_number": 1, "target": 90000}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_manager_cannot_touch_unassigned_vehicle(self):
        self.client.force_authenticate(self.manager)
        r = self.client.patch(f"/api/vehicles/{self.v2.id}/", {"include_week5": True}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_manager_cannot_delete_vehicle(self):
        self.client.force_authenticate(self.manager)
        r = self.client.delete(f"/api/vehicles/{self.v1.id}/")
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Vehicle.objects.filter(pk=self.v1.id).exists())

    def test_driver_cannot_toggle_week5_or_carry(self):
        self.client.force_authenticate(self.driver)
        r = self.client.patch(f"/api/vehicles/{self.v1.id}/", {"include_week5": True}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f"/api/vehicles/{self.v1.id}/carry/", {"month": "2026-10", "carry": False}, format="json")
        self.assertEqual(r.status_code, 403)

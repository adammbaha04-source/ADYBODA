from django.urls import path
from rest_framework.routers import DefaultRouter
from fleet import views
from fleet.ai_views import InsightsView
from fleet.ai_chart_views import ChartView
from fleet.incident_ai_views import IncidentAnalysisView
from fleet.report_pdf_views import ReportPdfView
from fleet.personal_debts_api import PersonalDebtViewSet
from fleet.maintenance_views import MaintenanceScheduleViewSet
from fleet.kpi_views import EnterpriseKPIView
from fleet.financial_position_api import FinancialPositionSnapshotViewSet, FinancialPositionSummaryView
from fleet.notification_views import MaintenanceNotificationListView, MaintenanceNotificationReadView, PushConfigView, PushSubscriptionView

router = DefaultRouter()
router.register("vehicles", views.VehicleViewSet, basename="vehicle")
router.register("driver-periods", views.DriverPeriodViewSet, basename="driver-period")
router.register("returns", views.ReturnViewSet, basename="return")
router.register("lost-days", views.LostDaysViewSet, basename="lost-days")
router.register("manual-entries", views.ManualLedgerViewSet, basename="manual-entry")
router.register("payment-records", views.PaymentRecordViewSet, basename="payment-record")
router.register("service-records", views.ServiceRecordViewSet, basename="service-record")
router.register("tyre-records", views.TyreRecordViewSet, basename="tyre-record")
router.register("insurance-records", views.InsuranceRecordViewSet, basename="insurance-record")
router.register("personal-expenses", views.PersonalExpenseViewSet, basename="personal-expense")
router.register("challenges", views.ChallengeViewSet, basename="challenge")
router.register("personal-debts", PersonalDebtViewSet, basename="personal-debt")
router.register("maintenance", MaintenanceScheduleViewSet, basename="maintenance")
router.register("downtime", views.DowntimeEventViewSet, basename="downtime")
router.register("driver-reliability-events", views.DriverReliabilityEventViewSet, basename="driver-reliability-event")
router.register("kpi-settings", views.KPISettingViewSet, basename="kpi-setting")
router.register("assets", views.AssetRecordViewSet, basename="asset")
router.register("financial-position", FinancialPositionSnapshotViewSet, basename="financial-position")

urlpatterns = [
    path("financial-position/summary/", FinancialPositionSummaryView.as_view()),
    path("notifications/maintenance/", MaintenanceNotificationListView.as_view()),
    path("notifications/maintenance/<int:pk>/read/", MaintenanceNotificationReadView.as_view()),
    path("push/config/", PushConfigView.as_view()),
    path("push/subscriptions/", PushSubscriptionView.as_view()),
] + router.urls + [
    path("budgets/", views.BudgetPlanView.as_view()),
    path("expense-summary/", views.ExpenseSummaryView.as_view()),
    path("reports/", views.ReportView.as_view()),
    path("kpis/summary/", EnterpriseKPIView.as_view()),
    path("reports/pdf/", ReportPdfView.as_view()),
    path("ai/insights/", InsightsView.as_view()),
    path("ai/chart/", ChartView.as_view()),
    path("monitoring/ai-diagnosis/", IncidentAnalysisView.as_view()),
    path("me/", views.MeProfileView.as_view()),
    path("auth/register/", views.register_owner),
    path("auth/google/", views.google_owner_auth),

    path("challenges/", views.ChallengeViewSet.as_view({"get": "list", "post": "create"})),
    path("challenges/<int:pk>/solve/", views.ChallengeViewSet.as_view({"post": "solve"})),
    path("team/former-drivers/", views.FormerDriversView.as_view()),
    path("team/", views.TeamViewSet.as_view({"get": "list", "post": "create"})),
    path("team/<int:pk>/", views.TeamViewSet.as_view({"patch": "partial_update", "delete": "destroy"})),

    # Health check kwa Cron-job
    path("health/", views.health_check, name="health_check"),
]

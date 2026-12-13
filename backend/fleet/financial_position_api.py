from rest_framework import viewsets
from rest_framework.permissions import BasePermission
from rest_framework import viewsets

from fleet.access import role_of
from fleet.financial_position import FinancialPositionSnapshot
from fleet.financial_position_serializers import FinancialPositionSnapshotSerializer


class FinancialPositionOwnerPermission(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) == "owner")


class FinancialPositionSnapshotViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialPositionSnapshotSerializer
    permission_classes = [FinancialPositionOwnerPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return FinancialPositionSnapshot.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class FinancialPositionSnapshotViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialPositionSnapshotSerializer
    permission_classes = [FinancialPositionOwnerPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return FinancialPositionSnapshot.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

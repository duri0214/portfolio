from django.urls import path

from hospital.views import (
    IndexView,
    ElectionLedgerCreateView,
    ElectionLedgerUpdateView,
    ElectionLedgerDeleteView,
    ElectionLedgerDetailView,
    NurseWorkdayListView,
    NurseWorkdayCreateView,
    NurseWorkdayPatternCreateView,
    NurseWorkdayUpdateView,
    NurseWorkdayDeleteView,
    ExportBillingListView,
    ExportVotingManagementListView,
)

app_name = "hsp"
urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    path("nurse-workdays/", NurseWorkdayListView.as_view(), name="nurse_workday_list"),
    path(
        "nurse-workdays/create/",
        NurseWorkdayCreateView.as_view(),
        name="nurse_workday_create",
    ),
    path(
        "nurse-workdays/pattern/create/",
        NurseWorkdayPatternCreateView.as_view(),
        name="nurse_workday_pattern_create",
    ),
    path(
        "nurse-workdays/<int:pk>/update/",
        NurseWorkdayUpdateView.as_view(),
        name="nurse_workday_update",
    ),
    path(
        "nurse-workdays/<int:pk>/delete/",
        NurseWorkdayDeleteView.as_view(),
        name="nurse_workday_delete",
    ),
    path(
        "election_ledger/create/",
        ElectionLedgerCreateView.as_view(),
        name="election_ledger_create",
    ),
    path(
        "election_ledger/update/<int:pk>/",
        ElectionLedgerUpdateView.as_view(),
        name="election_ledger_update",
    ),
    path(
        "election_ledger/delete/<int:pk>/",
        ElectionLedgerDeleteView.as_view(),
        name="election_ledger_delete",
    ),
    path(
        "election_ledger/<int:pk>/detail/",
        ElectionLedgerDetailView.as_view(),
        name="election_ledger_detail",
    ),
    path(
        "export/billing-list/",
        ExportBillingListView.as_view(),
        name="export_billing_list",
    ),
    path(
        "export/voting-management-list/",
        ExportVotingManagementListView.as_view(),
        name="export_voting_management_list",
    ),
]

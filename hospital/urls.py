from django.urls import path

from hospital.views import (
    IndexView,
    ElectionLedgerCreateView,
    ElectionLedgerUpdateView,
    ElectionLedgerDeleteView,
    ElectionLedgerDetailView,
    NurseWorkdayListView,
    NurseWorkdayCreateView,
    NurseWorkdayScheduleCreateView,
    NurseWorkdayPreferenceToggleView,
    NurseWorkdayUpdateView,
    NurseWorkdayDeleteView,
    NurseMemberListView,
    NurseMemberCreateView,
    NurseMemberUpdateView,
    ExportBillingListView,
    ExportVotingManagementListView,
)

app_name = "hsp"
urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    path("nurse-members/", NurseMemberListView.as_view(), name="nurse_member_list"),
    path(
        "nurse-members/create/",
        NurseMemberCreateView.as_view(),
        name="nurse_member_create",
    ),
    path(
        "nurse-members/<int:pk>/update/",
        NurseMemberUpdateView.as_view(),
        name="nurse_member_update",
    ),
    path("nurse-workdays/", NurseWorkdayListView.as_view(), name="nurse_workday_list"),
    path(
        "nurse-workdays/create/",
        NurseWorkdayCreateView.as_view(),
        name="nurse_workday_create",
    ),
    path(
        "nurse-workdays/generate/",
        NurseWorkdayScheduleCreateView.as_view(),
        name="nurse_workday_schedule_create",
    ),
    path(
        "nurse-workdays/preferences/toggle/",
        NurseWorkdayPreferenceToggleView.as_view(),
        name="nurse_workday_preference_toggle",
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

from calendar import monthrange
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.models import User
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import (
    CreateView,
    FormView,
    ListView,
    UpdateView,
    DeleteView,
    DetailView,
)

from config.settings import MEDIA_ROOT
from hospital.domain.service.nurse_schedule import NurseScheduleSolverService
from hospital.domain.service.export_report import (
    ExportBillingService,
    VotingManagementService,
)
from hospital.forms import (
    ElectionLedgerCreateForm,
    ElectionLedgerUpdateForm,
    NurseMemberForm,
    NurseWorkdayForm,
    NurseScheduleForm,
)
from hospital.models import (
    ElectionLedger,
    Election,
    NurseWorkday,
    NurseWorkdayPreference,
    UserAttribute,
)


def _get_schedule_month(value=None) -> date:
    if isinstance(value, date):
        return value.replace(day=1)
    if value:
        try:
            return datetime.strptime(value, "%Y-%m").date().replace(day=1)
        except ValueError:
            pass
    return timezone.localdate().replace(day=1)


def _get_next_month(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def _schedule_tab_url(month=None) -> str:
    query = {"tab": "schedule"}
    if month:
        query["month"] = _get_schedule_month(month).strftime("%Y-%m")
    return f"{reverse('hsp:index')}?{urlencode(query)}"


class HospitalSuperuserRequiredMixin(UserPassesTestMixin):
    """病院メンバーの管理画面をスーパーユーザーだけに許可する。"""

    raise_exception = True

    def test_func(self):
        return self.request.user.is_superuser


class IndexView(ListView):
    model = ElectionLedger
    template_name = "hospital/index.html"
    paginate_by = 5
    ordering = ["-created_at"]

    def get_queryset(self):
        election = self.request.GET.get("election")
        if election:
            return ElectionLedger.objects.filter(election=election).order_by(
                "-created_at"
            )
        return ElectionLedger.objects.all().order_by("-created_at")

    def get_context_data(self, **kwargs):
        election = self.request.GET.get("election")
        context = super().get_context_data(**kwargs)
        context["elections"] = Election.objects.all()
        context["canExport"] = True if election else False
        context["active_tab"] = (
            "schedule" if self.request.GET.get("tab") == "schedule" else "election"
        )
        month = _get_schedule_month(self.request.GET.get("month"))
        next_month = _get_next_month(month)
        nurses = list(
            User.objects.filter(userAttribute__role=UserAttribute.Role.STAFF)
            .select_related("userAttribute")
            .order_by("first_name", "username")
        )
        context["nurse_count"] = len(nurses)
        workdays = list(
            NurseWorkday.objects.filter(
                work_date__gte=month,
                work_date__lt=next_month,
            )
            .select_related("nurse")
            .order_by("work_date", "nurse__first_name", "nurse__username")
        )
        preferences = NurseWorkdayPreference.objects.filter(
            work_date__gte=month,
            work_date__lt=next_month,
            nurse__in=nurses,
        )
        preference_by_cell = {
            (preference.nurse_id, preference.work_date): preference.preference
            for preference in preferences
        }
        scheduled_cells = {
            (workday.nurse_id, workday.work_date) for workday in workdays
        }
        days = [
            date(month.year, month.month, day)
            for day in range(1, monthrange(month.year, month.month)[1] + 1)
        ]
        weekday_labels = ("月", "火", "水", "木", "金", "土", "日")
        context["schedule_month"] = month.strftime("%Y-%m")
        context["schedule_month_label"] = f"{month.year}年{month.month}月"
        context["previous_schedule_month"] = (
            (month - timedelta(days=1)).replace(day=1).strftime("%Y-%m")
        )
        context["next_schedule_month"] = next_month.strftime("%Y-%m")
        context["schedule_days"] = [
            {
                "date": day,
                "weekday_label": weekday_labels[day.weekday()],
                "is_weekend": day.weekday() >= 5,
            }
            for day in days
        ]
        context["schedule_rows"] = []
        for nurse in nurses:
            cells = []
            for day in days:
                preference = preference_by_cell.get((nurse.pk, day))
                is_scheduled = (nurse.pk, day) in scheduled_cells
                if preference == NurseWorkdayPreference.Preference.DAY_OFF:
                    state = "off"
                    symbol = "×"
                    label = "休み希望"
                    if is_scheduled:
                        label += "・勤務予定あり"
                elif preference == NurseWorkdayPreference.Preference.WORK:
                    state = "preferred-scheduled" if is_scheduled else "preferred"
                    symbol = "○"
                    label = "勤務希望"
                    if is_scheduled:
                        label += "・勤務予定あり"
                elif is_scheduled:
                    state = "scheduled"
                    symbol = ""
                    label = "勤務予定"
                else:
                    state = "empty"
                    symbol = ""
                    label = "希望なし"
                cells.append(
                    {
                        "date": day,
                        "is_weekend": day.weekday() >= 5,
                        "state": state,
                        "symbol": symbol,
                        "label": label,
                    }
                )
            context["schedule_rows"].append({"nurse": nurse, "cells": cells})
        context["workdays"] = workdays
        return context


class ElectionLedgerCreateView(CreateView):
    form_class = ElectionLedgerCreateForm
    template_name = "hospital/election_ledger/create.html"
    success_url = reverse_lazy("hsp:index")


class ElectionLedgerUpdateView(UpdateView):
    model = ElectionLedger
    form_class = ElectionLedgerUpdateForm
    template_name = "hospital/election_ledger/update.html"
    success_url = reverse_lazy("hsp:index")


class ElectionLedgerDeleteView(DeleteView):
    model = ElectionLedger
    template_name = "hospital/election_ledger/delete.html"
    success_url = reverse_lazy("hsp:index")


class ElectionLedgerDetailView(DetailView):
    model = ElectionLedger
    template_name = "hospital/election_ledger/detail.html"


class NurseWorkdayListView(View):
    def get(self, request, *args, **kwargs):
        return HttpResponseRedirect(_schedule_tab_url(request.GET.get("month")))


class NurseWorkdaySuccessUrlMixin:
    def get_success_url(self):
        month = self.request.GET.get("month") or self.request.POST.get("month")
        return _schedule_tab_url(month)


class NurseWorkdayCreateView(NurseWorkdaySuccessUrlMixin, CreateView):
    form_class = NurseWorkdayForm
    template_name = "hospital/nurse_workday/form.html"


class NurseWorkdayScheduleCreateView(FormView):
    form_class = NurseScheduleForm
    template_name = "hospital/nurse_workday/solve.html"

    def get_initial(self):
        initial = super().get_initial()
        initial["month"] = _get_schedule_month(self.request.GET.get("month"))
        return initial

    def dispatch(self, request, *args, **kwargs):
        nurse_count = UserAttribute.objects.filter(
            role=UserAttribute.Role.STAFF
        ).count()
        if nurse_count < 2:
            if nurse_count == 0:
                messages.warning(
                    request,
                    "看護師メンバーが登録されていません。先にメンバーを登録してください。",
                )
            else:
                messages.warning(
                    request,
                    "勤務表の自動作成には看護師メンバーが2人以上必要です。",
                )
            month = request.GET.get("month") or request.POST.get("month")
            return HttpResponseRedirect(_schedule_tab_url(month))
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return _schedule_tab_url(self.schedule_month)

    def form_valid(self, form):
        month = form.cleaned_data["month"]
        next_month = _get_next_month(month)
        nurses = list(
            User.objects.filter(userAttribute__role=UserAttribute.Role.STAFF)
            .select_related("userAttribute")
            .order_by("first_name", "username")
        )
        if len(nurses) < 2:
            form.add_error(
                None,
                "勤務表の自動作成には看護師メンバーが2人以上必要です。",
            )
            return self.form_invalid(form)

        required_nurses = form.cleaned_data["required_nurses_per_workday"]
        if required_nurses > len(nurses):
            form.add_error(
                "required_nurses_per_workday",
                "1日に必要な人数は、登録されている看護師数以下にしてください。",
            )
            return self.form_invalid(form)

        preferences = NurseWorkdayPreference.objects.filter(
            nurse__in=nurses,
            work_date__gte=month,
            work_date__lt=next_month,
        )
        day_off_preferences = {
            (preference.nurse_id, preference.work_date)
            for preference in preferences
            if preference.preference == NurseWorkdayPreference.Preference.DAY_OFF
        }
        work_preferences = {
            (preference.nurse_id, preference.work_date)
            for preference in preferences
            if preference.preference == NurseWorkdayPreference.Preference.WORK
        }
        preferred_dates = {work_date for _, work_date in work_preferences}
        candidate_dates = form.get_work_dates(preferred_dates)
        work_dates = candidate_dates
        if not work_dates:
            form.add_error(
                None,
                "勤務対象日がありません。基本勤務曜日を選ぶか、勤務希望日を指定してください。",
            )
            return self.form_invalid(form)

        maximum_consecutive_limit = max(
            nurse.userAttribute.max_consecutive_workdays for nurse in nurses
        )
        context_start = month - timedelta(days=maximum_consecutive_limit)
        context_end = next_month + timedelta(days=maximum_consecutive_limit)
        fixed_workdays = set(
            NurseWorkday.objects.filter(
                nurse__in=nurses,
                work_date__gte=context_start,
                work_date__lt=context_end,
            )
            .exclude(work_date__gte=month, work_date__lt=next_month)
            .values_list("nurse_id", "work_date")
        )
        assignments = NurseScheduleSolverService.solve(
            [nurse.pk for nurse in nurses],
            work_dates,
            required_nurses,
            day_off_preferences,
            work_preferences,
            experience_years={
                nurse.pk: nurse.userAttribute.experience_years for nurse in nurses
            },
            minimum_experience_years=form.cleaned_data["minimum_experience_years"],
            minimum_experienced_nurses_per_workday=form.cleaned_data[
                "minimum_experienced_nurses_per_workday"
            ],
            nurses_requiring_supervision={
                nurse.pk for nurse in nurses if nurse.userAttribute.requires_supervision
            },
            nurses_can_supervise={
                nurse.pk
                for nurse in nurses
                if nurse.userAttribute.can_supervise_new_staff
            },
            contract_work_ratios={
                nurse.pk: nurse.userAttribute.contract_work_ratio for nurse in nurses
            },
            max_consecutive_workdays={
                nurse.pk: nurse.userAttribute.max_consecutive_workdays
                for nurse in nurses
            },
            fixed_workdays=fixed_workdays,
        )
        if assignments is None:
            form.add_error(
                None,
                "休み希望と必要人数が両立しません。または経験者・指導者の配置、連続勤務上限を満たせません。条件を見直してください。",
            )
            return self.form_invalid(form)

        with transaction.atomic():
            NurseWorkday.objects.filter(
                nurse__in=nurses,
                work_date__gte=month,
                work_date__lt=next_month,
            ).delete()
            NurseWorkday.objects.bulk_create(
                [
                    NurseWorkday(nurse_id=nurse_id, work_date=work_date)
                    for nurse_id, work_date in assignments
                ]
            )
        self.schedule_month = month
        messages.success(
            self.request,
            f"{month.year}年{month.month}月の勤務表を作成しました。{len(work_dates)}日 × {required_nurses}人 = {len(assignments)}件です。",
        )
        return super().form_valid(form)


class NurseMemberListView(HospitalSuperuserRequiredMixin, ListView):
    """登録済み看護師と勤務条件の一覧を表示する。"""

    model = UserAttribute
    template_name = "hospital/nurse_member/list.html"
    context_object_name = "members"

    def get_queryset(self):
        return (
            UserAttribute.objects.filter(role=UserAttribute.Role.STAFF)
            .select_related("user")
            .order_by("user__first_name", "user__username")
        )


class NurseMemberCreateView(HospitalSuperuserRequiredMixin, CreateView):
    """氏名と勤務条件を入力して看護師メンバーを登録する。"""

    form_class = NurseMemberForm
    template_name = "hospital/nurse_member/form.html"
    success_url = reverse_lazy("hsp:nurse_member_list")

    def form_valid(self, form):
        with transaction.atomic():
            user = User(
                username=f"hospital-nurse-{uuid4().hex}",
                first_name=form.cleaned_data["name"],
                is_active=False,
            )
            user.set_unusable_password()
            user.save()
            member = form.save(commit=False)
            member.user = user
            member.role = UserAttribute.Role.STAFF
            member.address = ""
            member.date_of_birth = None
            member.save()
            self.object = member

        messages.success(self.request, "看護師メンバーを登録しました。")
        return HttpResponseRedirect(self.get_success_url())


class NurseMemberUpdateView(HospitalSuperuserRequiredMixin, UpdateView):
    """看護師メンバーの氏名と勤務条件を更新する。"""

    model = UserAttribute
    form_class = NurseMemberForm
    template_name = "hospital/nurse_member/form.html"
    success_url = reverse_lazy("hsp:nurse_member_list")

    def get_queryset(self):
        return UserAttribute.objects.filter(
            role=UserAttribute.Role.STAFF
        ).select_related("user")

    def form_valid(self, form):
        with transaction.atomic():
            user = form.instance.user
            user.first_name = form.cleaned_data["name"]
            user.last_name = ""
            user.save(update_fields=["first_name", "last_name"])
            response = super().form_valid(form)

        messages.success(self.request, "看護師メンバーの情報を更新しました。")
        return response


class NurseWorkdayPreferenceToggleView(View):
    def post(self, request, *args, **kwargs):
        month_value = request.POST.get("month")
        try:
            month = datetime.strptime(month_value, "%Y-%m").date()
            nurse_id, date_value = request.POST.get("cell", "").split(":", 1)
            nurse_id = int(nurse_id)
            work_date = date.fromisoformat(date_value)
        except (TypeError, ValueError):
            messages.error(
                request, "勤務希望を更新できませんでした。月と日付を確認してください。"
            )
            return HttpResponseRedirect(_schedule_tab_url())

        if (work_date.year, work_date.month) != (month.year, month.month):
            messages.error(request, "選択した日付が勤務表の月に含まれていません。")
            return HttpResponseRedirect(_schedule_tab_url(month))

        nurse = User.objects.filter(
            pk=nurse_id,
            userAttribute__role=UserAttribute.Role.STAFF,
        ).first()
        if nurse is None:
            messages.error(request, "看護師が見つかりません。")
            return HttpResponseRedirect(_schedule_tab_url(month))

        preference = NurseWorkdayPreference.objects.filter(
            nurse=nurse, work_date=work_date
        ).first()
        if preference is None:
            NurseWorkdayPreference.objects.create(
                nurse=nurse,
                work_date=work_date,
                preference=NurseWorkdayPreference.Preference.DAY_OFF,
            )
        elif preference.preference == NurseWorkdayPreference.Preference.DAY_OFF:
            preference.preference = NurseWorkdayPreference.Preference.WORK
            preference.save(update_fields=["preference"])
        else:
            preference.delete()

        return HttpResponseRedirect(_schedule_tab_url(month))


class NurseWorkdayUpdateView(NurseWorkdaySuccessUrlMixin, UpdateView):
    model = NurseWorkday
    form_class = NurseWorkdayForm
    template_name = "hospital/nurse_workday/form.html"


class NurseWorkdayDeleteView(NurseWorkdaySuccessUrlMixin, DeleteView):
    model = NurseWorkday
    template_name = "hospital/nurse_workday/delete.html"


class ExportBillingListView(View):
    @staticmethod
    def get(request, *args, **kwargs):
        election_id = request.GET.get("election", None)
        if not election_id:
            return HttpResponse("Election ID not provided", status=400)
        service = ExportBillingService(temp_folder=MEDIA_ROOT / "hospital/temp")
        return service.export(election_id)


class ExportVotingManagementListView(View):
    @staticmethod
    def get(request, *args, **kwargs):
        election_id = request.GET.get("election", None)
        if not election_id:
            return HttpResponse("Election ID not provided", status=400)
        service = VotingManagementService(temp_folder=MEDIA_ROOT / "hospital/temp")
        return service.export(election_id)

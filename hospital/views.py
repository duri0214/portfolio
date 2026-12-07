from datetime import timedelta

from django.contrib import messages
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse, reverse_lazy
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
    NurseWorkdayForm,
    NurseScheduleForm,
)
from hospital.models import ElectionLedger, Election, NurseWorkday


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
        context["workdays"] = NurseWorkday.objects.select_related("nurse").order_by(
            "work_date", "nurse__username"
        )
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
        return HttpResponseRedirect(f"{reverse('hsp:index')}?tab=schedule")


class NurseWorkdayCreateView(CreateView):
    form_class = NurseWorkdayForm
    template_name = "hospital/nurse_workday/form.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")


class NurseWorkdayScheduleCreateView(FormView):
    form_class = NurseScheduleForm
    template_name = "hospital/nurse_workday/solve.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")

    def form_valid(self, form):
        nurses = list(form.cleaned_data["nurses"])
        work_dates = form.get_work_dates()
        start_date = form.cleaned_data["start_date"]
        if NurseWorkday.objects.filter(
            nurse__in=nurses,
            work_date__gte=start_date,
            work_date__lt=start_date + timedelta(days=14),
        ).exists():
            form.add_error(
                None,
                "選択した看護師には、この2週間の勤務予定があります。既存の予定を確認してください。",
            )
            return self.form_invalid(form)

        required_nurses = form.cleaned_data["required_nurses_per_workday"]
        assignments = NurseScheduleSolverService.solve(
            nurses, work_dates, required_nurses
        )
        if assignments is None:
            form.add_error(
                None,
                "条件を満たす勤務表を作成できませんでした。入力条件を見直してください。",
            )
            return self.form_invalid(form)

        NurseWorkday.objects.bulk_create(
            [
                NurseWorkday(nurse=nurse, work_date=work_date)
                for nurse, work_date in assignments
            ]
        )
        messages.success(
            self.request,
            f"勤務表を作成しました。{len(work_dates)}日 × {required_nurses}人 = {len(assignments)}件です。",
        )
        return super().form_valid(form)


class NurseWorkdayUpdateView(UpdateView):
    model = NurseWorkday
    form_class = NurseWorkdayForm
    template_name = "hospital/nurse_workday/form.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")


class NurseWorkdayDeleteView(DeleteView):
    model = NurseWorkday
    template_name = "hospital/nurse_workday/delete.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")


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

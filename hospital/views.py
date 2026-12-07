from datetime import timedelta

from django.http import HttpResponse
from django.urls import reverse_lazy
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
from hospital.domain.service.export_report import (
    ExportBillingService,
    VotingManagementService,
)
from hospital.forms import (
    ElectionLedgerCreateForm,
    ElectionLedgerUpdateForm,
    NurseWorkdayForm,
    NurseWorkdayPatternForm,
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


class NurseWorkdayListView(ListView):
    model = NurseWorkday
    context_object_name = "workdays"
    template_name = "hospital/nurse_workday/list.html"


class NurseWorkdayCreateView(CreateView):
    form_class = NurseWorkdayForm
    template_name = "hospital/nurse_workday/form.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")


class NurseWorkdayPatternCreateView(FormView):
    form_class = NurseWorkdayPatternForm
    template_name = "hospital/nurse_workday/pattern_form.html"
    success_url = reverse_lazy("hsp:nurse_workday_list")

    def form_valid(self, form):
        nurse = form.cleaned_data["nurse"]
        work_dates = form.get_work_dates()
        start_date = form.cleaned_data["start_date"]
        if NurseWorkday.objects.filter(
            nurse=nurse,
            work_date__gte=start_date,
            work_date__lt=start_date + timedelta(days=14),
        ).exists():
            form.add_error(
                None,
                "この期間には勤務予定があります。既存の予定を確認してから登録してください。",
            )
            return self.form_invalid(form)

        NurseWorkday.objects.bulk_create(
            [NurseWorkday(nurse=nurse, work_date=work_date) for work_date in work_dates]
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

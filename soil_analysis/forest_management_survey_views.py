import csv
import logging

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from soil_analysis.domain.service.forest_management_survey_import import (
    ForestManagementSurveyExtractionService,
    SurveyDocumentAnalysisError,
    normalize_four_digit_date,
    normalize_date_candidate_for_manual_apply,
    suggest_parcel_matches,
)
from soil_analysis.domain.valueobject.forest_management_survey_import import (
    LandRegistryMatchCandidate,
)
from soil_analysis.forms import (
    ForestManagementSurveyForm,
    ForestSurveyDocumentUploadForm,
)
from soil_analysis.models import ForestManagementSurvey, RokunoheLandRegistry

logger = logging.getLogger(__name__)


class RokunoheLandRegistryListView(ListView):
    """六戸登記簿を公開し、管理者には意向調査の対象状況も表示します。"""

    model = RokunoheLandRegistry
    template_name = "soil_analysis/rokunohe_land_registry/list.html"
    context_object_name = "registries"

    def get_queryset(self):
        queryset = RokunoheLandRegistry.objects.all()
        self.selected_survey = None
        if self.request.user.is_superuser:
            queryset = queryset.prefetch_related("forest_survey_parcels__survey")
            survey_id = self.request.GET.get("survey")
            if survey_id:
                try:
                    survey_id = int(survey_id)
                except ValueError as error:
                    raise Http404("意向調査が見つかりません。") from error
                self.selected_survey = get_object_or_404(
                    ForestManagementSurvey, pk=survey_id
                )
                queryset = queryset.filter(
                    forest_management_surveys=self.selected_survey
                )
        return queryset.order_by("id")

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        if self.request.user.is_superuser:
            response["Cache-Control"] = "private, no-store"
        return response

    @staticmethod
    def _to_chobu(area_m2: int) -> str:
        one_tan = 991.736
        one_se = one_tan / 10
        town = int(area_m2 // (one_tan * 10))
        remain_after_town = area_m2 - int(town * one_tan * 10)
        tan = int(remain_after_town // one_tan)
        remain_after_tan = remain_after_town - int(tan * one_tan)
        se = remain_after_tan / one_se
        return f"{town}町 {tan}反 {se:.1f}畝"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        registered_totals = (
            RokunoheLandRegistry.objects.exclude(registered_land_category__isnull=True)
            .exclude(registered_land_category__exact="")
            .values("registered_land_category")
            .annotate(total_m2=Sum("registered_area"))
            .order_by("registered_land_category")
        )
        current_totals = (
            RokunoheLandRegistry.objects.exclude(current_land_category__isnull=True)
            .exclude(current_land_category__exact="")
            .values("current_land_category")
            .annotate(total_m2=Sum("current_area"))
            .order_by("current_land_category")
        )
        context["registered_totals"] = [
            {
                "category": row["registered_land_category"],
                "total_m2": row["total_m2"] or 0,
                "total_ha": (row["total_m2"] or 0) / 10000,
                "total_chobu": self._to_chobu(int(row["total_m2"] or 0)),
            }
            for row in registered_totals
        ]
        context["current_totals"] = [
            {
                "category": row["current_land_category"],
                "total_m2": row["total_m2"] or 0,
                "total_ha": (row["total_m2"] or 0) / 10000,
                "total_chobu": self._to_chobu(int(row["total_m2"] or 0)),
            }
            for row in current_totals
        ]
        context["can_manage_forest_surveys"] = self.request.user.is_superuser
        if self.request.user.is_superuser:
            context["forest_surveys"] = ForestManagementSurvey.objects.all()
            context["selected_survey"] = self.selected_survey
            if self.selected_survey:
                ratio = self.selected_survey.target_ratio_percent
                context["selected_survey_registered_area_ha"] = (
                    self.selected_survey.selected_registered_area_snapshot / 10000
                )
                context["selected_survey_ratio_bar_percent"] = (
                    min(max(ratio, 0), 100) if ratio is not None else 0
                )
        return context


class ForestManagementSurveyAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    """森林経営管理意向調査の画面をスーパーユーザーに限定します。"""

    def test_func(self) -> bool:
        return self.request.user.is_superuser

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


class ForestManagementSurveyFormContextMixin:
    """対象筆選択フォームへ、全筆の表示情報を渡します。"""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context["form"]
        context["land_options"] = form.fields["target_lands"].queryset
        context["selected_target_land_ids"] = form.selected_target_land_ids()
        target_snapshots = {}
        current_forest_area_snapshot = None
        if form.instance.pk:
            target_snapshots = {
                str(land_id): {
                    "registered_area": registered_area,
                    "current_area": current_area,
                }
                for land_id, registered_area, current_area in form.instance.parcels.values_list(
                    "land_registry_id",
                    "registered_area_snapshot",
                    "current_area_snapshot",
                )
            }
            current_forest_area_snapshot = form.instance.current_forest_area_snapshot
        context["survey_snapshot_state"] = {
            "target_parcels": target_snapshots,
            "initial_target_ids": sorted(target_snapshots),
            "current_forest_area": current_forest_area_snapshot,
        }
        return context


class ForestManagementSurveyCreateView(
    ForestManagementSurveyAccessMixin,
    ForestManagementSurveyFormContextMixin,
    CreateView,
):
    """森林経営管理意向調査を登録します。"""

    form_class = ForestManagementSurveyForm
    template_name = "soil_analysis/forest_management_survey/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("upload_form", ForestSurveyDocumentUploadForm())
        return context

    def post(self, request, *args, **kwargs):
        if request.POST.get("action") == "extract":
            self.object = None
            return self._extract_document(request)
        return super().post(request, *args, **kwargs)

    def _extract_document(self, request):
        upload_form = ForestSurveyDocumentUploadForm(request.POST, request.FILES)
        if not upload_form.is_valid():
            return self._render_extraction_form(upload_form)

        document = upload_form.cleaned_data["document"]
        try:
            extraction = ForestManagementSurveyExtractionService().extract_document(
                document_bytes=document.read(),
                content_type=upload_form.document_content_type,
            )
        except SurveyDocumentAnalysisError as error:
            logger.warning(
                "Forest survey document analysis failed: %s", type(error).__name__
            )
            upload_form.add_error(None, str(error))
            return self._render_extraction_form(upload_form)

        survey_form = self.form_class(
            initial={
                "name": extraction.name.value or "",
                "issuer": extraction.issuer.value or "",
                "issued_on": normalize_four_digit_date(extraction.issued_on.value),
                "response_deadline": normalize_four_digit_date(
                    extraction.response_deadline.value
                ),
                "target_lands": [],
            }
        )
        lands = list(survey_form.fields["target_lands"].queryset)
        suggestions = suggest_parcel_matches(
            extraction.parcels,
            [
                LandRegistryMatchCandidate(
                    land_id=land.pk,
                    address=land.address,
                    registered_area=land.registered_area,
                    current_area=land.current_area,
                )
                for land in lands
            ],
        )
        selected_land_ids = [
            suggestion.selected_land_id
            for suggestion in suggestions
            if suggestion.selected_land_id is not None
        ]
        survey_form.initial["target_lands"] = selected_land_ids
        land_by_id = {land.pk: land for land in lands}
        suggested_parcels = [
            {
                "candidate": suggestion.candidate,
                "message": suggestion.review_message,
                "selected_land_id": suggestion.selected_land_id,
                "land_candidates": [
                    {
                        "land": land_by_id[land_id],
                        "area_conflict": land_id in suggestion.area_conflict_land_ids,
                    }
                    for land_id in suggestion.matching_land_ids
                ],
            }
            for suggestion in suggestions
        ]
        extraction_review = [
            {"label": "調査名", "candidate": extraction.name},
            {"label": "発行元", "candidate": extraction.issuer},
            {
                "label": "発行日",
                "candidate": extraction.issued_on,
                "normalized": normalize_four_digit_date(extraction.issued_on.value),
                "apply_value": normalize_date_candidate_for_manual_apply(
                    extraction.issued_on.value
                ),
                "field_name": "issued_on",
                "is_date": True,
            },
            {
                "label": "回答期限",
                "candidate": extraction.response_deadline,
                "normalized": normalize_four_digit_date(
                    extraction.response_deadline.value
                ),
                "apply_value": normalize_date_candidate_for_manual_apply(
                    extraction.response_deadline.value
                ),
                "field_name": "response_deadline",
                "is_date": True,
            },
        ]
        context = self.get_context_data(
            form=survey_form,
            upload_form=ForestSurveyDocumentUploadForm(),
            extraction_review=extraction_review,
            suggested_parcels=suggested_parcels,
        )
        return self.render_to_response(context)

    def _render_extraction_form(self, upload_form):
        context = self.get_context_data(
            form=self.form_class(),
            upload_form=upload_form,
        )
        return self.render_to_response(context)

    def get_success_url(self) -> str:
        return f"{reverse('soil:rokunohe_land_registry')}?survey={self.object.pk}"


class ForestManagementSurveyUpdateView(
    ForestManagementSurveyAccessMixin,
    ForestManagementSurveyFormContextMixin,
    UpdateView,
):
    """森林経営管理意向調査の基本情報と対象筆を修正します。"""

    model = ForestManagementSurvey
    form_class = ForestManagementSurveyForm
    template_name = "soil_analysis/forest_management_survey/form.html"

    def get_success_url(self) -> str:
        return f"{reverse('soil:rokunohe_land_registry')}?survey={self.object.pk}"


class ForestManagementSurveyCsvView(ForestManagementSurveyAccessMixin, View):
    """選択した調査の有効な座標を Google マイマップ用 CSV で返します。"""

    def get(self, request, *args, **kwargs):
        survey = get_object_or_404(ForestManagementSurvey, pk=kwargs["pk"])
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="forest-management-survey-{survey.pk}.csv"'
        )
        response["Cache-Control"] = "private, no-store"
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(("地番/名称", "緯度", "経度", "登記面積(㎡)"))
        parcels = survey.parcels.order_by("address_snapshot", "id")
        for parcel in parcels:
            coordinates = parcel.coordinate_components
            if coordinates is None:
                continue
            writer.writerow(
                (
                    parcel.address_snapshot,
                    coordinates[0],
                    coordinates[1],
                    parcel.registered_area_snapshot,
                )
            )
        return response

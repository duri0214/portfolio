import dataclasses
import glob
import io
import json
import logging
import os
import re
import shutil
import xml.etree.ElementTree as et
from pathlib import Path
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import UploadedFile
from django.core.management import call_command
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Prefetch, Sum, Value, When
from django.http import (
    HttpResponse,
    HttpResponseRedirect,
    JsonResponse,
    StreamingHttpResponse,
    Http404,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import (
    ListView,
    CreateView,
    DetailView,
    DeleteView,
    TemplateView,
    FormView,
    UpdateView,
)
import requests
from openpyxl import Workbook, load_workbook

from lib.geo.valueobject.coord import GoogleMapsCoord, XarvioCoord
from lib.geo.yahoo_geocoder import ForwardGeocoderService, ReverseGeocoderService
from lib.zipfileservice import ZipFileService
from soil_analysis.domain.repository.chemical_import_error import (
    ChemicalImportErrorRepository,
)
from soil_analysis.domain.repository.chemical_measurement import (
    SoilChemicalMeasurementRepository,
)
from soil_analysis.domain.repository.company import CompanyRepository
from soil_analysis.domain.repository.hardness_import_error import (
    HardnessImportErrorRepository,
)
from soil_analysis.domain.repository.hardness_measurement import (
    SoilHardnessMeasurementRepository,
)
from soil_analysis.domain.repository.land import LandRepository
from soil_analysis.domain.repository.land_block import LandBlockRepository
from soil_analysis.domain.repository.land_ledger import LandLedgerRepository
from soil_analysis.domain.repository.land_review import LandReviewRepository
from soil_analysis.domain.repository.land_review_template import (
    LandReviewTemplateRepository,
)
from soil_analysis.domain.repository.municipality_soil import (
    MunicipalitySoilRepository,
)
from soil_analysis.domain.service.chemical_import_service import (
    ChemicalImportService,
)
from soil_analysis.domain.service.hardness_import_service import (
    HardnessImportService,
)
from soil_analysis.domain.service.hardness_measurement_service import (
    HardnessMeasurementService,
)
from soil_analysis.domain.service.hardness_plot_generation import (
    HardnessPlotGenerationService,
)
from soil_analysis.domain.service.agricultural_statistics import (
    AgriculturalStatisticsService,
)
from soil_analysis.domain.service.ja_financial_structure import (
    JaFinancialStructureService,
)
from soil_analysis.domain.service.kml import KmlService
from soil_analysis.domain.service.rain_price_simulation import (
    COORDINATES,
    is_uniquely_favorable,
    simulate,
)
from soil_analysis.domain.service.prefecture_commercial_area import (
    PrefectureCommercialAreaService,
)
from soil_analysis.domain.service.soil_map_import import (
    SoilMapImportError,
    SoilMapImportService,
)
from soil_analysis.domain.service.municipality_boundary_import import (
    MunicipalityBoundaryImportError,
    MunicipalityBoundaryImportService,
)
from soil_analysis.domain.service.municipality_soil_aggregation import (
    MunicipalitySoilAggregationError,
    MunicipalitySoilAggregationService,
)
from soil_analysis.domain.service.municipality_soil_map import (
    MunicipalitySoilMapService,
)
from soil_analysis.domain.service.shape_import_job import (
    ShapeImportJobError,
    ShapeImportJobService,
)
from soil_analysis.domain.service.photo_processing import PhotoProcessingService
from soil_analysis.domain.service.utm import from_utm, to_utm, zone_for_coordinate
from soil_analysis.domain.service.land_review_comment_generation import (
    LandReviewCommentGenerationService,
)
from soil_analysis.domain.dataprovider.land_review_comment_generator import (
    LandReviewCommentGenerationError,
)
from soil_analysis.domain.valueobject.photo_processing.photo_spot import PhotoSpot
from soil_analysis.domain.valueobject.utm import (
    GeographicCoordinate,
    UtmCoordinate,
    UtmGridZoneDesignator,
)
from soil_analysis.domain.valueobject.report.chemical_assessment import (
    ChemicalAssessmentVO,
)
from soil_analysis.domain.valueobject.report.fields import REPORT_FIELDS
from soil_analysis.domain.valueobject.report.hardness_assessment import (
    HardnessBlockAssessment,
)
from soil_analysis.forms import (
    AgriculturalCompanyUpdateForm,
    CompanyCreateForm,
    CompanyDeleteForm,
    AnalysisInstitutionForm,
    AnalysisInstitutionDeleteForm,
    LandDeleteForm,
    LandCreateForm,
    LandUpdateForm,
    UploadForm,
    ChemicalUploadForm,
    CsvGenerateForm,
    LandLedgerCreateForm,
    LandReviewForm,
    LandReviewTemplateForm,
    MunicipalityBoundaryUploadForm,
    SoilMapUploadForm,
    GeographicToUtmForm,
    UtmToMapForm,
)
from soil_analysis.models import (
    Company,
    CompanyCategory,
    Land,
    SoilChemicalMeasurement,
    LandLedger,
    SoilHardnessMeasurement,
    RouteSuggestImport,
    RokunoheLandRegistry,
    JmaCity,
    JmaRegion,
    JmaPrefecture,
    JmaWeather,
    JmaWarning,
    ShapeImportJob,
    LandReviewTemplate,
)
from soil_analysis.forest_management_survey_views import (
    ForestManagementSurveyCreateView,
    ForestManagementSurveyCsvView,
    ForestManagementSurveyUpdateView,
    RokunoheLandRegistryListView,
)

SAMPLING_TIMES_PER_BLOCK = 5
JMA_REGIONAL_PREFECTURE_NAMES = {
    "01": "北海道",
    "46": "鹿児島県",
    "47": "沖縄県",
}
logger = logging.getLogger(__name__)


class Home(TemplateView):
    template_name = "soil_analysis/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        prefecture_area_dashboard = PrefectureCommercialAreaService.build()
        context["prefecture_area_dashboard"] = prefecture_area_dashboard
        context["commercial_areas"] = prefecture_area_dashboard.areas
        context["commercial_area_map_data"] = prefecture_area_dashboard.map_payload
        context["soil_availability_by_prefecture"] = (
            MunicipalitySoilMapService.build_prefecture_availability()
        )
        return context


class ForestBusinessReportView(TemplateView):
    template_name = "soil_analysis/forest_business_report/report.html"
    material_price_per_m3 = 12_600
    utilization_rate = 0.75
    stock_scenarios_m3_per_ha = (
        {
            "label": "青森県の民有林並み",
            "stock_m3_per_ha": 227,
            "basis": "森林1haあたりの木の量：227m³（県内平均）",
        },
        {
            "label": "全国のスギ人工林並み",
            "stock_m3_per_ha": 427,
            "basis": "10齢級（46〜50年生）の参考値：1haあたり427m³",
        },
    )

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        response["Cache-Control"] = "private, no-store"
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        forest_lands = RokunoheLandRegistry.objects.filter(current_land_category="山林")
        totals = forest_lands.aggregate(
            parcel_count=Count("pk"), current_area_m2=Sum("current_area")
        )
        parcel_count = totals["parcel_count"] or 0
        current_area_m2 = totals["current_area_m2"] or 0
        context["forest_registry_summary"] = {
            "parcel_count": parcel_count,
            "current_area_m2": current_area_m2,
            "current_area_ha": current_area_m2 / 10_000,
            "suppress_details": 0 < parcel_count < 5,
            "available": parcel_count >= 5,
        }
        if parcel_count >= 5 and current_area_m2:
            area_ha = current_area_m2 / 10_000
            context["forest_clearcut_scenarios"] = [
                {
                    **scenario,
                    "standing_volume_m3": round(
                        area_ha * scenario["stock_m3_per_ha"], 1
                    ),
                    "saleable_volume_m3": round(
                        area_ha * scenario["stock_m3_per_ha"] * self.utilization_rate,
                        1,
                    ),
                    "gross_revenue_yen": int(
                        round(
                            area_ha
                            * scenario["stock_m3_per_ha"]
                            * self.utilization_rate
                            * self.material_price_per_m3,
                            -4,
                        )
                    ),
                }
                for scenario in self.stock_scenarios_m3_per_ha
            ]
            context["forest_estimate_assumptions"] = {
                "material_price_per_m3": self.material_price_per_m3,
                "utilization_rate_percent": self.utilization_rate * 100,
            }
        return context


class SoilMapUploadView(LoginRequiredMixin, UserPassesTestMixin, FormView):
    """管理者が全国土壌図を一括取込する画面を提供する。"""

    template_name = "soil_analysis/soil_map/management.html"
    form_class = SoilMapUploadForm
    success_url = reverse_lazy("soil:home")

    def test_func(self):
        """土壌図の更新をスーパーユーザーに限定する。"""
        return self.request.user.is_superuser

    def get_context_data(self, **kwargs):
        """土壌図と市区町村境界を同じ管理画面で扱う。"""
        context = super().get_context_data(**kwargs)
        context["soil_map_form"] = context.pop("form")
        context["boundary_form"] = MunicipalityBoundaryUploadForm()
        return context

    def form_valid(self, form):
        """検証済みのZIPだけを有効な土壌図として切り替える。"""
        uploaded_file = form.cleaned_data["file"]
        try:
            dataset = SoilMapImportService.import_soil_map_from_zip(
                uploaded_file, uploaded_file.name
            )
        except SoilMapImportError as error:
            form.add_error("file", str(error))
            return self.form_invalid(form)

        message = f"{dataset.feature_count:,}件の土壌図を取り込み、日本地図の土壌モードを更新しました。"
        if dataset.excluded_feature_count:
            message += f" 土壌属性が未設定の{dataset.excluded_feature_count:,}件は表示対象から除外しました。"
        messages.success(self.request, message)
        return super().form_valid(form)


class MunicipalityBoundaryUploadView(LoginRequiredMixin, UserPassesTestMixin, FormView):
    """管理者が国土数値情報の市区町村境界を一括取込する画面を提供する。"""

    template_name = "soil_analysis/soil_map/management.html"
    form_class = MunicipalityBoundaryUploadForm
    success_url = reverse_lazy("soil:home")

    def test_func(self):
        """市区町村境界の更新をスーパーユーザーに限定する。"""
        return self.request.user.is_superuser

    def get_context_data(self, **kwargs):
        """境界ZIPの入力エラーも地図データ管理画面に表示する。"""
        context = super().get_context_data(**kwargs)
        context["soil_map_form"] = SoilMapUploadForm()
        context["boundary_form"] = context.pop("form")
        return context

    def form_valid(self, form):
        """検証済みの全国行政区域ZIPだけを有効版に切り替える。"""
        uploaded_file = form.cleaned_data["file"]
        try:
            dataset = MunicipalityBoundaryImportService.import_boundary_from_zip(
                uploaded_file, uploaded_file.name
            )
        except MunicipalityBoundaryImportError as error:
            form.add_error("file", str(error))
            return self.form_invalid(form)

        messages.success(
            self.request,
            f"{dataset.municipality_count:,}市区町村・{dataset.feature_count:,}地物の境界を取り込みました。「土壌構成を再計算」を実行してください。",
        )
        return super().form_valid(form)


class SoilMapManagementContextMixin:
    """地図データ管理画面の取込ジョブと土壌分析への戻り先を組み立てる。"""

    def _import_job(self):
        job_id = self.request.GET.get("import_job")
        if not job_id:
            return None
        return ShapeImportJob.objects.filter(pk=job_id).first()

    def _return_prefecture_id(self) -> int | None:
        raw_prefecture_id = self.request.GET.get("return_prefecture")
        if not raw_prefecture_id or not raw_prefecture_id.isdecimal():
            return None
        prefecture_id = int(raw_prefecture_id)
        return prefecture_id if 1 <= prefecture_id <= 47 else None

    def _return_url(self) -> str | None:
        prefecture_id = self._return_prefecture_id()
        if prefecture_id is None:
            return None
        return (
            f"{reverse('soil:prefecture_detail', kwargs={'prefecture_id': prefecture_id})}"
            "#soil-analysis"
        )

    def _management_url(self, import_job_id=None) -> str:
        query = {}
        if import_job_id:
            query["import_job"] = import_job_id
        prefecture_id = self._return_prefecture_id()
        if prefecture_id is not None:
            query["return_prefecture"] = prefecture_id
        management_url = reverse("soil:soil_map_upload")
        if query:
            return f"{management_url}?{urlencode(query)}"
        return management_url

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["return_prefecture"] = self._return_prefecture_id()
        context["return_url"] = self._return_url()
        soil_dataset, boundary_dataset = (
            MunicipalitySoilAggregationService.get_active_datasets_for_recalculation()
        )
        missing_datasets = []
        if soil_dataset is None:
            missing_datasets.append("全国土壌図")
        if boundary_dataset is None:
            missing_datasets.append("市区町村境界")
        context["missing_recalculation_datasets"] = missing_datasets
        return context


class SoilMapImportJobUploadView(
    SoilMapManagementContextMixin, LoginRequiredMixin, UserPassesTestMixin, FormView
):
    """土壌図ZIPの保存と取込ジョブの開始を担当する。"""

    template_name = "soil_analysis/soil_map/management.html"
    form_class = SoilMapUploadForm

    def test_func(self):
        return self.request.user.is_superuser

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["soil_map_form"] = context.pop("form")
        context["boundary_form"] = MunicipalityBoundaryUploadForm()
        context["import_job"] = self._import_job()
        return context

    def form_valid(self, form):
        try:
            job = ShapeImportJobService.create_job(
                ShapeImportJob.DatasetType.SOIL_MAP, form.cleaned_data["file"]
            )
        except ShapeImportJobError as error:
            form.add_error("file", str(error))
            return self.form_invalid(form)
        messages.success(self.request, "土壌図ZIPの取込ジョブを開始しました。")
        return redirect(self._management_url(import_job_id=job.pk))


class MunicipalityBoundaryImportJobUploadView(
    SoilMapManagementContextMixin, LoginRequiredMixin, UserPassesTestMixin, FormView
):
    """市区町村境界ZIPの保存と取込ジョブの開始を担当する。"""

    template_name = "soil_analysis/soil_map/management.html"
    form_class = MunicipalityBoundaryUploadForm

    def test_func(self):
        return self.request.user.is_superuser

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["soil_map_form"] = SoilMapUploadForm()
        context["boundary_form"] = context.pop("form")
        context["import_job"] = self._import_job()
        return context

    def form_valid(self, form):
        try:
            job = ShapeImportJobService.create_job(
                ShapeImportJob.DatasetType.MUNICIPALITY_BOUNDARY,
                form.cleaned_data["file"],
            )
        except ShapeImportJobError as error:
            form.add_error("file", str(error))
            return self.form_invalid(form)
        messages.success(self.request, "市区町村境界ZIPの取込ジョブを開始しました。")
        return redirect(self._management_url(import_job_id=job.pk))


class ShapeImportJobStepView(LoginRequiredMixin, UserPassesTestMixin, View):
    """Shape ZIP取込ジョブの次の処理単位をJSONで返す。"""

    def test_func(self):
        return self.request.user.is_superuser

    def post(self, request, pk, *args, **kwargs):
        job = get_object_or_404(ShapeImportJob, pk=pk)
        if job.status != ShapeImportJob.Status.COMPLETED:
            job = ShapeImportJobService.process_next_step(job.pk)
        return JsonResponse(self._payload(job))

    @staticmethod
    def _payload(job: ShapeImportJob) -> dict[str, str | int | bool | None]:
        return {
            "status": job.status,
            "phase": job.phase,
            "phase_label": job.get_phase_display(),
            "dataset_type": job.dataset_type,
            "processed_record_count": job.processed_record_count,
            "total_record_count": job.total_record_count,
            "excluded_record_count": job.excluded_record_count,
            "error_message": job.error_message or None,
            "is_processing": job.is_processing,
        }


class MunicipalitySoilAggregationView(
    SoilMapManagementContextMixin, LoginRequiredMixin, UserPassesTestMixin, View
):
    """有効な土壌図と市区町村境界から面積集計を再作成する。"""

    def test_func(self):
        """長時間の面積集計実行をスーパーユーザーに限定する。"""
        return self.request.user.is_superuser

    @staticmethod
    def _redirect_response(request, url):
        """通常送信はリダイレクトし、AJAX送信は遷移先をJSONで返す。"""
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"redirect_url": url})
        return redirect(url)

    def post(self, request, *args, **kwargs):
        """面積集計の進捗を配信し、成功・失敗を画面へ返す。"""
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return self._stream_recalculation(request)

        try:
            municipality_count = (
                MunicipalitySoilAggregationService.recalculate_active_datasets()
            )
        except MunicipalitySoilAggregationError as error:
            messages.error(request, str(error))
            return self._redirect_response(request, self._management_url())
        else:
            messages.success(
                request,
                f"{municipality_count:,}市区町村の土壌面積・構成比を更新しました。",
            )
        return self._redirect_response(
            request, self._return_url() or reverse("soil:home")
        )

    def _stream_recalculation(self, request):
        soil_dataset, boundary_dataset = (
            MunicipalitySoilAggregationService.get_active_datasets_for_recalculation()
        )
        if not soil_dataset or not boundary_dataset:
            missing_datasets = []
            if not soil_dataset:
                missing_datasets.append("全国土壌図")
            if not boundary_dataset:
                missing_datasets.append("市区町村境界データ")
            message = f"再計算に必要なデータがありません: {'、'.join(missing_datasets)}"
            return JsonResponse({"status": "failed", "message": message}, status=400)

        total_count = MunicipalitySoilRepository.get_municipality_count(
            boundary_dataset
        )

        def progress_stream():
            yield json.dumps(
                {
                    "status": "running",
                    "processed_count": 0,
                    "total_count": total_count,
                }
            ) + "\n"
            try:
                for (
                    processed_count,
                    current_total_count,
                ) in MunicipalitySoilAggregationService.recalculate_with_progress(
                    soil_dataset, boundary_dataset
                ):
                    yield json.dumps(
                        {
                            "status": "running",
                            "processed_count": processed_count,
                            "total_count": current_total_count,
                        }
                    ) + "\n"
            except MunicipalitySoilAggregationError as error:
                yield json.dumps(
                    {
                        "status": "failed",
                        "processed_count": 0,
                        "total_count": total_count,
                        "message": str(error),
                    }
                ) + "\n"
            except Exception:
                logging.getLogger(__name__).exception(
                    "市区町村別の土壌構成再計算に失敗しました。"
                )
                yield json.dumps(
                    {
                        "status": "failed",
                        "processed_count": 0,
                        "total_count": total_count,
                        "message": "サーバーエラーで再計算を停止しました。時間をおいて再実行してください。",
                    }
                ) + "\n"
            else:
                success_message = (
                    f"{total_count:,}市区町村の土壌面積・構成比を更新しました。"
                )
                redirect_url = self._return_url() or reverse("soil:home")
                if "#soil-analysis" in redirect_url:
                    redirect_url = redirect_url.replace(
                        "#soil-analysis",
                        f"?soil_recalculated={total_count}#soil-analysis",
                    )
                yield json.dumps(
                    {
                        "status": "completed",
                        "processed_count": total_count,
                        "total_count": total_count,
                        "redirect_url": redirect_url,
                        "message": success_message,
                    }
                ) + "\n"

        response = StreamingHttpResponse(
            progress_stream(), content_type="application/x-ndjson; charset=utf-8"
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class MunicipalitySoilDetailView(TemplateView):
    """市区町村ごとの土壌分類別面積と構成比を表示する。"""

    template_name = "soil_analysis/soil_map/municipality.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        municipality_code = self.kwargs["municipality_code"]
        if not municipality_code.isdigit() or len(municipality_code) != 5:
            raise Http404("Municipality does not exist.")
        municipality_context = MunicipalitySoilMapService.build_municipality_context(
            municipality_code,
            self.request.GET.get("similarity_level"),
        )
        if not municipality_context:
            raise Http404("Municipality does not exist.")
        context.update(municipality_context)
        return context


def _simulation_map_point(prefecture_code):
    """県庁所在地を小さな概略図の座標へ変換する。"""
    latitude, longitude = COORDINATES[prefecture_code - 1]
    return {
        "x": round((longitude - 127) * 20 + 15, 1),
        "y": round((46 - latitude) * 20 + 15, 1),
    }


def _simulation_zoom(origin, target):
    """自県と雨の県が収まる拡大図の表示範囲を返す。"""
    span = max(abs(origin["x"] - target["x"]), abs(origin["y"] - target["y"]))
    padding = max(8, span * 0.2)
    return {
        "x": round(min(origin["x"], target["x"]) - padding, 1),
        "y": round(min(origin["y"], target["y"]) - padding, 1),
        "width": round(abs(origin["x"] - target["x"]) + 2 * padding, 1),
        "height": round(abs(origin["y"] - target["y"]) + 2 * padding, 1),
        "radius": round(max(0.8, span / 50), 1),
    }


class PrefectureDetailView(ListView):
    model = Company
    template_name = "soil_analysis/prefecture/detail.html"
    context_object_name = "companies"

    def get(self, request, *args, **kwargs):
        """再計算完了の件数を通知して、都道府県詳細URLを正規化する。"""
        recalculated_count = request.GET.get("soil_recalculated")
        if (
            recalculated_count
            and recalculated_count.isdecimal()
            and len(recalculated_count) <= 8
        ):
            messages.success(
                request,
                f"{int(recalculated_count):,}市区町村の土壌面積・構成比を更新しました。",
            )
            return redirect(f"{request.path}#soil-analysis")
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        prefecture_id = self.kwargs["prefecture_id"]
        land_queryset = (
            Land.objects.filter(
                jma_city__jma_region__jma_prefecture__code__startswith=(
                    f"{prefecture_id:02d}"
                )
            )
            .select_related("jma_city", "cultivation_type")
            .order_by("name")
        )
        return (
            Company.objects.filter(
                category__name="農業法人",
                land__jma_city__jma_region__jma_prefecture__code__startswith=(
                    f"{prefecture_id:02d}"
                ),
            )
            .prefetch_related(Prefetch("land_set", queryset=land_queryset))
            .distinct()
            .order_by("name")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        prefecture_id = self.kwargs["prefecture_id"]
        prefecture_area_dashboard = PrefectureCommercialAreaService.build()
        area = next(
            (
                area
                for area in prefecture_area_dashboard.areas
                if area.japan_map_code == prefecture_id
            ),
            None,
        )
        if area is None:
            raise Http404("Prefecture does not exist.")

        context["area"] = area
        context["simulation_areas"] = [
            item
            for item in prefecture_area_dashboard.areas
            if item.japan_map_code != prefecture_id
        ]
        target_code = self.request.GET.get("rain_prefecture", "")
        price_text = self.request.GET.get("normal_price", "")
        if target_code or price_text:
            target = next(
                (
                    item
                    for item in context["simulation_areas"]
                    if str(item.japan_map_code) == target_code
                ),
                None,
            )
            if (
                target is None
                or not price_text.isascii()
                or not price_text.isdecimal()
                or len(price_text) > 8
                or not 1 <= int(price_text) <= 10000000
            ):
                context["simulation_error"] = (
                    "雨の都道府県と、1〜10,000,000円の通常価格を入力してください。"
                )
            else:
                context["simulation_target"] = target
                context["simulation_price"] = int(price_text)
                target_point = _simulation_map_point(target.japan_map_code)
                candidates = []
                for crop in area.crop_names:
                    suppliers = []
                    for supplier in prefecture_area_dashboard.areas:
                        if crop not in supplier.crop_names:
                            continue
                        result = simulate(supplier, target, int(price_text))
                        if result:
                            suppliers.append(
                                {
                                    "area": supplier,
                                    "result": result,
                                    "point": _simulation_map_point(
                                        supplier.japan_map_code
                                    ),
                                }
                            )
                    suppliers.sort(
                        key=lambda item: (
                            -item["result"]["rate"],
                            item["area"].japan_map_code,
                        )
                    )
                    candidates.append(
                        {
                            "name": crop,
                            "suppliers": suppliers,
                            "is_favorable": is_uniquely_favorable(
                                suppliers, area.japan_map_code
                            ),
                            "zoom": (
                                _simulation_zoom(suppliers[0]["point"], target_point)
                                if suppliers
                                else None
                            ),
                        }
                    )
                context["crop_candidates"] = candidates
                context["simulation_map_target"] = target_point
                context["simulation_map_points"] = [
                    _simulation_map_point(item.japan_map_code)
                    for item in prefecture_area_dashboard.areas
                ]
        context["sales_opportunity_candidates"] = [
            candidate
            for candidate in prefecture_area_dashboard.all_sales_opportunity_candidates
            if candidate.origin_name == area.prefecture_name
            or candidate.target_name == area.prefecture_name
        ]
        context.update(
            MunicipalitySoilMapService.build_prefecture_context(f"{prefecture_id:02d}")
        )
        return context


class CompanyCreateView(CreateView):
    model = Company
    template_name = "soil_analysis/company/create.html"
    form_class = CompanyCreateForm

    def get_success_url(self):
        return reverse("soil:company_detail", kwargs={"pk": self.object.pk})


class CompanyLandListView(ListView):
    """企業を起点に、登録済みの圃場へ進むための一覧を表示する。"""

    model = Company
    template_name = "soil_analysis/company/list.html"
    context_object_name = "companies"

    def get_queryset(self):
        """圃場が未登録の農業法人も含めて、都道府県コード順に取得する。"""
        lands = Land.objects.select_related("company").order_by(
            "jma_city__jma_region__jma_prefecture__code", "name", "id"
        )
        return (
            Company.objects.filter(category__name="農業法人")
            .prefetch_related(Prefetch("land_set", queryset=lands, to_attr="lands"))
            .order_by("name", "id")
        )


class CompanyDetailView(DetailView):
    model = Company
    template_name = "soil_analysis/company/detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        company_id = self.kwargs["pk"]
        if not company_id:
            raise Http404("Company ID is required.")

        try:
            company = CompanyRepository.get_company_by_id(company_id)
        except Company.DoesNotExist:
            raise Http404("Company does not exist.")

        company_lands = list(
            Land.objects.filter(company_id=company_id).order_by(
                "jma_city__jma_region__jma_prefecture__code", "name", "id"
            )
        )
        context["land_ledger_map"] = LandRepository.get_land_to_ledgers_map(
            company_lands
        )
        context["company"] = company
        context["company_lands"] = company_lands

        return context


class AgriculturalCompanyQuerysetMixin:
    """農業法人だけを対象にする会社管理画面用の共通クエリ。"""

    queryset = Company.objects.filter(category__name="農業法人")

    def get_queryset(self):
        return self.queryset.select_related("category").order_by("name", "id")


class CompanyUpdateView(AgriculturalCompanyQuerysetMixin, UpdateView):
    """農業法人の名称、画像、備考を編集する。"""

    model = Company
    form_class = AgriculturalCompanyUpdateForm
    template_name = "soil_analysis/company/form.html"

    def form_valid(self, form):
        messages.success(self.request, "農業法人を更新しました。")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("soil:company_detail", kwargs={"pk": self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "農業法人を編集"
        return context


class CompanyDeleteView(AgriculturalCompanyQuerysetMixin, View):
    """関連する圃場や台帳を連鎖削除せずに農業法人を削除する。"""

    template_name = "soil_analysis/company/delete.html"

    def get_company(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    @staticmethod
    def _related_counts(company: Company) -> tuple[int, int]:
        land_count = Land.objects.filter(company=company).count()
        ledger_count = LandLedger.objects.filter(land__company=company).count()
        return land_count, ledger_count

    def get(self, request, *args, **kwargs):
        company = self.get_company()
        land_count, ledger_count = self._related_counts(company)
        return self.render_to_response(
            company, land_count, ledger_count, CompanyDeleteForm()
        )

    def post(self, request, *args, **kwargs):
        company = self.get_company()
        land_count, ledger_count = self._related_counts(company)
        form = CompanyDeleteForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(company, land_count, ledger_count, form)

        with transaction.atomic():
            company = get_object_or_404(
                self.get_queryset().select_for_update(), pk=self.kwargs["pk"]
            )
            land_count, ledger_count = self._related_counts(company)
            if land_count or ledger_count:
                form.add_error(
                    None,
                    "関連する圃場または台帳があるため、この農業法人は削除できません。",
                )
                return self.render_to_response(company, land_count, ledger_count, form)
            company.delete()

        messages.success(request, "農業法人を削除しました。")
        return redirect("soil:company_land_list")

    def render_to_response(self, company, land_count, ledger_count, form):
        return render(
            self.request,
            self.template_name,
            {
                "company": company,
                "land_count": land_count,
                "ledger_count": ledger_count,
                "can_delete": not land_count and not ledger_count,
                "form": form,
            },
        )


class AnalysisInstitutionQuerysetMixin:
    """分析機関カテゴリの会社だけを扱うための共通処理。"""

    queryset = Company.objects.filter(category__name="分析機関")

    def get_queryset(self):
        return self.queryset.select_related("category").order_by("name", "id")


class AnalysisInstitutionListView(AnalysisInstitutionQuerysetMixin, ListView):
    """分析機関の一覧と台帳での参照件数を表示する。"""

    template_name = "soil_analysis/analysis_institution/list.html"
    context_object_name = "institutions"

    def get_queryset(self):
        return super().get_queryset().annotate(ledger_count=Count("landledger"))


class AnalysisInstitutionCreateView(CreateView):
    """分析機関カテゴリを固定して、新しい分析機関を登録する。"""

    model = Company
    form_class = AnalysisInstitutionForm
    template_name = "soil_analysis/analysis_institution/form.html"

    def form_valid(self, form):
        category = get_object_or_404(CompanyCategory, name="分析機関")
        form.instance.category = category
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("soil:analysis_institution_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "分析機関を追加"
        context["submit_label"] = "追加する"
        return context


class AnalysisInstitutionUpdateView(AnalysisInstitutionQuerysetMixin, UpdateView):
    """分析機関の名称、画像、備考を編集する。"""

    model = Company
    form_class = AnalysisInstitutionForm
    template_name = "soil_analysis/analysis_institution/form.html"

    def get_success_url(self):
        return reverse("soil:analysis_institution_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "分析機関を編集"
        context["submit_label"] = "保存する"
        return context


class AnalysisInstitutionDeleteView(AnalysisInstitutionQuerysetMixin, View):
    """台帳を別の分析機関へ引き継いでから削除する。"""

    template_name = "soil_analysis/analysis_institution/delete.html"

    def get_institution(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    @staticmethod
    def _ledger_count(institution: Company) -> int:
        return LandLedger.objects.filter(analytical_agency=institution).count()

    def get(self, request, *args, **kwargs):
        institution = self.get_institution()
        ledger_count = self._ledger_count(institution)
        form = AnalysisInstitutionDeleteForm(
            agency=institution, ledger_count=ledger_count
        )
        return self.render_to_response(institution, ledger_count, form)

    def post(self, request, *args, **kwargs):
        institution = self.get_institution()
        ledger_count = self._ledger_count(institution)
        form = AnalysisInstitutionDeleteForm(
            request.POST, agency=institution, ledger_count=ledger_count
        )
        if not form.is_valid():
            return self.render_to_response(institution, ledger_count, form)

        replacement_agency = form.cleaned_data["replacement_agency"]
        with transaction.atomic():
            LandLedger.objects.filter(analytical_agency=institution).update(
                analytical_agency=replacement_agency
            )
            institution.delete()

        if ledger_count:
            messages.success(
                request,
                f"分析機関を削除し、{ledger_count} 件の台帳を「{replacement_agency.name}」へ引き継ぎました。",
            )
        else:
            messages.success(request, "分析機関を削除しました。")
        return redirect("soil:analysis_institution_list")

    def render_to_response(self, institution, ledger_count, form):
        return render(
            self.request,
            self.template_name,
            {
                "institution": institution,
                "ledger_count": ledger_count,
                "form": form,
                "has_replacement_agencies": form.fields[
                    "replacement_agency"
                ].queryset.exists(),
            },
        )


class LandCreateView(CreateView):
    model = Land
    template_name = "soil_analysis/land/create.html"
    form_class = LandCreateForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["company"] = Company(pk=self.kwargs["company_id"])
        return context

    def get_initial(self):
        initial = super().get_initial()
        # URLパラメータから圃場名を事前設定
        suggested_name = self.request.GET.get("suggested_name")
        if suggested_name:
            initial["name"] = suggested_name
        return initial

    def form_valid(self, form):
        form.instance.company_id = self.kwargs["company_id"]
        if form.instance.center:
            # center フィールドの値を正規化（スペースを除去）
            lat, lon = form.instance.center.split(",")
            form.instance.center = ",".join([lat.strip(), lon.strip()])
        return super().form_valid(form)

    def get_success_url(self):
        # suggested_nameがある場合（硬度測定データからの圃場作成）は硬度測定画面に戻る
        suggested_name = self.request.GET.get("suggested_name")
        if suggested_name:
            return reverse("soil:hardness_success")

        # 通常の圃場作成の場合は圃場詳細画面に遷移
        return reverse(
            "soil:land_detail",
            kwargs={"company_id": self.kwargs["company_id"], "pk": self.object.pk},
        )


class LandUpdateView(UpdateView):
    """圃場の所属法人を維持したまま、圃場情報を編集する。"""

    model = Land
    form_class = LandUpdateForm
    template_name = "soil_analysis/land/create.html"

    def get_queryset(self):
        return Land.objects.filter(company_id=self.kwargs["company_id"]).select_related(
            "company", "jma_city__jma_region__jma_prefecture"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "company": self.object.company,
                "is_edit": True,
                "page_title": "圃場を編集",
                "page_description": "圃場情報を編集してください",
                "submit_label": "更新する",
                "cancel_url": reverse(
                    "soil:land_detail",
                    kwargs={
                        "company_id": self.object.company_id,
                        "pk": self.object.pk,
                    },
                ),
            }
        )
        return context

    def get_success_url(self):
        return reverse(
            "soil:land_detail",
            kwargs={"company_id": self.object.company_id, "pk": self.object.pk},
        )


class PrefecturesView(View):

    @staticmethod
    def get(request):
        prefectures = JmaPrefecture.objects.all()
        data = {"prefectures": list(prefectures.values("id", "name"))}
        return JsonResponse(data)


class PrefectureCitiesView(View):
    """
    圃場新規作成時のフォームで prefecture がonChangeした際に非同期で、該当するcityを取得
    """

    @staticmethod
    def get(request, prefecture_id):
        regions = JmaRegion.objects.filter(jma_prefecture__id=prefecture_id)
        cities = JmaCity.objects.filter(jma_region__in=regions)

        data = {"cities": list(cities.values("id", "name"))}
        return JsonResponse(data)


def _parse_center_coordinate(value: str) -> GoogleMapsCoord:
    """緯度,経度形式の入力値を検証して Google Maps 座標へ変換します。"""
    try:
        latitude_text, longitude_text = value.split(",")
        latitude = float(latitude_text.strip())
        longitude = float(longitude_text.strip())
    except (AttributeError, ValueError) as error:
        raise ValueError("中心座標は「緯度,経度」形式で入力してください。") from error

    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("中心座標は有効な緯度と経度で入力してください。")

    return GoogleMapsCoord(latitude=latitude, longitude=longitude)


def _address_prefecture_name(prefecture: JmaPrefecture) -> str:
    """気象庁の地域区分を Yahoo API 用の都道府県名へ正規化します。"""
    return JMA_REGIONAL_PREFECTURE_NAMES.get(prefecture.code[:2], prefecture.name)


def _find_jma_city(
    prefecture_code: str | None, city_name: str | None
) -> JmaCity | None:
    """Yahoo の行政区画名から、対応する気象庁市区町村を取得します。"""
    if city_name is None:
        return None

    cities = JmaCity.objects.select_related("jma_region__jma_prefecture")
    if prefecture_code is not None:
        cities = cities.filter(
            jma_region__jma_prefecture__code__startswith=prefecture_code.zfill(2)
        )

    city = cities.filter(name=city_name).first()
    if city is not None:
        return city

    return next(
        (
            candidate
            for candidate in cities
            if city_name.startswith(candidate.name)
            or candidate.name.startswith(city_name)
        ),
        None,
    )


class LandAddressGeocodingView(View):
    """選択済みの都道府県・市区町村を Yahoo API で代表座標へ変換します。"""

    def post(self, request):
        prefecture_id = request.POST.get("prefecture_id")
        city_id = request.POST.get("city_id")
        city = (
            JmaCity.objects.select_related("jma_region__jma_prefecture")
            .filter(
                pk=city_id,
                jma_region__jma_prefecture_id=prefecture_id,
            )
            .first()
        )
        if city is None:
            return JsonResponse(
                {"message": "都道府県と市区町村を選択してください。"}, status=400
            )

        prefecture = city.jma_region.jma_prefecture
        try:
            coordinate = ForwardGeocoderService.get_coord_from_address(
                f"{_address_prefecture_name(prefecture)}{city.name}"
            )
        except (
            requests.RequestException,
            ValueError,
            AttributeError,
            TypeError,
            et.ParseError,
        ) as error:
            logger.warning(
                "Yahoo API による住所から座標への変換に失敗しました。error_type=%s",
                type(error).__name__,
            )
            return JsonResponse(
                {
                    "message": "座標候補を取得できませんでした。入力内容を確認してから、もう一度お試しください。"
                },
                status=502,
            )

        return JsonResponse({"center": coordinate.to_str()})


class LandCoordinateGeocodingView(View):
    """中心座標を Yahoo API で都道府県・市区町村の選択値へ変換します。"""

    def post(self, request):
        try:
            coordinate = _parse_center_coordinate(request.POST.get("center", ""))
        except ValueError as error:
            return JsonResponse({"message": str(error), "field": "center"}, status=400)

        try:
            ydf = ReverseGeocoderService.get_ydf_from_coord(coordinate)
        except (
            requests.RequestException,
            ValueError,
            AttributeError,
            TypeError,
            et.ParseError,
        ) as error:
            logger.warning(
                "Yahoo API による座標から住所への変換に失敗しました。error_type=%s",
                type(error).__name__,
            )
            return JsonResponse(
                {
                    "message": "都道府県と市区町村を取得できませんでした。入力内容を確認してから、もう一度お試しください。"
                },
                status=502,
            )

        yahoo_prefecture = ydf.feature.prefecture
        yahoo_city = ydf.feature.city
        prefecture_name = (
            yahoo_prefecture.name if yahoo_prefecture is not None else None
        )
        prefecture_code = (
            getattr(yahoo_prefecture, "code", None)
            if yahoo_prefecture is not None
            else None
        )
        city_name = yahoo_city.name if yahoo_city is not None else None
        prefecture = JmaPrefecture.objects.filter(name=prefecture_name).first()
        if prefecture is None and prefecture_code is not None:
            prefecture = JmaPrefecture.objects.filter(
                code__startswith=prefecture_code.zfill(2)
            ).first()
        city = _find_jma_city(prefecture_code, city_name)
        if city is not None:
            prefecture = city.jma_region.jma_prefecture

        if prefecture is None or city is None:
            message = (
                "Yahoo の結果に対応する都道府県または市区町村を取得できませんでした。"
                "該当する選択欄を「選択してください」に戻しました。"
            )
        else:
            message = "中心座標から都道府県と市区町村を設定しました。"

        return JsonResponse(
            {
                "prefecture_id": prefecture.pk if prefecture is not None else None,
                "city_id": city.pk if city is not None else None,
                "message": message,
            }
        )


class LandDetailView(DetailView):
    model = Land
    template_name = "soil_analysis/land/detail.html"

    def get_queryset(self):
        weather_prefetch = Prefetch(
            "jma_city__jma_region__jmaweather_set",
            queryset=JmaWeather.objects.all(),
            to_attr="weathers",
        )
        warning_prefetch = Prefetch(
            "jma_city__jma_region__jmawarning_set",
            queryset=JmaWarning.objects.all(),
            to_attr="warnings",
        )
        land_ledger_prefetch = Prefetch(
            "landledger_set",
            queryset=LandLedger.objects.select_related("land_period", "crop")
            .annotate(
                chemical_measurement_count=Count("soil_chemical_measurement"),
                hardness_measurement_count=Count(
                    "soilhardnessmeasurement", distinct=True
                ),
            )
            .order_by("land_period__year", "sampling_date", "land_period__name", "id"),
            to_attr="ledgers",
        )
        return (
            super()
            .get_queryset()
            .prefetch_related(weather_prefetch, warning_prefetch, land_ledger_prefetch)
        )


class LandDeleteView(View):
    """関連する台帳を連鎖削除せずに圃場を削除する。"""

    template_name = "soil_analysis/land/delete.html"

    def get_queryset(self):
        return Land.objects.filter(company_id=self.kwargs["company_id"]).select_related(
            "company"
        )

    def get_land(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    @staticmethod
    def _ledger_count(land: Land) -> int:
        return LandLedger.objects.filter(land=land).count()

    def get(self, request, *args, **kwargs):
        land = self.get_land()
        ledger_count = self._ledger_count(land)
        return self.render_to_response(land, ledger_count, LandDeleteForm())

    def post(self, request, *args, **kwargs):
        land = self.get_land()
        ledger_count = self._ledger_count(land)
        form = LandDeleteForm(request.POST)
        if ledger_count:
            form.add_error(
                None,
                "関連する台帳があるため、この圃場は削除できません。",
            )
            return self.render_to_response(land, ledger_count, form)
        if not form.is_valid():
            return self.render_to_response(land, ledger_count, form)

        with transaction.atomic():
            land = get_object_or_404(
                self.get_queryset().select_for_update(), pk=self.kwargs["pk"]
            )
            ledger_count = self._ledger_count(land)
            if ledger_count:
                form.add_error(
                    None,
                    "関連する台帳があるため、この圃場は削除できません。",
                )
                return self.render_to_response(land, ledger_count, form)
            company_id = land.company_id
            land.delete()

        messages.success(request, "圃場を削除しました。")
        return redirect("soil:company_detail", pk=company_id)

    def render_to_response(self, land, ledger_count, form):
        return render(
            self.request,
            self.template_name,
            {
                "land": land,
                "company": land.company,
                "ledger_count": ledger_count,
                "can_delete": ledger_count == 0,
                "form": form,
            },
        )


class StandardReportView(ListView):
    """
    化学分析レポート（通知表）の一覧表示

    Attributes:
        model: 使用するモデル
        template_name: 使用するテンプレート名
    """

    model = SoilChemicalMeasurement
    template_name = "soil_analysis/land_report/standard_report.html"

    def get_queryset(self):
        """
        特定の帳簿に紐づく化学分析データを取得する。

        Returns:
            SoilChemicalMeasurement のクエリセット
        """
        land_ledger_id = self.kwargs["land_ledger_id"]
        return super().get_queryset().filter(land_ledger_id=land_ledger_id)

    def get_context_data(self, **kwargs):
        """
        レポート表示に必要なコンテキストデータを生成する。

        Args:
            **kwargs: 追加のコンテキスト引数

        Returns:
            テンプレートに渡すコンテキスト辞書
        """
        context = super().get_context_data(**kwargs)
        land_ledger_id = self.kwargs["land_ledger_id"]

        try:
            land_ledger = LandLedgerRepository.get_with_details(land_ledger_id)
            company = land_ledger.land.company
        except LandLedger.DoesNotExist:
            raise Http404("Land Ledger does not exist.")

        context["company"] = company
        context["land"] = land_ledger.land
        context["land_ledger"] = land_ledger

        # 圃場単位の化学分析データを取得
        context["soil_analysis"] = SoilChemicalMeasurementRepository.get_by_ledger(
            land_ledger
        )

        context["land_scores"] = []
        context["land_review"] = LandReviewRepository.get_by_ledger(land_ledger)
        context["land_scores_dict"] = {}
        context["land_blocks"] = LandBlockRepository.get_all()
        context["report_fields"] = REPORT_FIELDS

        # 化学判定VOの生成
        context["chemical_assessment"] = ChemicalAssessmentVO.from_measurements(
            [context["soil_analysis"]] if context["soil_analysis"] else []
        )

        # 硬度判定VOの生成
        context["hardness_assessment"] = (
            HardnessMeasurementService.get_hardness_assessment(land_ledger)
        )

        context["hardness_thresholds"] = {
            "low": HardnessBlockAssessment.THRESHOLD_LOW,
            "high": HardnessBlockAssessment.THRESHOLD_HIGH,
            "max": HardnessBlockAssessment.MAX_SCALE,
        }

        # グリッドの順序:
        # C3, B3, A3
        # C2, B2, A2
        # C1, B1, A1
        blocks = []
        for row in ["3", "2", "1"]:
            for col in ["C", "B", "A"]:
                name = f"{col}{row}"
                block = next(
                    (b for b in context["land_blocks"] if b.name == name), None
                )
                if block:
                    blocks.append(block)
        context["ordered_blocks"] = blocks

        # ブロックと評価データを紐付け
        context["ordered_blocks_with_assessment"] = [
            {"block": b, "assessment": context["hardness_assessment"].get_block(b.name)}
            for b in blocks
        ]

        return context


class LandReviewContextMixin:
    """URLの企業と一致する台帳だけを評価コメント画面の対象にする。"""

    def get_land_ledger(self) -> LandLedger:
        """URL上の企業に属する対象台帳を取得し、不一致は404として扱う。"""
        return get_object_or_404(
            LandLedger.objects.select_related("land__company", "land_period"),
            pk=self.kwargs["land_ledger_id"],
            land__company_id=self.kwargs["company_id"],
        )

    def get_report_url(self) -> str:
        """対象台帳の通知表へ戻るURLを返す。"""
        return reverse(
            "soil:standard_report",
            kwargs={
                "company_id": self.kwargs["company_id"],
                "land_ledger_id": self.kwargs["land_ledger_id"],
            },
        )


class LandReviewEditView(LoginRequiredMixin, LandReviewContextMixin, View):
    """台帳単位の評価コメントを保存し、GPT下書きも編集可能な状態で表示する。"""

    template_name = "soil_analysis/land_review/form.html"

    def get(self, request, *args, **kwargs):
        land_ledger = self.get_land_ledger()
        review = LandReviewRepository.get_one_by_ledger(land_ledger)
        initial = {}
        if review:
            initial = {"source": review.source, "comment": review.comment}
        form = LandReviewForm(initial=initial, is_superuser=request.user.is_superuser)
        return self.render_to_response(land_ledger, form)

    def post(self, request, *args, **kwargs):
        land_ledger = self.get_land_ledger()
        if request.POST.get("action") == "generate":
            return self.generate_draft(request, land_ledger)

        form = LandReviewForm(request.POST, is_superuser=request.user.is_superuser)
        if not form.is_valid():
            return self.render_to_response(land_ledger, form)

        LandReviewRepository.save(
            land_ledger,
            form.cleaned_data["comment"],
            form.cleaned_data["source"],
        )
        messages.success(request, "評価コメントを保存しました。")
        return redirect(self.get_report_url())

    def generate_draft(self, request, land_ledger: LandLedger):
        """スーパーユーザーだけがGPT下書きを作成し、未保存のフォームへ反映する。"""
        if not request.user.is_superuser:
            raise PermissionDenied(
                "GPT下書きの生成はスーパーユーザーに限定されています。"
            )

        try:
            comment = LandReviewCommentGenerationService.generate(land_ledger)
        except LandReviewCommentGenerationError as error:
            form = LandReviewForm(request.POST, is_superuser=True)
            form.add_error(None, str(error))
            return self.render_to_response(land_ledger, form)

        form = LandReviewForm(
            initial={"source": "gpt", "comment": comment}, is_superuser=True
        )
        messages.info(
            request, "GPT下書きを作成しました。内容を確認してから保存してください。"
        )
        return self.render_to_response(land_ledger, form)

    def render_to_response(self, land_ledger: LandLedger, form: LandReviewForm):
        """台帳の識別情報とフォームを評価コメント画面へ渡す。"""
        return render(
            self.request,
            self.template_name,
            {
                "land_ledger": land_ledger,
                "company": land_ledger.land.company,
                "form": form,
                "report_url": self.get_report_url(),
                "can_generate_gpt": self.request.user.is_superuser,
            },
        )


class LandReviewTemplateListView(LoginRequiredMixin, ListView):
    """評価コメントに利用できる定型文を一覧表示する。"""

    template_name = "soil_analysis/land_review_template/list.html"
    context_object_name = "templates"

    def get_queryset(self):
        return LandReviewTemplateRepository.get_all()


class LandReviewTemplateCreateView(LoginRequiredMixin, CreateView):
    """評価コメント用の定型文を新規作成する。"""

    model = LandReviewTemplate
    form_class = LandReviewTemplateForm
    template_name = "soil_analysis/land_review_template/form.html"

    def get_success_url(self):
        return reverse("soil:land_review_template_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({"page_title": "定型コメントを追加", "submit_label": "追加する"})
        return context


class LandReviewTemplateUpdateView(LoginRequiredMixin, UpdateView):
    """既存の定型評価コメントを編集する。"""

    model = LandReviewTemplate
    form_class = LandReviewTemplateForm
    template_name = "soil_analysis/land_review_template/form.html"

    def get_success_url(self):
        return reverse("soil:land_review_template_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({"page_title": "定型コメントを編集", "submit_label": "保存する"})
        return context


class LandReviewTemplateDeleteView(LoginRequiredMixin, DeleteView):
    """不要になった定型評価コメントを削除する。"""

    model = LandReviewTemplate
    template_name = "soil_analysis/land_review_template/confirm_delete.html"

    def get_success_url(self):
        return reverse("soil:land_review_template_list")


class LandLedgerCreateAjaxView(View):
    """
    帳簿（LandLedger）の新規作成Ajax処理
    Field Group画面から直接新規帳簿を作成する際に使用
    """

    @staticmethod
    def post(request):
        form = LandLedgerCreateForm(request.POST)

        if form.is_valid():
            try:
                # 新規帳簿を作成
                land_ledger = form.save()

                # 成功レスポンス
                response_data = {
                    "success": True,
                    "message": f"帳簿「{land_ledger.land.name} - {land_ledger.land_period.year} {land_ledger.land_period.name}」を作成しました。",
                    "land_ledger": {
                        "id": land_ledger.id,
                        "display_name": f"{land_ledger.land.company.name} - {land_ledger.land.name} ({land_ledger.land_period.year} {land_ledger.land_period.name})",
                    },
                }

                return JsonResponse(response_data)

            except Exception as e:
                return JsonResponse(
                    {
                        "success": False,
                        "message": f"帳簿の作成中にエラーが発生しました: {str(e)}",
                    },
                    status=500,
                )

        else:
            # フォームバリデーションエラー
            errors = []
            for field, error_list in form.errors.items():
                field_label = form.fields[field].label or field
                for error in error_list:
                    errors.append(f"{field_label}: {error}")

            return JsonResponse(
                {"success": False, "message": "エラー：\n" + "\n".join(errors)},
                status=400,
            )

    def get(self, request):
        """
        フォーム表示用データをAjaxで取得
        フォルダ名から圃場を推定する処理も含む
        """
        folder_name = request.GET.get("folder_name", "")

        # フォーム初期化
        form = LandLedgerCreateForm()

        response_data = LandLedgerRepository.get_form_data_for_ajax(folder_name)
        response_data["form_html"] = self._render_form_fields(form)

        return JsonResponse(response_data)

    @staticmethod
    def _render_form_fields(form):
        """フォームフィールドのHTMLを生成（簡易版）"""
        return {
            field_name: {
                "widget_type": field.widget.__class__.__name__,
                "required": field.required,
                "label": field.label,
                "help_text": field.help_text,
            }
            for field_name, field in form.fields.items()
        }


class HardnessUploadView(FormView):
    template_name = "soil_analysis/hardness/form.html"
    form_class = UploadForm
    success_url = reverse_lazy("soil:hardness_success")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["csv_generate_form"] = CsvGenerateForm()
        return context

    def form_valid(self, form):
        # プロット生成フラグのリセット
        self.request.session["hardness_plots_generated"] = False

        # Zipを処理してバッチ実行
        app_name = self.request.resolver_match.app_name
        upload_folder = ZipFileService.handle_uploaded_zip(
            self.request.FILES["file"], app_name
        )
        if os.path.exists(upload_folder):
            upload_folder_path = Path(upload_folder)
            nested_zip_files = [
                zip_path
                for zip_path in upload_folder_path.glob("*.zip")
                if zip_path.name != "uploaded.zip"
            ]
            for nested_zip_path in nested_zip_files:
                ZipFileService.extract_zip_file(nested_zip_path, upload_folder_path)

            # エラーログのクリア
            HardnessImportErrorRepository.delete_all()
            imported_folder_names = set()

            csv_files = glob.glob(
                os.path.join(upload_folder, "**/*.csv"), recursive=True
            )
            for csv_file in csv_files:
                parent_folder = os.path.basename(os.path.dirname(csv_file))
                file_name = os.path.basename(csv_file)

                parse_result = HardnessImportService.parse_csv(csv_file)

                if parse_result.errors:
                    imported_folder_names.add(parent_folder)
                    for error_msg in parse_result.errors:
                        HardnessImportErrorRepository.create(
                            file=file_name,
                            folder=parent_folder,
                            message=error_msg,
                        )
                    continue

                HardnessImportService.save_import_data(parse_result.rows)
                imported_folder_names.update(row.folder for row in parse_result.rows)

            self.request.session["hardness_import_folders"] = sorted(
                imported_folder_names
            )

            try:
                shutil.rmtree(upload_folder)
            except (PermissionError, OSError):
                # ファイル削除エラーは無視して続行
                # OneDriveなどの同期フォルダではこの例外が発生することがある
                pass

        return super().form_valid(form)


class ChemicalUploadView(FormView):
    template_name = "soil_analysis/chemical/form.html"
    form_class = ChemicalUploadForm

    def form_valid(self, form):
        upload_file = self.request.FILES["file"]
        if not upload_file.name.lower().endswith(".xlsx"):
            messages.error(self.request, "xlsxファイルを指定してください。")
            return self.form_invalid(form)

        try:
            workbook = load_workbook(upload_file, data_only=True)
            if len(workbook.sheetnames) != 1:
                messages.error(
                    self.request, "Excelファイルのシート数は1枚にしてください。"
                )
                return self.form_invalid(form)

            worksheet = workbook.active
            parse_result = ChemicalImportService.parse_kawada_worksheet(worksheet)

            if parse_result.errors:
                error_data = []
                for error in parse_result.errors:
                    # エラーメッセージから行番号を抽出(できるだけ)
                    # 形式例: "row=4: 分析番号 2607001 は既に取り込まれています。"
                    row_number = None
                    row_match = re.search(r"row=(\d+)", error)
                    if row_match:
                        row_number = int(row_match.group(1))

                    error_data.append(
                        {"row_number": row_number, "land_name": None, "message": error}
                    )

                with transaction.atomic():
                    ChemicalImportErrorRepository.delete_all()
                    ChemicalImportErrorRepository.bulk_create(error_data)

                # エラーがある場合は、セッションにエラーありのフラグを立てて成功画面へ
                self.request.session["chemical_import_session"] = {
                    "rows": [],
                    "total_rows": 0,
                    "source_file": upload_file.name,
                    "has_error": True,
                }
                return redirect("soil:chemical_success")

            if not parse_result.rows:
                messages.error(self.request, "取り込み対象行がありません。")
                return self.form_invalid(form)

            # セッションに保存
            rows_data = []
            for row in parse_result.rows:
                rows_data.append(
                    {
                        "row_data": dataclasses.asdict(row),
                        "selected_ledger_id": None,
                        "status": "pending",
                    }
                )

            self.request.session["chemical_import_session"] = {
                "rows": rows_data,
                "total_rows": len(rows_data),
                "source_file": upload_file.name,
            }

            return redirect("soil:chemical_success")

        except Exception as e:
            messages.error(self.request, f"取り込み中にエラーが発生しました: {str(e)}")
            return self.form_invalid(form)


class ChemicalAssociationView(TemplateView):
    template_name = "soil_analysis/chemical/association/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        import_session = self.request.session.get("chemical_import_session")
        if not import_session:
            return context

        rows = import_session.get("rows", [])
        confirmed_count = sum(1 for r in rows if r["status"] == "confirmed")

        # 圃場名から候補帳簿を一括取得
        land_names = [row["row_data"]["land_name"] for row in rows]
        suggested_map = ChemicalImportService.get_suggested_ledgers_for_names(
            land_names, base_ledger_id=import_session.get("base_ledger_id")
        )

        # 選択済み帳簿を一括取得してキャッシュ
        selected_ledger_ids = [
            row["selected_ledger_id"] for row in rows if row["selected_ledger_id"]
        ]
        selected_ledgers_map = {}
        if selected_ledger_ids:
            selected_ledgers_map = {
                l.id: l
                for l in LandLedger.objects.select_related(
                    "land", "land__company", "land_period"
                ).filter(id__in=selected_ledger_ids)
            }

        # 表示用に各行の候補帳簿などを付与（セッションは汚さない）
        display_rows = []
        for i, row in enumerate(rows):
            land_name = row["row_data"]["land_name"]
            suggested_ledgers = suggested_map.get(land_name, [])

            # 選択済み帳簿の情報を取得
            selected_ledger = selected_ledgers_map.get(row["selected_ledger_id"])

            display_rows.append(
                {
                    "index": i,
                    "row_number": row["row_data"]["row_number"],
                    "land_name": land_name,
                    "status": row["status"],
                    "suggested_count": len(suggested_ledgers),
                    "selected_ledger": selected_ledger,
                }
            )

        context.update(
            {
                "rows": display_rows,
                "total_rows": import_session.get("total_rows"),
                "confirmed_count": confirmed_count,
                "all_confirmed": confirmed_count == import_session.get("total_rows"),
            }
        )
        return context

    @staticmethod
    def post(request, *args, **kwargs):
        if "btn_save_all" in request.POST:
            import_session = request.session.get("chemical_import_session")
            if not import_session:
                messages.error(
                    request, "セッションが期限切れです。最初からやり直してください。"
                )
                return redirect("soil:chemical_upload")

            rows = import_session.get("rows", [])
            if any(r["status"] != "confirmed" for r in rows):
                messages.error(request, "未確定の行があります。")
                return redirect("soil:chemical_association")

            # 保存実行
            save_data = []
            for r in rows:
                save_data.append(
                    {
                        "row_data": r["row_data"],
                        "land_ledger_id": r["selected_ledger_id"],
                    }
                )

            try:
                source_file = import_session.get("source_file")
                result = ChemicalImportService.save_import_data(
                    save_data, source_file=source_file
                )
                request.session["chemical_import_result"] = result
                # セッションクリア
                del request.session["chemical_import_session"]
                return redirect("soil:chemical_association_success")
            except Exception as e:
                messages.error(request, f"保存中にエラーが発生しました: {str(e)}")
                return redirect("soil:chemical_association")

        return redirect("soil:chemical_association")


class ChemicalUploadSuccessView(TemplateView):
    template_name = "soil_analysis/chemical/success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        import_session = self.request.session.get("chemical_import_session")
        if not import_session:
            return context

        context["has_error"] = import_session.get("has_error", False)
        if context["has_error"]:
            context["errors"] = ChemicalImportErrorRepository.get_all()
            return context

        rows = import_session.get("rows", [])
        context["total_records"] = len(rows)

        summary_map = {}
        for row in rows:
            land_name = row["row_data"].get("land_name") or ""
            if land_name not in summary_map:
                summary_map[land_name] = 0
            summary_map[land_name] += 1

        context["row_summary"] = [
            {"land_name": key, "count": value} for key, value in summary_map.items()
        ]
        return context


class ChemicalAssociationRowView(TemplateView):
    template_name = "soil_analysis/chemical/association/field_row.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        row_index = self.kwargs.get("row_index")
        import_session = self.request.session.get("chemical_import_session")

        if not import_session or row_index >= len(import_session["rows"]):
            raise Http404("Invalid row index")

        row = import_session["rows"][row_index]
        land_name = row["row_data"]["land_name"]

        suggested_ledgers = ChemicalImportService.get_suggested_ledgers(
            land_name, base_ledger_id=import_session.get("base_ledger_id")
        )
        all_ledgers = (
            LandLedger.objects.select_related("land", "land__company", "land_period")
            .exclude(id__in=ChemicalImportService.get_used_ledger_ids())
            .order_by("id")[:200]
        )
        suggested_ids = {ledger.id for ledger in suggested_ledgers}
        fallback_ledgers = [
            ledger for ledger in all_ledgers if ledger.id not in suggested_ids
        ]

        context.update(
            {
                "row_index": row_index,
                "row_data": row["row_data"],
                "selected_ledger_id": row["selected_ledger_id"],
                "suggested_ledgers": suggested_ledgers,
                "fallback_ledgers": fallback_ledgers,
                "total_rows": import_session.get("total_rows"),
            }
        )
        return context

    def post(self, request, *args, **kwargs):
        row_index = self.kwargs.get("row_index")
        import_session = request.session.get("chemical_import_session")

        if not import_session or row_index >= len(import_session["rows"]):
            return redirect("soil:chemical_association")

        ledger_id = request.POST.get("land_ledger")
        if ledger_id:
            if SoilChemicalMeasurement.objects.filter(
                land_ledger_id=ledger_id
            ).exists():
                messages.error(
                    request, "選択した帳簿はすでに化学分析データに紐付いています。"
                )
                return redirect(
                    "soil:chemical_association_field_row", row_index=row_index
                )

            import_session["rows"][row_index]["selected_ledger_id"] = int(ledger_id)
            import_session["rows"][row_index]["status"] = "confirmed"
            request.session.modified = True

            # 次の未確定行へ
            next_row_index = row_index + 1
            if next_row_index < len(import_session["rows"]):
                return redirect(
                    "soil:chemical_association_field_row", row_index=next_row_index
                )
            else:
                return redirect("soil:chemical_association")

        return redirect("soil:chemical_association_field_row", row_index=row_index)


class ChemicalSuccessView(TemplateView):
    template_name = "soil_analysis/chemical/association/success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        result = self.request.session.get("chemical_import_result")
        context["import_errors"] = ChemicalImportErrorRepository.get_all()
        if result:
            context["created_count"] = result.get("created", 0)
            context["updated_count"] = result.get("updated", 0)
            context["total_count"] = context["created_count"] + context["updated_count"]
            context["display_record_count"] = context["total_count"]
            ledger_ids = result.get("ledger_ids", [])
            ledger_summary = []
            if ledger_ids:
                count_by_ledger = {
                    row["land_ledger_id"]: row["total"]
                    for row in SoilChemicalMeasurement.objects.filter(
                        land_ledger_id__in=ledger_ids
                    )
                    .values("land_ledger_id")
                    .annotate(total=Count("id"))
                }

                ledgers = (
                    LandLedger.objects.select_related(
                        "land", "land__company", "land_period"
                    )
                    .prefetch_related(
                        Prefetch(
                            "soil_chemical_measurement",
                            queryset=SoilChemicalMeasurement.objects.all(),
                            to_attr="measurement",
                        )
                    )
                    .filter(id__in=ledger_ids)
                    .order_by(
                        "land__name", "land_period__year", "land_period__name", "id"
                    )
                )

                for ledger in ledgers:
                    ledger_summary.append(
                        {
                            "company_id": ledger.land.company_id,
                            "land_ledger_id": ledger.id,
                            "company_name": ledger.land.company.name,
                            "land_name": ledger.land.name,
                            "period_year": ledger.land_period.year,
                            "period_name": ledger.land_period.name,
                            "total": count_by_ledger.get(ledger.id, 0),
                        }
                    )
            context["ledger_summary"] = ledger_summary
            context["import_datetime"] = timezone.now()
        return context


class HardnessDeleteAllView(View):
    """
    SoilHardnessMeasurementテーブルの全データ削除
    開発・テスト環境での使用を想定
    """

    @staticmethod
    def post(request, *args, **kwargs):
        try:
            # 削除前のレコード数を取得
            count = SoilHardnessMeasurement.objects.count()

            # 全データ削除
            SoilHardnessMeasurement.objects.all().delete()

            messages.success(
                request,
                f"SoilHardnessMeasurementテーブルの全データ（{count}件）を削除しました。",
            )
        except Exception as e:
            messages.error(request, f"削除中にエラーが発生しました: {str(e)}")

        return HttpResponseRedirect(reverse("soil:hardness_upload"))


class ChemicalDownloadSampleView(View):
    """化学分析アップロード画面で直接選択できるサンプル Excel を提供する。"""

    @staticmethod
    def get(request, *args, **kwargs):
        response = HttpResponse(
            ChemicalDownloadSampleView._create_workbook_bytes(
                stage=1,
                field_samples=ChemicalDownloadSampleView._get_hardness_field_samples(),
            ),
            content_type=(
                "application/vnd.openxmlformats-officedocument." "spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = 'attachment; filename="chemical_sample.xlsx"'
        return response

    @staticmethod
    def _get_hardness_field_samples() -> list[tuple[str, str]] | None:
        """硬度データを関連付けた先頭3台帳の圃場名と作物名を取得する。"""
        hardness_ledger_ids = list(
            SoilHardnessMeasurement.objects.filter(land_ledger__isnull=False)
            .values_list("land_ledger_id", flat=True)
            .distinct()
            .order_by("land_ledger_id")[:3]
        )
        if len(hardness_ledger_ids) != 3:
            return None

        ledgers = (
            LandLedger.objects.filter(id__in=hardness_ledger_ids)
            .select_related("land", "crop")
            .order_by("id")
        )
        return [
            (ledger.land.name, ledger.crop.name if ledger.crop else "サンプル作物")
            for ledger in ledgers
        ]

    @staticmethod
    def _create_workbook_bytes(
        stage: int, field_samples: list[tuple[str, str]] | None = None
    ) -> bytes:
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "川田研究所レポート"

        worksheet.append(
            [
                "Agsoil株式会社",
                None,
                "御中",
                None,
                None,
                None,
                f"2026.6.{stage}",
            ]
        )
        worksheet.append([])
        worksheet.append(
            [
                "分析番号",
                "氏名",
                "圃場名",
                "栽培作物",
                "EC (mS/cm)",
                "pH",
                "meq/100g",
                "CaO (mg/100g)",
                "MgO (mg/100g)",
                "K2O (mg/100g)",
                "石灰飽和度 %",
                "苦土飽和度 %",
                "加里飽和度 %",
                "塩基飽和度 %",
                "P2O5 (mg/100g)",
                "リン吸 (mg/100g)",
                "NH4-N (mg/100g)",
                "NO3-N (mg/100g)",
                "腐植 %",
                "仮比重",
            ]
        )

        base_analysis_number = 2606000 + (stage * 100)
        samples = field_samples or [
            ("FIELD001（点検用圃場）", "レタス"),
            ("FIELD002（点検用圃場）", "キャベツ"),
            ("FIELD003（点検用圃場）", "トマト"),
        ]
        for row_index, (land_name, crop_name) in enumerate(samples, start=1):
            worksheet.append(
                ChemicalDownloadSampleView._create_chemical_row(
                    analysis_number=base_analysis_number + row_index,
                    land_name=land_name,
                    crop_name=crop_name,
                    value_offset=(stage * 10) + row_index,
                )
            )

        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue()

    @staticmethod
    def _create_chemical_row(
        analysis_number: int, land_name: str, crop_name: str, value_offset: int
    ) -> list:
        return [
            str(analysis_number),
            "テスト担当",
            land_name,
            crop_name,
            round(0.20 + value_offset * 0.01, 3),
            round(6.10 + value_offset * 0.02, 2),
            round(11.0 + value_offset * 0.3, 1),
            round(300.0 + value_offset * 3.0, 1),
            round(45.0 + value_offset * 1.2, 1),
            round(22.0 + value_offset * 0.8, 1),
            round(85.0 + value_offset * 0.7, 1),
            round(18.0 + value_offset * 0.4, 1),
            round(4.0 + value_offset * 0.2, 1),
            round(105.0 + value_offset * 0.9, 1),
            round(600.0 + value_offset * 4.0, 1),
            round(520.0 + value_offset * 5.0, 1),
            round(0.5 + value_offset * 0.03, 2),
            round(1.0 + value_offset * 0.08, 2),
            round(2.0 + value_offset * 0.06, 2),
            round(1.00 + value_offset * 0.01, 2),
        ]


class ChemicalDeleteAllView(View):
    """
    SoilChemicalMeasurementテーブルの全データ削除
    開発・テスト環境での使用を想定
    """

    @staticmethod
    def post(request, *args, **kwargs):
        try:
            # 削除前のレコード数を取得
            count = SoilChemicalMeasurement.objects.count()

            # 全データ削除
            SoilChemicalMeasurement.objects.all().delete()

            messages.success(
                request,
                f"SoilChemicalMeasurementテーブルの全データ（{count}件）を削除しました。",
            )
        except Exception as e:
            messages.error(request, f"削除中にエラーが発生しました: {str(e)}")

        return HttpResponseRedirect(reverse("soil:chemical_upload"))


class HardnessGenerateDummyCsvView(View):
    """
    テスト用CSVを生成してZIPファイルでダウンロード提供
    """

    @staticmethod
    def post(request, *args, **kwargs):
        try:
            want_to_create_dataset_round = int(
                request.POST.get("want_to_create_dataset_round", 2)
            )
            num_fields = int(request.POST.get("num_fields", 3))

            # CSVを生成して出力パスを取得
            csv_output_path = call_command(
                "hardness_generate_dummy_csv",
                f"--num_fields={num_fields}",
                f"--want_to_create_dataset_round={want_to_create_dataset_round}",
            )

            if csv_output_path and os.path.exists(csv_output_path):
                # ZIP化してダウンロード
                response = ZipFileService.create_zip_download(
                    csv_output_path, "hardness_samples.zip"
                )

                # 一時ディレクトリを削除
                shutil.rmtree(Path(csv_output_path).parent)

                return response
            else:
                messages.error(request, "CSV生成に失敗しました。")
                return HttpResponseRedirect(reverse("soil:hardness_upload"))

        except Exception as e:
            messages.error(request, f"CSV生成中にエラーが発生しました: {str(e)}")
            return HttpResponseRedirect(reverse("soil:hardness_upload"))


class HardnessSuccessView(TemplateView):
    template_name = "soil_analysis/hardness/success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["import_errors"] = HardnessImportErrorRepository.get_all()
        import_folder_names = self.request.session.get("hardness_import_folders")

        # CSVインポートされた硬度測定データをフォルダ名でグループ化し、各フォルダの統計情報を取得
        folder_stats = SoilHardnessMeasurementRepository.get_folder_stats(
            associated_only=False, folder_names=import_folder_names
        )

        # フォルダ名に基づいて新規登録が必要な圃場を特定
        missing_lands = []
        for stats in folder_stats:
            folder_name = stats.folder
            land_name = self._extract_land_name_from_folder(folder_name)

            if land_name and not LandRepository.exists_by_name_or_display_prefix(
                land_name
            ):
                missing_lands.append(
                    {"folder_name": folder_name, "suggested_land_name": land_name}
                )

        context["folder_stats"] = folder_stats
        context["total_records"] = sum(stats.count for stats in folder_stats)
        context["missing_lands"] = missing_lands

        # 圃場作成用の会社一覧を追加（農業法人のみ）
        if missing_lands:
            context["companies"] = CompanyRepository.get_by_category(1)

        return context

    @staticmethod
    def _extract_land_name_from_folder(folder_name: str) -> str:
        """
        フォルダ名から圃場名を抽出する。

        Args:
            folder_name: 変換対象のフォルダ名

        Returns:
            抽出された圃場名

        変換パターン例:
        - "静岡ススムA1_20230701" → "静岡ススムA1"
        - "静岡ススムA1_20230701_1" → "静岡ススムA1"
        - "静岡ススムA120230701" → "静岡ススムA1"
        - "静岡ススムA120230701_extra" → "静岡ススムA1"
        - "静岡ススムA1" → "静岡ススムA1"
        """
        # アンダースコアがある場合は最初の部分を取得
        if "_" in folder_name:
            base_name = folder_name.split("_")[0]
        else:
            base_name = folder_name

        # 8桁日付パターン（YYYYMMDD）以降をすべて除去
        date_pattern = r"\d{8}.*$"
        base_name = re.sub(date_pattern, "", base_name)

        return base_name.strip()


class HardnessAssociationView(ListView):
    model = SoilHardnessMeasurement
    template_name = "soil_analysis/hardness/association/list.html"

    def get_queryset(self, **kwargs):
        return HardnessImportService.get_folder_groups_for_association()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["land_ledgers"] = LandLedgerRepository.get_all()

        context["total_groups"] = HardnessImportService.get_total_groups_count()
        context["processed_groups"] = HardnessImportService.get_processed_groups_count()

        return context

    @staticmethod
    def post(request, **kwargs):
        """
        圃場グループ別処理：
        - 単一圃場グループの帳簿選択処理
        - 処理完了後に次の未処理圃場へ自動遷移
        """

        # 圃場グループ処理ボタンが押された場合（この圃場を処理ボタン）
        if "btn_process_group" in request.POST:
            memory_anchor_str = request.POST.get("btn_process_group")
            try:
                if not memory_anchor_str:
                    messages.error(request, "メモリーアンカーが指定されていません")
                    return HttpResponseRedirect(reverse("soil:hardness_association"))

                memory_anchor = int(memory_anchor_str)
                return HttpResponseRedirect(
                    reverse(
                        "soil:hardness_association_field_group",
                        kwargs={"memory_anchor": memory_anchor},
                    )
                )
            except (ValueError, TypeError) as e:
                # memory_anchor_strが未定義の可能性があるため、エラー変数を使用
                messages.error(
                    request,
                    f"無効なメモリーアンカーです: {memory_anchor_str if 'memory_anchor_str' in locals() else 'unknown'}",
                )
                return HttpResponseRedirect(reverse("soil:hardness_association"))

        return HttpResponseRedirect(reverse("soil:hardness_association"))


class HardnessAssociationFieldGroupView(ListView):
    """
    単一圃場グループの帳簿選択画面
    """

    model = SoilHardnessMeasurement
    template_name = "soil_analysis/hardness/association/field_group.html"

    def get_queryset(self, **kwargs):
        memory_anchor = self.kwargs.get("memory_anchor")
        # メモリー番号からフォルダを特定し、そのフォルダの全データを取得
        sample_measurement = (
            SoilHardnessMeasurementRepository.get_first_by_memory_anchor(memory_anchor)
        )

        if sample_measurement:
            folder_name = sample_measurement.folder
            return SoilHardnessMeasurementRepository.get_all_by_folder(folder_name)
        return []

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        memory_anchor = self.kwargs.get("memory_anchor")

        # 該当圃場グループのフォルダ名から適切な帳簿を絞り込み
        measurements = self.get_queryset()
        folder_name = measurements[0].folder if measurements else ""

        # メモリー番号の範囲を計算
        if measurements:
            memory_numbers = list(set(m.set_memory for m in measurements))
            min_memory = min(memory_numbers)
            max_memory = max(memory_numbers)
        else:
            min_memory = max_memory = memory_anchor

        # フォルダ名に基づいて適切な帳簿のみを表示
        suitable_ledgers = HardnessImportService.get_suitable_ledgers(folder_name)

        context.update(
            {
                "memory_anchor": memory_anchor,
                "min_memory": min_memory,
                "max_memory": max_memory,
                "folder_name": folder_name,
                "land_ledgers": suitable_ledgers,
                "total_groups": HardnessImportService.get_total_groups_count(),
                "processed_groups": HardnessImportService.get_processed_groups_count(),
            }
        )
        return context

    def post(self, request, **kwargs):
        """圃場グループの帳簿選択処理"""
        form_land_ledger_id = int(request.POST.get("land_ledger"))

        # 処理対象のフォルダを特定
        memory_anchor = self.kwargs.get("memory_anchor")
        sample_measurement = (
            SoilHardnessMeasurementRepository.get_first_by_memory_anchor(memory_anchor)
        )

        if not sample_measurement:
            messages.error(request, "処理対象のデータが見つかりません")
            return HttpResponseRedirect(reverse("soil:hardness_association"))

        folder_name = sample_measurement.folder

        success = HardnessImportService.associate_with_ledger(
            folder_name, form_land_ledger_id
        )

        if success:
            messages.success(
                request,
                f"フォルダ「{folder_name}」の処理が完了しました",
            )
        else:
            messages.error(request, "紐付け処理に失敗しました")

        # 処理完了後は常にリスト画面に戻る（シンプル化）
        return HttpResponseRedirect(reverse("soil:hardness_association"))


class HardnessAssociationSuccessView(TemplateView):
    template_name = "soil_analysis/hardness/association/success.html"

    def get(self, request, *args, **kwargs):
        """
        関連付け成功画面。
        遷移時に自動で3Dプロット画像を生成して保存する。
        """
        import_folder_names = self.request.session.get("hardness_import_folders")
        if import_folder_names and not self.request.session.get(
            "hardness_plots_generated"
        ):
            land_ledger_ids = list(
                SoilHardnessMeasurement.objects.filter(
                    folder__in=import_folder_names, land_ledger_id__isnull=False
                )
                .values_list("land_ledger_id", flat=True)
                .distinct()
            )
            if land_ledger_ids:
                HardnessPlotGenerationService.generate_and_save_plots(land_ledger_ids)
                self.request.session["hardness_plots_generated"] = True

        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        import_folder_names = self.request.session.get("hardness_import_folders")
        repository_context = LandLedgerRepository.get_association_success_context(
            folder_names=import_folder_names
        )
        context.update(repository_context)

        return context


class RouteSuggestUploadView(FormView):
    template_name = "soil_analysis/route_suggest/form.html"
    form_class = UploadForm
    success_url = reverse_lazy("soil:route_suggest_ordering")

    def form_valid(self, form):
        """
        Notes: Directions API の地点を制限する
         可能であれば、クエリでのユーザー入力を最大 10 地点に制限します。10 を超える地点を含むリクエストは、課金レートが高くなります。
         https://developers.google.com/maps/optimization-guide?hl=ja#routes
        """
        upload_file: UploadedFile = self.request.FILES["file"]
        kml_raw = upload_file.read().decode("utf-8")
        kml_service = KmlService()
        land_location_list = kml_service.parse_kml(kml_raw)

        if len(land_location_list) < 2:
            messages.error(self.request, "少なくとも 2 つの場所を指定してください")
            return redirect(self.request.META.get("HTTP_REFERER"))

        if len(land_location_list) > 10:
            messages.error(
                self.request,
                "GoogleMapsAPIのレート上昇制約により 10 地点までしか計算できません",
            )
            return redirect(self.request.META.get("HTTP_REFERER"))

        entities = []
        for land_location in land_location_list:
            coordinates_str = land_location.center.to_google().to_str()
            entity = RouteSuggestImport.objects.create(
                name=land_location.name, coord=coordinates_str
            )
            entities.append(entity)
        RouteSuggestImport.objects.all().delete()
        RouteSuggestImport.objects.bulk_create(entities)

        return super().form_valid(form)


class RouteSuggestOrderingView(ListView):
    model = RouteSuggestImport
    template_name = "soil_analysis/route_suggest/ordering.html"

    def post(self, request, *args, **kwargs):
        order_data = self.request.POST.get("order_data")

        try:
            if order_data:
                order_ids = order_data.split(",")
                for order, order_id in enumerate(order_ids, start=1):
                    route_suggest = RouteSuggestImport.objects.get(pk=order_id)
                    route_suggest.ordering = order
                    route_suggest.save()

            messages.success(request, "Data updated successfully")
            return redirect(reverse("soil:route_suggest_success"))

        except RouteSuggestImport.DoesNotExist:
            messages.error(request, "Invalid order data provided.")
            return redirect(request.META.get("HTTP_REFERER"))


class RouteSuggestSuccessView(TemplateView):
    template_name = "soil_analysis/route_suggest/success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        route_suggest_imports = RouteSuggestImport.objects.all().order_by("ordering")
        company_list = []
        land_list = []
        for route_suggest_import in route_suggest_imports:
            company_name, land_name = route_suggest_import.name.split(" - ")
            company_list.append(company_name)
            land_list.append({"name": land_name, "coord": route_suggest_import.coord})

        context["company_list"] = company_list
        context["land_list"] = land_list
        context["coord_list"] = list(land["coord"] for land in land_list)
        context["google_maps_fe_api_key"] = os.getenv("GOOGLE_MAPS_FE_API_KEY")

        return context


class AssociatePictureAndLandView(ListView):
    model = Land
    template_name = "soil_analysis/picture_land_associate/form.html"
    context_object_name = "land_list"
    success_url = reverse_lazy("soil:associate_picture_and_land_result")
    paginate_by = 10
    page_size_options = (10, 25, 50)

    def get_paginate_by(self, queryset):
        try:
            page_size = int(self.request.GET.get("page_size", self.paginate_by))
        except (TypeError, ValueError):
            return self.paginate_by

        return page_size if page_size in self.page_size_options else self.paginate_by

    def get_queryset(self):
        return Land.objects.all().order_by(
            Case(
                When(name__startswith="【サンプル】静岡ススムA", then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            ),
            "pk",
        )

    @staticmethod
    def get_dummy_photo_spots() -> list[XarvioCoord]:
        """
        テスト用の撮影位置データを返します
        注: GPSが正確な撮影位置を取得できるようになったらここを置き換える
        """
        return [
            XarvioCoord(longitude=137.64905, latitude=34.74424),  # 静岡ススムA1用
            XarvioCoord(longitude=137.64921, latitude=34.744),  # 静岡ススムA2用
            XarvioCoord(longitude=137.64938, latitude=34.74374),  # 静岡ススムA3用
            XarvioCoord(longitude=137.6496, latitude=34.7434),  # 静岡ススムA4用
        ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["photo_spots"] = self.get_dummy_photo_spots()
        context["page_size_options"] = self.page_size_options
        context["selected_page_size"] = self.get_paginate_by(self.object_list)
        context["utm_samples"] = self.get_utm_samples()
        context.setdefault(
            "utm_input_mode",
            self.request.POST.get("utm_input_mode", "sample"),
        )
        selected_sample_id = context.get("selected_utm_sample_id")
        if selected_sample_id is None:
            selected_sample_id = self.request.POST.get("utm_sample_id")
        if selected_sample_id is None and context["utm_samples"]:
            selected_sample_id = context["utm_samples"][0]["id"]
        context["selected_utm_sample_id"] = selected_sample_id
        context.setdefault("utm_to_map_form", UtmToMapForm())
        context.setdefault("geographic_to_utm_form", GeographicToUtmForm())
        context.setdefault("active_tab", "photo")
        return context

    @staticmethod
    def get_utm_samples() -> list[dict[str, str]]:
        """日本の有名な場所をUTM座標のサンプルとして画面に表示する。"""
        landmarks = [
            ("東京タワー", 35.6586, 139.7454),
            ("富士山頂", 35.3606, 138.7274),
            ("金閣寺", 35.0394, 135.7292),
            ("原爆ドーム", 34.3955, 132.4536),
        ]
        samples = []
        for index, (label, latitude, longitude) in enumerate(landmarks, start=1):
            coordinate = GeographicCoordinate(
                longitude=longitude,
                latitude=latitude,
            )
            zone = zone_for_coordinate(coordinate)
            utm_coordinate = to_utm(coordinate, zone)
            grid_zone_designator = UtmGridZoneDesignator.from_coordinate(
                coordinate, zone
            )
            samples.append(
                {
                    "id": f"landmark-{index}",
                    "label": label,
                    "grid_zone_designator": str(grid_zone_designator),
                    "easting": AssociatePictureAndLandView._format_utm_meters(
                        utm_coordinate.easting
                    ),
                    "northing": AssociatePictureAndLandView._format_utm_meters(
                        utm_coordinate.northing
                    ),
                }
            )
        return samples

    @staticmethod
    def _format_utm_meters(value: float) -> str:
        """UTM距離をメートル単位に丸め、最低7桁で表示する。"""
        return f"{round(value):07d}"

    @staticmethod
    def _map_url(coordinate: GoogleMapsCoord) -> str:
        query = urlencode({"api": "1", "query": coordinate.to_str()})
        return f"https://www.google.com/maps/search/?{query}"

    def post(self, request, *args, **kwargs):
        self.object_list = self.get_queryset()
        action = request.POST.get("action")
        if action in {"utm_to_map", "utm_sample_to_map"}:
            is_sample_action = action == "utm_sample_to_map"
            selected_sample_id = request.POST.get("utm_sample_id")
            selected_sample = next(
                (
                    sample
                    for sample in self.get_utm_samples()
                    if sample["id"] == selected_sample_id
                ),
                None,
            )
            if is_sample_action and selected_sample:
                form_data = {
                    "grid_zone_designator": selected_sample["grid_zone_designator"],
                    "easting": selected_sample["easting"],
                    "northing": selected_sample["northing"],
                }
                form = UtmToMapForm(form_data)
                manual_form = UtmToMapForm()
            elif is_sample_action:
                form = UtmToMapForm({})
                manual_form = UtmToMapForm()
            else:
                form = UtmToMapForm(request.POST)
                manual_form = form
            context = self.get_context_data(
                utm_to_map_form=manual_form,
                selected_utm_sample_id=selected_sample_id,
                utm_input_mode="sample" if is_sample_action else "manual",
                active_tab="utm",
            )
            if is_sample_action and selected_sample is None:
                context["utm_sample_error"] = "サンプルを選択してください。"
            if form.is_valid():
                try:
                    grid_zone_designator = form.cleaned_data["grid_zone_designator"]
                    utm_coordinate = UtmCoordinate(
                        easting=form.cleaned_data["easting"],
                        northing=form.cleaned_data["northing"],
                        zone=grid_zone_designator.zone,
                    )
                    geographic_coordinate = from_utm(utm_coordinate)
                    expected_grid_zone = UtmGridZoneDesignator.from_coordinate(
                        geographic_coordinate,
                        zone_for_coordinate(geographic_coordinate),
                    )
                    if expected_grid_zone != grid_zone_designator:
                        raise ValueError("grid zone designator does not match")
                except ValueError:
                    error_message = (
                        "グリッドゾーン指定と座標値の組み合わせを確認してください。"
                    )
                    if is_sample_action:
                        context["utm_sample_error"] = error_message
                    else:
                        form.add_error(None, error_message)
                else:
                    google_coordinate = GoogleMapsCoord(
                        latitude=geographic_coordinate.latitude,
                        longitude=geographic_coordinate.longitude,
                    )
                    context["utm_to_map_result"] = {
                        "coordinate": (
                            f"{google_coordinate.latitude:.6f}, "
                            f"{google_coordinate.longitude:.6f}"
                        ),
                        "map_url": self._map_url(google_coordinate),
                    }
            return self.render_to_response(context)

        if action == "geographic_to_utm":
            form = GeographicToUtmForm(request.POST)
            context = self.get_context_data(
                geographic_to_utm_form=form,
                active_tab="utm",
            )
            if form.is_valid():
                try:
                    geographic_coordinate = form.cleaned_data["coordinates"]
                    zone = zone_for_coordinate(geographic_coordinate)
                    utm_coordinate = to_utm(geographic_coordinate, zone)
                    grid_zone_designator = UtmGridZoneDesignator.from_coordinate(
                        geographic_coordinate, zone
                    )
                except ValueError:
                    form.add_error(
                        None,
                        "UTMに変換できるWGS84の緯度・経度を入力してください。",
                    )
                else:
                    context["geographic_to_utm_result"] = {
                        "grid_zone_designator": str(grid_zone_designator),
                        "hemisphere_label": "北半球" if zone.northern else "南半球",
                        "easting": self._format_utm_meters(utm_coordinate.easting),
                        "northing": self._format_utm_meters(utm_coordinate.northing),
                    }
            return self.render_to_response(context)

        photo_spot_index = request.POST.get("photo_spot")
        if not photo_spot_index:
            return self.render_to_response(
                self.get_context_data(error_message="撮影地点を選択してください")
            )

        spot_index = int(photo_spot_index)
        photo_spots = self.get_dummy_photo_spots()

        photo_spot = PhotoSpot(photo_spots[spot_index])

        service = PhotoProcessingService()
        nearest_land = service.find_nearest_land(photo_spot, list(self.object_list))

        # セッションに結果を保存
        self.request.session["nearest_land_id"] = nearest_land.id
        self.request.session["photo_spot_coord"] = (
            photo_spot.original_position.to_google().to_str()
        )

        return HttpResponseRedirect(self.success_url)


class AssociatePictureAndLandResultView(TemplateView):
    template_name = "soil_analysis/picture_land_associate/result.html"

    # Googleマップルートのパラメータを定数として定義
    GOOGLE_MAPS_PARAMS = {
        "DISPLAY_OPTIONS": "!3m1!4b1",  # マップの表示オプション
        "ROUTE_PARAMS": "!4m2!4m1",  # ルート関連パラメータ
        "TRANSPORT_MODES": {
            "CAR": "!3e0",  # 自動車での移動
            "PUBLIC_TRANSPORT": "!3e1",  # 公共交通機関での移動
            "WALKING": "!3e2",  # 徒歩での移動
            "BICYCLE": "!3e3",  # 自転車での移動
        },
    }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        photo_spot_coord = self.request.session.get("photo_spot_coord")
        nearest_land_id = self.request.session.get("nearest_land_id")

        if nearest_land_id and photo_spot_coord:
            # 圃場idから圃場データを取得
            land = LandRepository.find_land_by_id(nearest_land_id)

            # ルートURL作成（徒歩ルート指定）
            context["route_url"] = (
                f"https://www.google.com/maps/dir/{photo_spot_coord}/{land.to_google().to_str()}/"
                f"data={self.GOOGLE_MAPS_PARAMS['DISPLAY_OPTIONS']}"
                f"{self.GOOGLE_MAPS_PARAMS['ROUTE_PARAMS']}"
                f"{self.GOOGLE_MAPS_PARAMS['TRANSPORT_MODES']['WALKING']}"
            )

            context["nearest_land"] = {
                "name": land.name,
                "location": land.to_google().to_str(),
                "area": land.area,
                "owner": land.owner.username,
            }
            context["photo_spot_coord"] = photo_spot_coord

        return context


class FarmlandRiskView(TemplateView):
    template_name = "soil_analysis/farmland_risk/report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        area_code = self.request.GET.get("area_code")
        if area_code:
            context["dashboard"] = AgriculturalStatisticsService.build_dashboard(
                area_code=area_code
            )
        else:
            context["dashboard"] = AgriculturalStatisticsService.build_dashboard()
        return context


class JaFinancialStructureView(TemplateView):
    template_name = "soil_analysis/ja_financial_structure/report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["report"] = JaFinancialStructureService.build_report()
        return context

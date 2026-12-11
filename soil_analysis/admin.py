from django import forms
from django.contrib import admin

from .forms import ForestManagementSurveyAdminForm
from .models import (
    AgriculturalRegion,
    AgriculturalRiskReport,
    AgriculturalStatisticSnapshot,
    EstatDataset,
    ForestManagementSurvey,
    ForestManagementSurveyParcel,
    RokunoheLandRegistry,
    SupplementalRiskIndicator,
)


@admin.register(RokunoheLandRegistry)
class RokunoheLandRegistryAdmin(admin.ModelAdmin):
    list_display = (
        "ledger_type",
        "address",
        "coordinate",
        "registered_land_category",
        "current_land_category",
        "registered_area",
        "current_area",
    )
    search_fields = ("ledger_type", "address", "coordinate")


class ForestManagementSurveyParcelInlineForm(forms.ModelForm):
    class Meta:
        model = ForestManagementSurveyParcel
        fields = (
            "land_registry",
            "response_status",
            "response_date",
            "response_raw",
            "response_data",
            "remarks",
        )

    def clean_land_registry(self):
        land_registry = self.cleaned_data["land_registry"]
        if self.instance.pk and land_registry.pk != self.instance.land_registry_id:
            raise forms.ValidationError(
                "対象筆を変更する場合は既存行を削除し、別の対象筆として追加してください。"
            )
        return land_registry


class ForestManagementSurveyParcelInline(admin.TabularInline):
    model = ForestManagementSurveyParcel
    form = ForestManagementSurveyParcelInlineForm
    extra = 1
    autocomplete_fields = ("land_registry",)
    fields = (
        "land_registry",
        "ledger_type_snapshot",
        "address_snapshot",
        "coordinate_snapshot",
        "registered_land_category_snapshot",
        "current_land_category_snapshot",
        "registered_area_snapshot",
        "current_area_snapshot",
        "registry_remarks_snapshot",
        "response_status",
        "response_date",
        "response_raw",
        "response_data",
        "remarks",
    )
    readonly_fields = (
        "ledger_type_snapshot",
        "address_snapshot",
        "coordinate_snapshot",
        "registered_land_category_snapshot",
        "current_land_category_snapshot",
        "registered_area_snapshot",
        "current_area_snapshot",
        "registry_remarks_snapshot",
    )


@admin.register(ForestManagementSurvey)
class ForestManagementSurveyAdmin(admin.ModelAdmin):
    form = ForestManagementSurveyAdminForm
    list_display = (
        "name",
        "issuer",
        "issued_on",
        "response_deadline",
        "target_parcel_count",
        "current_forest_area_snapshot",
        "selected_registered_area_snapshot",
        "updated_at",
    )
    search_fields = ("name", "issuer")
    readonly_fields = (
        "current_forest_area_snapshot",
        "selected_current_area_snapshot",
        "selected_registered_area_snapshot",
        "created_at",
        "updated_at",
    )
    exclude = ("target_lands",)
    inlines = (ForestManagementSurveyParcelInline,)

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        request._forest_survey_was_new = not change
        request._forest_survey_previous_land_ids = (
            set(obj.parcels.values_list("land_registry_id", flat=True))
            if change
            else set()
        )
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        current_land_ids = set(
            form.instance.parcels.values_list("land_registry_id", flat=True)
        )
        if (
            request._forest_survey_was_new
            or current_land_ids != request._forest_survey_previous_land_ids
        ):
            form.instance.capture_area_snapshots()


@admin.register(AgriculturalRegion)
class AgriculturalRegionAdmin(admin.ModelAdmin):
    list_display = ("area_code", "prefecture_name", "name", "updated_at")
    search_fields = ("area_code", "prefecture_name", "name")


@admin.register(EstatDataset)
class EstatDatasetAdmin(admin.ModelAdmin):
    list_display = (
        "indicator_key",
        "display_name",
        "stats_data_id",
        "unit",
        "category",
    )
    search_fields = ("indicator_key", "display_name", "stats_data_id")


@admin.register(AgriculturalStatisticSnapshot)
class AgriculturalStatisticSnapshotAdmin(admin.ModelAdmin):
    list_display = (
        "region",
        "dataset",
        "period_label",
        "value",
        "fetched_at",
        "source_hash",
    )
    list_filter = ("region", "dataset")
    search_fields = ("region__area_code", "dataset__indicator_key", "period_label")


@admin.register(AgriculturalRiskReport)
class AgriculturalRiskReportAdmin(admin.ModelAdmin):
    list_display = (
        "region",
        "report_date",
        "unmanageable_candidate_area",
        "farmland_maintenance_rate",
    )
    list_filter = ("region", "report_date")


@admin.register(SupplementalRiskIndicator)
class SupplementalRiskIndicatorAdmin(admin.ModelAdmin):
    list_display = (
        "indicator_key",
        "display_name",
        "region_label",
        "period_label",
        "value",
        "unit",
        "category",
    )
    list_filter = ("region_label", "category")
    search_fields = ("indicator_key", "display_name", "source_name")

import io
import re
from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms import ClearableFileInput
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from soil_analysis.domain.valueobject.utm import (
    GeographicCoordinate,
    UtmGridZoneDesignator,
)

from .models import (
    Company,
    CompanyCategory,
    Land,
    JmaPrefecture,
    JmaCity,
    LandLedger,
    LandReviewTemplate,
    SamplingMethod,
    UserAttribute,
    ForestManagementSurvey,
    ForestManagementSurveyParcel,
    RokunoheLandRegistry,
)

User = get_user_model()


class CompanyCreateForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = ("name", "image", "remark", "category")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "tabindex": "1"}),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-control", "tabindex": "2"}
            ),
            "remark": forms.TextInput(attrs={"class": "form-control", "tabindex": "3"}),
            "category": forms.Select(attrs={"class": "form-select", "tabindex": "4"}),
        }
        labels = {
            "name": "企業名",
            "image": "画像",
            "remark": "備考",
            "category": "カテゴリー",
        }

    def clean_name(self):
        name = self.cleaned_data["name"]
        if "クサリク" in name:
            raise forms.ValidationError(
                "「クサリク」を含む取引先は登録できなくなりました（取引停止）"
            )

        return name

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "category" in self.fields:
            self.fields["category"].queryset = CompanyCategory.objects.filter(
                name="農業法人"
            ).order_by("id")


class AgriculturalCompanyUpdateForm(CompanyCreateForm):
    """農業法人の基本情報だけを編集するフォーム。"""

    class Meta(CompanyCreateForm.Meta):
        fields = ("name", "image", "remark")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "remark": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }
        labels = {
            "name": "農業法人名",
            "image": "画像",
            "remark": "備考",
        }


class AnalysisInstitutionForm(forms.ModelForm):
    """分析機関の登録・編集に使うフォーム。"""

    class Meta:
        model = Company
        fields = ("name", "image", "remark")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "remark": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }
        labels = {
            "name": "分析機関名",
            "image": "画像",
            "remark": "備考",
        }


class AnalysisInstitutionDeleteForm(forms.Form):
    """台帳参照を引き継いで分析機関を削除するフォーム。"""

    replacement_agency = forms.ModelChoiceField(
        queryset=Company.objects.none(),
        required=False,
        empty_label="選択してください",
        label="引き継ぎ先の分析機関",
    )

    def __init__(self, *args, agency: Company, ledger_count: int, **kwargs):
        super().__init__(*args, **kwargs)
        self.ledger_count = ledger_count
        self.fields["replacement_agency"].queryset = (
            Company.objects.filter(category__name="分析機関")
            .exclude(pk=agency.pk)
            .order_by("name", "id")
        )
        if ledger_count:
            self.fields["replacement_agency"].required = True
            self.fields["replacement_agency"].help_text = (
                f"{ledger_count} 件の既存台帳は、選択した分析機関へ引き継がれます。"
            )

    def clean(self):
        cleaned_data = super().clean()
        if self.ledger_count and not cleaned_data.get("replacement_agency"):
            self.add_error(
                "replacement_agency",
                "台帳を保持するため、引き継ぎ先の分析機関を選択してください。",
            )
        return cleaned_data


class CompanyDeleteForm(forms.Form):
    """圃場も台帳も持たない農業法人の削除確認を受け付けるフォーム。"""

    confirm_deletion = forms.BooleanField(
        label="この農業法人を削除することを確認しました。",
        required=True,
    )


class LandDeleteForm(forms.Form):
    """台帳を持たない圃場の削除確認を受け付けるフォーム。"""

    confirm_deletion = forms.BooleanField(
        label="この圃場を削除することを確認しました。",
        required=True,
    )


class LandCreateForm(forms.ModelForm):
    jma_prefecture = forms.ModelChoiceField(
        queryset=JmaPrefecture.objects.all(),
        empty_label="選択してください",
        label="都道府県",
        widget=forms.Select(attrs={"class": "form-select", "tabindex": "2"}),
    )
    jma_city = forms.ModelChoiceField(
        queryset=JmaCity.objects.all(),
        empty_label="選択してください",
        label="市区町村",
        widget=forms.Select(attrs={"class": "form-select", "tabindex": "3"}),
    )

    class Meta:
        model = Land
        fields = (
            "name",
            "jma_prefecture",
            "jma_city",
            "center",
            "area",
            "image",
            "remark",
            "cultivation_type",
            "owner",
        )
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "tabindex": "1"}),
            "center": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "tabindex": "4",
                    "placeholder": "例: 35.658581,139.745433",
                }
            ),
            "area": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "tabindex": "5",
                    "placeholder": "例: 100",
                }
            ),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-control", "tabindex": "6"}
            ),
            "remark": forms.TextInput(attrs={"class": "form-control", "tabindex": "7"}),
            "cultivation_type": forms.Select(
                attrs={"class": "form-select", "tabindex": "8"}
            ),
            "owner": forms.Select(attrs={"class": "form-select", "tabindex": "9"}),
            "company": forms.HiddenInput(),
        }
        labels = {
            "name": "圃場名",
            "jma_prefecture": "都道府県",
            "jma_city": "市区町村",
            "center": "中心座標",
            "area": "圃場面積（㎡）",
            "image": "画像",
            "remark": "備考",
            "cultivation_type": "栽培タイプ",
            "owner": "所有者",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        owner_field = self.fields.get("owner")
        if isinstance(owner_field, forms.ModelChoiceField):
            owner_field.queryset = User.objects.filter(
                soil_profile__role=UserAttribute.Role.OWNER
            )

    def clean_name(self):
        name = self.cleaned_data.get("name")
        company_id = self.data.get("company-id") or self.instance.company_id
        if not name:
            return name
        if "あの" in name:
            raise forms.ValidationError(
                "「あの」を含む圃場名は登録できなくなりました（あいまい）"
            )

        if (
            Land.objects.filter(name=name, company_id=company_id)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(
                "この名前の圃場は既に存在します。別の名前を選択してください"
            )

        return name


class LandUpdateForm(LandCreateForm):
    """既存の圃場情報を編集するフォーム。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.jma_city_id:
            self.initial["jma_prefecture"] = (
                self.instance.jma_city.jma_region.jma_prefecture_id
            )


class UploadForm(forms.Form):
    file = forms.FileField(
        label="計測データ ZIP",
        widget=ClearableFileInput(attrs={"class": "form-control", "tabindex": "1"}),
    )


class SoilMapUploadForm(forms.Form):
    """全国20万分の1土壌図のShape ZIPを受け付けるフォーム。"""

    file = forms.FileField(
        label="全国20万分の1土壌図 ZIP",
        widget=ClearableFileInput(
            attrs={"class": "form-control", "tabindex": "1", "accept": ".zip"}
        ),
        help_text=".shp、.shx、.dbf、.prj を含む全国版ZIPを指定してください。",
    )

    def clean_file(self):
        """ZIP拡張子を確認して、取込サービスへ渡す。"""
        uploaded_file = self.cleaned_data["file"]
        if not uploaded_file.name.lower().endswith(".zip"):
            raise forms.ValidationError("ZIPファイルを指定してください。")
        return uploaded_file


class MunicipalityBoundaryUploadForm(forms.Form):
    """国土数値情報の行政区域Shape ZIPを受け付けるフォーム。"""

    file = forms.FileField(
        label="市区町村境界（行政区域データ）ZIP",
        widget=ClearableFileInput(
            attrs={"class": "form-control", "tabindex": "1", "accept": ".zip"}
        ),
        help_text="国土数値情報の全国版（N03）のShape ZIPを指定してください。",
    )

    def clean_file(self):
        """ZIP拡張子を確認して、取込サービスへ渡す。"""
        uploaded_file = self.cleaned_data["file"]
        if not uploaded_file.name.lower().endswith(".zip"):
            raise forms.ValidationError("ZIPファイルを指定してください。")
        return uploaded_file


class ChemicalUploadForm(forms.Form):
    file = forms.FileField(
        label="川田研究所 XLSX",
        widget=ClearableFileInput(
            attrs={"class": "form-control", "tabindex": "1", "accept": ".xlsx"}
        ),
    )


class CsvGenerateForm(forms.Form):
    want_to_create_dataset_round = forms.IntegerField(
        label="生成するラウンド数",
        min_value=1,
        max_value=2,
        initial=2,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "placeholder": "1-2の範囲で入力してください",
                "min": "1",
                "max": "2",
            }
        ),
        help_text="連続アップロード検証用に1〜2ラウンド生成できます",
    )
    num_fields = forms.IntegerField(
        label="生成する圃場数",
        min_value=1,
        max_value=16,
        initial=3,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "placeholder": "1-16の範囲で入力してください",
                "min": "1",
                "max": "16",
            }
        ),
        help_text="1〜16圃場まで指定可能です（計測器の制約により最大16圃場）",
    )


class LandReviewForm(forms.Form):
    """台帳の評価コメントを手入力・定型文・GPT下書きから保存するフォーム。"""

    source = forms.ChoiceField(
        label="コメントの作成方法",
        choices=(),
        widget=forms.RadioSelect,
        initial="template",
    )
    template = forms.ModelChoiceField(
        label="定型コメント",
        queryset=LandReviewTemplate.objects.none(),
        required=False,
        empty_label="選択してください",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    comment = forms.CharField(
        label="評価コメント",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 8,
                "placeholder": "化学性・物理性・総評を含めて入力してください。",
            }
        ),
    )

    def __init__(self, *args, is_superuser: bool, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [
            ("template", "定型コメントから選ぶ"),
        ]
        if is_superuser:
            choices.append(("gpt", "GPTで下書きを作成する"))
        choices.append(("manual", "手入力"))
        self.fields["source"].choices = choices
        self.fields["template"].queryset = LandReviewTemplate.objects.all()

    def clean(self):
        cleaned_data = super().clean()
        source = cleaned_data.get("source")
        template = cleaned_data.get("template")

        if source == "template":
            if template is None:
                self.add_error("template", "定型コメントを選択してください。")
            else:
                cleaned_data["comment"] = template.comment

        comment = cleaned_data.get("comment", "")
        if not comment.strip():
            self.add_error("comment", "空白だけのコメントは保存できません。")

        return cleaned_data


class LandReviewTemplateForm(forms.ModelForm):
    """定型評価コメントを作成・編集するフォーム。"""

    class Meta:
        model = LandReviewTemplate
        fields = ("name", "comment")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "comment": forms.Textarea(attrs={"class": "form-control", "rows": 6}),
        }


class LandLedgerCreateForm(forms.ModelForm):
    """
    帳簿（LandLedger）の新規作成フォーム
    Field Group画面から直接新規帳簿を作成する際に使用
    """

    class Meta:
        model = LandLedger
        fields = [
            "sampling_date",
            "land",
            "crop",
            "land_period",
            "sampling_method",
            "analytical_agency",
            "sampling_staff",
        ]
        widgets = {
            "sampling_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date", "tabindex": "1"}
            ),
            "land": forms.Select(attrs={"class": "form-select", "tabindex": "2"}),
            "crop": forms.Select(attrs={"class": "form-select", "tabindex": "3"}),
            "land_period": forms.Select(
                attrs={"class": "form-select", "tabindex": "4"}
            ),
            "sampling_method": forms.Select(
                attrs={"class": "form-select", "tabindex": "5"}
            ),
            "analytical_agency": forms.Select(
                attrs={"class": "form-select", "tabindex": "6"}
            ),
            "sampling_staff": forms.Select(
                attrs={"class": "form-select", "tabindex": "7"}
            ),
        }
        labels = {
            "sampling_date": "採土日*",
            "land": "圃場*",
            "crop": "作物*",
            "land_period": "時期*",
            "sampling_method": "採土法*",
            "analytical_agency": "分析機関*",
            "sampling_staff": "採土者*",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["analytical_agency"].queryset = Company.objects.filter(
            category__name="分析機関"
        ).order_by("name", "id")

        # 必須フィールドのスタイル設定
        for field_name in self.fields:
            field = self.fields[field_name]
            if field.required:
                field.widget.attrs["required"] = True

        sampling_staff_field = self.fields.get("sampling_staff")
        if isinstance(sampling_staff_field, forms.ModelChoiceField):
            sampling_staff_field.queryset = User.objects.filter(
                soil_profile__role=UserAttribute.Role.STAFF
            )

        # デフォルトで5点法を選択状態にする
        try:
            default_sampling_method = SamplingMethod.objects.filter(
                name__icontains="5点法"
            ).first()
            if default_sampling_method:
                self.fields["sampling_method"].initial = default_sampling_method.id
        except SamplingMethod.DoesNotExist:
            pass

    def clean(self):
        cleaned_data = super().clean()
        land = cleaned_data.get("land")
        land_period = cleaned_data.get("land_period")

        # 同一圃場・同一時期の帳簿が既に存在するかチェック
        if land and land_period:
            existing_ledger = LandLedger.objects.filter(
                land=land, land_period=land_period
            ).first()

            if existing_ledger:
                raise forms.ValidationError(
                    f"圃場「{land.name}」の{land_period.year}年{land_period.name}の帳簿は既に存在します。"
                )

        return cleaned_data


class UtmToMapForm(forms.Form):
    """GPS機器から読み取ったUTM座標を受け付けるフォーム。"""

    grid_zone_designator = forms.CharField(
        label="グリッドゾーン指定",
        max_length=5,
        initial="53S",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "例: 53S",
                "autocapitalize": "characters",
            }
        ),
    )
    easting = forms.FloatField(
        label="E（m）",
        min_value=100000,
        max_value=900000,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "step": "any", "inputmode": "decimal"}
        ),
        help_text="Easting",
    )
    northing = forms.FloatField(
        label="N（m）",
        min_value=0,
        max_value=10000000,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "step": "any", "inputmode": "decimal"}
        ),
        help_text="Northing",
    )

    def clean_grid_zone_designator(self) -> UtmGridZoneDesignator:
        value = self.cleaned_data["grid_zone_designator"]
        try:
            return UtmGridZoneDesignator.from_string(value)
        except ValueError as error:
            raise forms.ValidationError(
                "ゾーン番号と緯度帯を入力してください（例: 53S）。"
            ) from error


class GeographicToUtmForm(forms.Form):
    """Googleマップからコピーした「緯度, 経度」を受け付けるフォーム。"""

    coordinates = forms.CharField(
        label="緯度, 経度",
        max_length=64,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "例: 35.6586, 139.7454",
                "inputmode": "decimal",
                "autocomplete": "off",
            }
        ),
    )

    def clean_coordinates(self) -> GeographicCoordinate:
        value = self.cleaned_data["coordinates"].replace("，", ",")
        parts = value.split(",")
        if len(parts) != 2:
            raise forms.ValidationError(
                "Googleマップからコピーした「緯度, 経度」を貼り付けてください。"
            )

        try:
            latitude = float(parts[0].strip())
            longitude = float(parts[1].strip())
            return GeographicCoordinate(longitude=longitude, latitude=latitude)
        except ValueError as error:
            raise forms.ValidationError(
                "有効な緯度・経度を「緯度, 経度」の順に入力してください。"
            ) from error


class ForestSurveyDocumentUploadForm(forms.Form):
    """AI 入力補助へ送る通知ファイルと外部送信への同意を検証します。"""

    MAX_DOCUMENT_BYTES = 15 * 1024 * 1024
    MAX_PDF_PAGES = 30
    MAX_IMAGE_PIXELS = 40_000_000

    document = forms.FileField(
        label="通知・別紙（JPEG、PNG、PDF）",
        help_text="1ファイル、15 MB 以下。PDF は30ページ以下です。",
        widget=forms.ClearableFileInput(
            attrs={
                "class": "form-control",
                "accept": ".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf",
            }
        ),
    )
    external_ai_consent = forms.BooleanField(
        label="このファイルを OpenAI API へ送信して解析することに同意します。",
        required=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.document_content_type: str | None = None

    def clean_document(self):
        """許可した拡張子と実データが一致する画像・PDFだけを受け付けます。"""
        document = self.cleaned_data["document"]
        if document.size <= 0:
            raise ValidationError("空のファイルは読み取れません。")
        if document.size > self.MAX_DOCUMENT_BYTES:
            raise ValidationError("ファイルは15 MB 以下にしてください。")

        suffix = Path(document.name).suffix.lower()
        content = document.read()
        document.seek(0)
        if suffix == ".pdf":
            if b"%PDF-" not in content[:1024]:
                raise ValidationError("PDF ファイルの内容を確認できません。")
            try:
                reader = PdfReader(io.BytesIO(content), strict=False)
                if reader.is_encrypted:
                    raise ValidationError("パスワード付き PDF は読み取れません。")
                page_count = len(reader.pages)
            except ValidationError:
                raise
            except Exception as error:
                raise ValidationError("PDF を読み取れません。") from error
            if page_count == 0:
                raise ValidationError("ページのない PDF は読み取れません。")
            if page_count > self.MAX_PDF_PAGES:
                raise ValidationError("PDF は30ページ以下にしてください。")
            self.document_content_type = "application/pdf"
            return document

        expected_formats = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
        expected_format = expected_formats.get(suffix)
        if expected_format is None:
            raise ValidationError("JPEG、PNG、PDF のいずれかを選択してください。")
        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format != expected_format:
                    raise ValidationError("拡張子と画像形式が一致しません。")
                if image.width * image.height > self.MAX_IMAGE_PIXELS:
                    raise ValidationError("画像の解像度が上限を超えています。")
                image.verify()
        except ValidationError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
            raise ValidationError("画像ファイルを読み取れません。") from error

        self.document_content_type = (
            "image/jpeg" if expected_format == "JPEG" else "image/png"
        )
        return document


class FourDigitYearDateField(forms.DateField):
    """年4桁の YYYY-MM-DD 形式だけを受け付ける日付フィールド。"""

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if (
            not isinstance(value, str)
            or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None
        ):
            raise ValidationError("日付は年4桁の YYYY-MM-DD 形式で入力してください。")
        return super().to_python(value)


class ForestManagementSurveyForm(forms.ModelForm):
    """意向調査の基本情報と、六戸登記簿から選ぶ対象筆を入力します。"""

    issued_on = FourDigitYearDateField(
        label="発行日",
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": "form-control"},
        ),
    )
    response_deadline = FourDigitYearDateField(
        label="回答期限",
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": "form-control"},
        ),
    )
    target_lands = forms.ModelMultipleChoiceField(
        queryset=RokunoheLandRegistry.objects.none(),
        label="対象筆",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = ForestManagementSurvey
        fields = ("name", "issuer", "issued_on", "response_deadline")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "issuer": forms.TextInput(attrs={"class": "form-control"}),
        }
        labels = {"name": "調査名", "issuer": "発行元"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target_lands"].queryset = RokunoheLandRegistry.objects.order_by(
            "address", "id"
        )
        if self.instance.pk:
            self.initial.setdefault(
                "target_lands",
                self.instance.target_lands.values_list("pk", flat=True),
            )

    def selected_target_land_ids(self) -> set[str]:
        """表示中フォームで選択されている土地マスタ ID を返します。"""
        if self.is_bound:
            return {
                str(value)
                for value in self.data.getlist(self.add_prefix("target_lands"))
            }
        values = self.initial.get("target_lands", ())
        return {
            str(value.pk if isinstance(value, RokunoheLandRegistry) else value)
            for value in values
        }

    def save(self, commit=True):
        survey = super().save(commit=False)
        was_new = survey._state.adding
        if commit:
            with transaction.atomic():
                survey.save()
                self._save_target_lands(survey, was_new)
        else:
            self.save_m2m = lambda: self._save_target_lands(survey, was_new)
        return survey

    def _save_target_lands(self, survey, was_new: bool) -> None:
        selected_lands = list(self.cleaned_data["target_lands"])
        selected_ids = {land.pk for land in selected_lands}
        current_ids = set(survey.parcels.values_list("land_registry_id", flat=True))
        if not was_new and selected_ids == current_ids:
            return

        if selected_ids:
            survey.parcels.exclude(land_registry_id__in=selected_ids).delete()
        else:
            survey.parcels.all().delete()

        for land in selected_lands:
            if land.pk not in current_ids:
                ForestManagementSurveyParcel.objects.create(
                    survey=survey,
                    land_registry=land,
                )
        survey.capture_area_snapshots()


class ForestManagementSurveyAdminForm(forms.ModelForm):
    """管理画面で意向調査の基本情報を年4桁の日付形式で編集します。"""

    issued_on = FourDigitYearDateField(
        label="発行日",
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": "vDateField"},
        ),
    )
    response_deadline = FourDigitYearDateField(
        label="回答期限",
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": "vDateField"},
        ),
    )

    class Meta:
        model = ForestManagementSurvey
        fields = ("name", "issuer", "issued_on", "response_deadline")

from calendar import monthrange
from datetime import date

from django import forms
from django.core.exceptions import ValidationError

from django.contrib.auth.models import User

from hospital.models import (
    ElectionLedger,
    Election,
    Ward,
    CitySector,
    VotePlace,
    UserAttribute,
    NurseWorkday,
)


class ElectionLedgerCreateForm(forms.ModelForm):
    election = forms.ModelChoiceField(
        queryset=Election.objects.all(),
        label="選挙名*",
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "1"}),
    )

    voter = forms.ModelChoiceField(
        queryset=User.objects.filter(userAttribute__role=UserAttribute.Role.PATIENT),
        label="選挙人氏名*",
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "2"}),
    )

    vote_ward = forms.ModelChoiceField(
        queryset=Ward.objects.all(),
        label="病棟*",
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "3"}),
    )

    vote_city_sector = forms.ModelChoiceField(
        queryset=CitySector.objects.all(),
        label="投票区*",
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "4"}),
    )

    remark = forms.CharField(
        label="備考",
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": "3", "tabindex": "5"}
        ),
    )

    billing_method = forms.ChoiceField(
        choices=ElectionLedger.BillingMethod.choices,
        label="投票用紙請求の方法*",
        initial=2,
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "6"}),
    )

    proxy_billing_request_date = forms.DateField(
        label="代理請求の依頼を受けた日",
        error_messages={
            "invalid": "代理請求の依頼を受けた日を正しく入力してください。"
        },
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "tabindex": "7"}),
    )

    proxy_billing_date = forms.DateField(
        label="代理請求日",
        error_messages={"invalid": "代理請求日を正しく入力してください。"},
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "tabindex": "8"}),
    )

    ballot_received_date = forms.DateField(
        label="投票用紙受領日",
        error_messages={"invalid": "投票用紙受領日を正しく入力してください。"},
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "tabindex": "9"}),
    )

    vote_date = forms.DateField(
        label="投票日",
        error_messages={"invalid": "投票日を正しく入力してください。"},
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "tabindex": "10"}),
    )

    vote_place = forms.ModelChoiceField(
        queryset=VotePlace.objects.all(),
        label="投票場所",
        required=False,
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "11"}),
    )

    vote_observer = forms.ModelChoiceField(
        queryset=User.objects.filter(userAttribute__role=UserAttribute.Role.STAFF),
        label="投票立会人",
        required=False,
        widget=forms.Select(attrs={"class": "form-control", "tabindex": "12"}),
    )

    applied_for_proxy_voting = forms.BooleanField(
        label="代理投票申請の有無",
        required=False,
        initial=False,
        widget=forms.CheckboxInput(
            attrs={
                "class": "form-check-input",
                "style": "margin-left: 20px;",
                "tabindex": "13",
            }
        ),
    )

    delivery_date = forms.DateField(
        label="投票用紙送付日",
        error_messages={"invalid": "投票用紙送付日を正しく入力してください。"},
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "tabindex": "14"}),
    )

    class Meta:
        model = ElectionLedger
        fields = "__all__"


class ElectionLedgerUpdateForm(ElectionLedgerCreateForm):
    pass


class NurseWorkdayForm(forms.ModelForm):
    nurse = forms.ModelChoiceField(
        queryset=User.objects.filter(
            userAttribute__role=UserAttribute.Role.STAFF
        ).order_by("username"),
        label="看護師",
        empty_label="看護師を選択",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    work_date = forms.DateField(
        label="勤務予定日",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )

    class Meta:
        model = NurseWorkday
        fields = ["nurse", "work_date"]


WEEKDAY_CHOICES = [
    ("0", "月曜日"),
    ("1", "火曜日"),
    ("2", "水曜日"),
    ("3", "木曜日"),
    ("4", "金曜日"),
    ("5", "土曜日"),
    ("6", "日曜日"),
]


class NurseScheduleForm(forms.Form):
    """対象月の基本勤務曜日と必要人数を入力する。

    Attributes:
        month: 勤務表を作る月
        required_nurses_per_workday: 各勤務日に必要な看護師数
        minimum_experience_years: 経験者とみなす最低経験年数
        minimum_experienced_nurses_per_workday: 各勤務日に必要な経験者数
        first_week_workdays: 毎週の基本勤務曜日
    """

    month = forms.DateField(
        label="対象月",
        input_formats=["%Y-%m"],
        help_text="YYYY-MM形式で入力してください。例: 2027-01",
        widget=forms.DateInput(
            format="%Y-%m",
            attrs={
                "class": "form-control",
                "type": "text",
                "pattern": r"[0-9]{4}-(0[1-9]|1[0-2])",
                "placeholder": "YYYY-MM",
                "title": "対象月は YYYY-MM 形式で入力してください。",
            },
        ),
    )
    required_nurses_per_workday = forms.IntegerField(
        label="1勤務日に必要な看護師数",
        min_value=1,
        initial=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control form-control-sm", "style": "width: 5rem;"}
        ),
    )
    minimum_experience_years = forms.IntegerField(
        label="経験者とする最低経験年数",
        min_value=0,
        max_value=60,
        initial=5,
        required=False,
        help_text="経験年数は配置判断に使います。新人の指導可否は看護師ごとの設定を使います。",
        widget=forms.NumberInput(
            attrs={"class": "form-control form-control-sm", "style": "width: 5rem;"}
        ),
    )
    minimum_experienced_nurses_per_workday = forms.IntegerField(
        label="1勤務日に必要な経験者数",
        min_value=0,
        initial=0,
        required=False,
        help_text="0の場合は経験者数を必須条件にしません。",
        widget=forms.NumberInput(
            attrs={"class": "form-control form-control-sm", "style": "width: 5rem;"}
        ),
    )
    first_week_workdays = forms.MultipleChoiceField(
        choices=WEEKDAY_CHOICES,
        label="毎週の基本勤務曜日",
        initial=["0", "1", "3", "4"],
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def clean(self):
        cleaned_data = super().clean()
        for field_name in (
            "minimum_experience_years",
            "minimum_experienced_nurses_per_workday",
        ):
            if cleaned_data.get(field_name) is None:
                cleaned_data[field_name] = self.fields[field_name].initial

        required_nurses = cleaned_data.get("required_nurses_per_workday")
        minimum_experienced = cleaned_data.get("minimum_experienced_nurses_per_workday")
        if (
            required_nurses is not None
            and minimum_experienced is not None
            and minimum_experienced > required_nurses
        ):
            self.add_error(
                "minimum_experienced_nurses_per_workday",
                "経験者数は1日に必要な看護師数以下にしてください。",
            )
        return cleaned_data

    def get_work_dates(self, preferred_dates: set[date] | None = None) -> list[date]:
        month = self.cleaned_data["month"]
        workdays = {int(day) for day in self.cleaned_data["first_week_workdays"]}
        preferred_dates = preferred_dates or set()
        return [
            date(month.year, month.month, day)
            for day in range(1, monthrange(month.year, month.month)[1] + 1)
            if date(month.year, month.month, day).weekday() in workdays
            or date(month.year, month.month, day) in preferred_dates
        ]

from datetime import date, timedelta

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
    """2週間の勤務可能日と必要人数から勤務表を作る入力。

    Attributes:
        nurses: 勤務表に含める看護師
        start_date: 1週目の月曜日
        required_nurses_per_workday: 各勤務日に必要な看護師数
        first_week_workdays: 1週目の基本勤務可能曜日
        week2_day_off: 2週目に勤務可能日から外す曜日
        week2_day_on: 2週目に勤務可能日へ加える曜日
    """

    nurses = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(
            userAttribute__role=UserAttribute.Role.STAFF
        ).order_by("username"),
        label="看護師",
        widget=forms.CheckboxSelectMultiple,
    )
    start_date = forms.DateField(
        label="1週目の開始日（月曜日）",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    required_nurses_per_workday = forms.IntegerField(
        label="1勤務日に必要な看護師数",
        min_value=1,
        initial=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control form-control-sm", "style": "width: 5rem;"}
        ),
    )
    first_week_workdays = forms.MultipleChoiceField(
        choices=WEEKDAY_CHOICES,
        label="基本の勤務曜日",
        initial=["0", "1", "3", "4"],
        widget=forms.CheckboxSelectMultiple,
    )
    week2_day_off = forms.ChoiceField(
        choices=WEEKDAY_CHOICES,
        label="2週目に休みにする曜日",
        initial="3",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    week2_day_on = forms.ChoiceField(
        choices=WEEKDAY_CHOICES,
        label="2週目に勤務する曜日",
        initial="2",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and "nurses" not in self.initial:
            self.initial["nurses"] = list(self.fields["nurses"].queryset)

    def clean_start_date(self) -> date:
        start_date = self.cleaned_data["start_date"]
        if start_date.weekday() != 0:
            raise ValidationError("1週目の開始日には月曜日を指定してください。")
        return start_date

    def clean(self) -> dict[str, object]:
        cleaned_data = super().clean()
        first_week_workdays = set(cleaned_data.get("first_week_workdays", []))
        day_off = cleaned_data.get("week2_day_off")
        day_on = cleaned_data.get("week2_day_on")
        nurses = cleaned_data.get("nurses")
        required_nurses = cleaned_data.get("required_nurses_per_workday")

        if not first_week_workdays:
            self.add_error(
                "first_week_workdays", "勤務可能な曜日を1つ以上選択してください。"
            )
        if day_off and first_week_workdays and day_off not in first_week_workdays:
            self.add_error("week2_day_off", "基本の勤務曜日から選択してください。")
        if day_on and first_week_workdays and day_on in first_week_workdays:
            self.add_error("week2_day_on", "基本の勤務曜日以外から選択してください。")
        if nurses and len(nurses) < 2:
            self.add_error("nurses", "看護師を2人以上選択してください。")
        if nurses and required_nurses and required_nurses > len(nurses):
            self.add_error(
                "required_nurses_per_workday",
                "勤務日に必要な人数は、選択した看護師数以下にしてください。",
            )
        return cleaned_data

    def get_work_dates(self) -> list[date]:
        first_week_workdays = {
            int(day) for day in self.cleaned_data["first_week_workdays"]
        }
        second_week_workdays = first_week_workdays.copy()
        second_week_workdays.remove(int(self.cleaned_data["week2_day_off"]))
        second_week_workdays.add(int(self.cleaned_data["week2_day_on"]))
        start_date = self.cleaned_data["start_date"]

        return [
            start_date + timedelta(days=week * 7 + weekday)
            for week, workdays in enumerate((first_week_workdays, second_week_workdays))
            for weekday in sorted(workdays)
        ]

from datetime import date

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from hospital.domain.service.nurse_schedule import NurseScheduleSolverService
from hospital.forms import NurseScheduleForm
from hospital.models import NurseWorkday, NurseWorkdayPreference, UserAttribute


class ExportParameterTests(SimpleTestCase):
    def test_exports_require_election_id(self):
        """シナリオ:
        - 入力: 選挙 ID を含まない帳票出力要求。
        - 処理: 請求一覧と投票管理一覧を GET する。
        - 期待値: 両方が 400 と入力不足を返す。
        """
        for name in ("export_billing_list", "export_voting_management_list"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"hsp:{name}"))
                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Election ID not provided", response.content)


class NurseScheduleSolverTests(SimpleTestCase):
    def test_assignments_respect_preferences_and_required_staffing(self):
        """シナリオ:
        - 入力: 2人を2日間に割り当て、1人の休み希望と別日の勤務希望を指定する。
        - 処理: CP-SATで各日1人の割当を解く。
        - 期待値: 休み希望を避け、勤務希望を優先し、各日の必要人数を満たす。
        """
        first_day = date(2027, 1, 4)
        second_day = date(2027, 1, 5)

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            [first_day, second_day],
            1,
            {(1, first_day)},
            {(1, second_day)},
        )

        self.assertEqual(set(assignments), {(2, first_day), (1, second_day)})

    def test_assignments_keep_workloads_balanced(self):
        """シナリオ:
        - 入力: 3人に4日分の勤務を割り当て、希望の優先差は設定しない。
        - 処理: CP-SATで各日1人の割当を解く。
        - 期待値: 全日を埋め、看護師間の勤務回数の差を1以内にする。
        """
        work_dates = [date(2027, 1, day) for day in (4, 5, 6, 7)]

        assignments = NurseScheduleSolverService.solve(
            [1, 2, 3], work_dates, 1, set(), set()
        )

        self.assertEqual(len(assignments), len(work_dates))
        workloads = [
            sum(nurse_id == candidate_id for nurse_id, _ in assignments)
            for candidate_id in (1, 2, 3)
        ]
        self.assertLessEqual(max(workloads) - min(workloads), 1)

    def test_assignments_are_infeasible_when_everyone_requests_off(self):
        """シナリオ:
        - 入力: ある勤務日に全員が休み希望を出し、1人の配置を求める。
        - 処理: CP-SATで割当可能性を判定する。
        - 期待値: 条件を満たす割当がないためNoneを返す。
        """
        work_date = date(2027, 1, 4)

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            [work_date],
            1,
            {(1, work_date), (2, work_date)},
            set(),
        )

        self.assertIsNone(assignments)

    def test_assignments_follow_contract_work_ratios(self):
        """シナリオ:
        - 入力: 4勤務日、2人、契約稼働率100%と50%の組み合わせ。
        - 処理: 各日1人を契約比率に応じた目標で割り当てる。
        - 期待値: 100%の看護師に3日、50%の看護師に1日を割り当てる。
        """
        work_dates = [date(2027, 1, day) for day in (4, 5, 6, 7)]

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            work_dates,
            1,
            set(),
            set(),
            contract_work_ratios={1: 100, 2: 50},
        )

        workloads = {
            nurse_id: sum(
                assigned_nurse == nurse_id for assigned_nurse, _ in assignments
            )
            for nurse_id in (1, 2)
        }
        self.assertEqual(workloads, {1: 3, 2: 1})
        old_equalized_workloads = {1: 2, 2: 2}
        old_target_deviation = sum(
            abs(150 * old_equalized_workloads[nurse_id] - 4 * ratio)
            for nurse_id, ratio in ((1, 100), (2, 50))
        )
        new_target_deviation = sum(
            abs(150 * workloads[nurse_id] - 4 * ratio)
            for nurse_id, ratio in ((1, 100), (2, 50))
        )
        self.assertEqual(len(assignments), len(work_dates))
        self.assertLess(new_target_deviation, old_target_deviation)

    def test_work_preferences_outweigh_contract_work_ratio(self):
        """シナリオ:
        - 入力: 契約比率0%の看護師が2日とも勤務希望を出す。
        - 処理: 勤務希望を契約目標より高い優先順位で最適化する。
        - 期待値: 2日とも勤務希望を満たす。
        """
        work_dates = [date(2027, 1, 4), date(2027, 1, 5)]
        work_preferences = {(2, work_date) for work_date in work_dates}

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            work_dates,
            1,
            set(),
            work_preferences,
            contract_work_ratios={1: 100, 2: 0},
        )

        self.assertEqual(set(assignments), work_preferences)

    def test_experienced_staffing_minimum_is_a_hard_constraint(self):
        """シナリオ:
        - 入力: 経験2年と10年の看護師、経験者を1人以上必要とする勤務日。
        - 処理: 5年以上を経験者として必要人数1人の割当を解く。
        - 期待値: 10年の看護師が勤務し、経験者配置を満たす。
        """
        work_date = date(2027, 1, 4)

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            [work_date],
            1,
            set(),
            set(),
            experience_years={1: 2, 2: 10},
            minimum_experience_years=5,
            minimum_experienced_nurses_per_workday=1,
        )

        self.assertEqual(assignments, [(2, work_date)])

    def test_supervision_required_staff_are_paired_with_a_supervisor(self):
        """シナリオ:
        - 入力: 1人は要指導、別の看護師は指導可能な勤務日を2日設ける。
        - 処理: 各日2人を割り当て、新人の勤務に指導者を必要とする。
        - 期待値: 要指導の看護師が勤務する日は指導者も勤務する。
        """
        work_dates = [date(2027, 1, 4), date(2027, 1, 5)]
        requiring_supervision = 1
        supervisor = 2

        assignments = NurseScheduleSolverService.solve(
            [1, 2, 3],
            work_dates,
            2,
            set(),
            {(requiring_supervision, work_date) for work_date in work_dates},
            nurses_requiring_supervision={requiring_supervision},
            nurses_can_supervise={supervisor},
        )

        assignments_by_date = {
            work_date: {
                nurse_id
                for nurse_id, assigned_date in assignments
                if assigned_date == work_date
            }
            for work_date in work_dates
        }
        for assigned_nurses in assignments_by_date.values():
            self.assertIn(requiring_supervision, assigned_nurses)
            self.assertIn(supervisor, assigned_nurses)

    def test_consecutive_workday_limit_includes_the_previous_month(self):
        """シナリオ:
        - 入力: 看護師1が月初前の2日間勤務し、上限2日の対象月勤務日を指定する。
        - 処理: 対象月の割当と前月の確定済み勤務を同じ連続期間で判定する。
        - 期待値: 3日連続になる看護師1を対象月に割り当てない。
        """
        work_date = date(2027, 1, 5)

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            [work_date],
            1,
            set(),
            set(),
            max_consecutive_workdays={1: 2, 2: 2},
            fixed_workdays={(1, date(2027, 1, 3)), (1, date(2027, 1, 4))},
        )

        self.assertEqual(assignments, [(2, work_date)])

    def test_weekend_workload_uses_contract_ratios(self):
        """シナリオ:
        - 入力: 2週分の土日勤務と100%・50%の契約比率を指定する。
        - 処理: 週末勤務の公平性を契約比率で最適化する。
        - 期待値: 100%の看護師に3回、50%の看護師に1回を割り当てる。
        """
        weekend_dates = [date(2027, 1, day) for day in (2, 3, 9, 10)]

        assignments = NurseScheduleSolverService.solve(
            [1, 2],
            weekend_dates,
            1,
            set(),
            set(),
            contract_work_ratios={1: 100, 2: 50},
        )

        workloads = {
            nurse_id: sum(
                assigned_nurse == nurse_id for assigned_nurse, _ in assignments
            )
            for nurse_id in (1, 2)
        }
        self.assertEqual(workloads, {1: 3, 2: 1})


class NurseScheduleViewTests(TestCase):
    def setUp(self):
        self.nurses = [self.create_nurse("nurse-one"), self.create_nurse("nurse-two")]

    @staticmethod
    def create_nurse(username):
        nurse = User.objects.create_user(username=username, password="test-password")
        UserAttribute.objects.create(
            user=nurse,
            role=UserAttribute.Role.STAFF,
            address="",
            date_of_birth=date(1990, 1, 1),
        )
        return nurse

    def test_nurse_workday_list_redirects_to_the_schedule_tab(self):
        """シナリオ:
        - 入力: 勤務予定一覧を対象月付きでGETする。
        - 処理: 勤務予定一覧Viewへアクセスする。
        - 期待値: 同じ月を表示する勤務表タブへリダイレクトする。
        """
        response = self.client.get(
            reverse("hsp:nurse_workday_list"), {"month": "2027-01"}
        )

        self.assertRedirects(
            response,
            "/hospital/?tab=schedule&month=2027-01",
            fetch_redirect_response=False,
        )

    def test_preference_cell_cycles_through_off_work_and_unspecified(self):
        """シナリオ:
        - 入力: 看護師と対象月・日を指定して同じセルを3回POSTする。
        - 処理: 希望切替Viewが休み希望、勤務希望、未指定の順に更新する。
        - 期待値: 2回目まで希望状態が変わり、3回目にレコードが削除される。
        """
        nurse = self.nurses[0]
        work_date = date(2027, 1, 5)
        url = reverse("hsp:nurse_workday_preference_toggle")
        data = {"month": "2027-01", "cell": f"{nurse.pk}:{work_date.isoformat()}"}

        for expected in (
            NurseWorkdayPreference.Preference.DAY_OFF,
            NurseWorkdayPreference.Preference.WORK,
        ):
            response = self.client.post(url, data)
            self.assertEqual(response.status_code, 302)
            preference = NurseWorkdayPreference.objects.get(
                nurse=nurse, work_date=work_date
            )
            self.assertEqual(preference.preference, expected)

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            NurseWorkdayPreference.objects.filter(
                nurse=nurse, work_date=work_date
            ).exists()
        )

    def test_manual_workday_can_be_created_updated_and_deleted(self):
        """シナリオ:
        - 入力: 勤務予定を作成し、別の看護師へ変更した後に削除する。
        - 処理: 作成・更新・削除Viewへ対象月付きでPOSTする。
        - 期待値: 各操作後に勤務予定の内容と選択月への遷移が正しい。
        """
        first_nurse, second_nurse = self.nurses
        month_query = "?month=2027-01"
        create_url = reverse("hsp:nurse_workday_create") + month_query
        response = self.client.post(
            create_url,
            {"nurse": first_nurse.pk, "work_date": "2027-01-05", "month": "2027-01"},
        )
        self.assertEqual(response.status_code, 302)
        workday = NurseWorkday.objects.get()
        self.assertEqual(workday.nurse, first_nurse)
        self.assertEqual(workday.work_date, date(2027, 1, 5))

        update_url = (
            reverse("hsp:nurse_workday_update", args=[workday.pk]) + month_query
        )
        response = self.client.post(
            update_url,
            {"nurse": second_nurse.pk, "work_date": "2027-01-06", "month": "2027-01"},
        )
        self.assertEqual(response.status_code, 302)
        workday.refresh_from_db()
        self.assertEqual(workday.nurse, second_nurse)
        self.assertEqual(workday.work_date, date(2027, 1, 6))

        delete_url = (
            reverse("hsp:nurse_workday_delete", args=[workday.pk]) + month_query
        )
        response = self.client.post(delete_url, {"month": "2027-01"})

        self.assertEqual(response.status_code, 302)
        self.assertFalse(NurseWorkday.objects.exists())

    def test_schedule_generation_rejects_invalid_month_without_replacing_assignments(
        self,
    ):
        """シナリオ:
        - 入力: 既存予定がある状態で、存在しない月を送信する。
        - 処理: 勤務表作成Viewで対象月を検証する。
        - 期待値: 入力エラーを表示し、既存予定を変更しない。
        """
        nurse = self.nurses[0]
        work_date = date(2027, 1, 4)
        NurseWorkday.objects.create(nurse=nurse, work_date=work_date)

        response = self.client.post(
            reverse("hsp:nurse_workday_schedule_create"),
            {
                "month": "2027-88",
                "required_nurses_per_workday": 1,
                "first_week_workdays": ["0"],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("month", response.context["form"].errors)
        self.assertEqual(
            list(NurseWorkday.objects.values_list("nurse_id", "work_date")),
            [(nurse.pk, work_date)],
        )

    def test_schedule_generation_uses_preferences_and_replaces_month_assignments(self):
        """シナリオ:
        - 入力: 月曜を基本勤務日とし、1人の休み希望・勤務希望と月内の既存予定を登録する。
        - 処理: 対象月の勤務表を1人/日で自動作成する。
        - 期待値: 月曜と勤務希望日を埋め、休み希望を避け、月内の旧予定を置き換える。
        """
        first_nurse, second_nurse = self.nurses
        day_off = date(2027, 1, 4)
        work_preference = date(2027, 1, 5)
        NurseWorkdayPreference.objects.create(
            nurse=first_nurse,
            work_date=day_off,
            preference=NurseWorkdayPreference.Preference.DAY_OFF,
        )
        NurseWorkdayPreference.objects.create(
            nurse=first_nurse,
            work_date=work_preference,
            preference=NurseWorkdayPreference.Preference.WORK,
        )
        NurseWorkday.objects.create(nurse=first_nurse, work_date=date(2027, 1, 31))

        response = self.client.post(
            reverse("hsp:nurse_workday_schedule_create"),
            {
                "month": "2027-01",
                "required_nurses_per_workday": 1,
                "first_week_workdays": ["0"],
            },
        )

        self.assertEqual(response.status_code, 302)
        assignments = set(
            NurseWorkday.objects.filter(
                work_date__year=2027, work_date__month=1
            ).values_list("nurse_id", "work_date")
        )
        self.assertEqual(len(assignments), 5)
        self.assertIn((second_nurse.pk, day_off), assignments)
        self.assertIn((first_nurse.pk, work_preference), assignments)
        self.assertFalse(
            NurseWorkday.objects.filter(work_date=date(2027, 1, 31)).exists()
        )

    def test_schedule_generation_pairs_staff_who_require_supervision(self):
        """シナリオ:
        - 入力: 新人の指導が必要で、もう1人を指導可能として登録する。
        - 処理: 2人必要な月曜勤務表を自動作成する。
        - 期待値: 新人と指導者が各勤務日に同時に配置される。
        """
        junior, supervisor = self.nurses
        junior.userAttribute.requires_supervision = True
        junior.userAttribute.save(update_fields=["requires_supervision"])
        supervisor.userAttribute.can_supervise_new_staff = True
        supervisor.userAttribute.save(update_fields=["can_supervise_new_staff"])

        response = self.client.post(
            reverse("hsp:nurse_workday_schedule_create"),
            {
                "month": "2027-01",
                "required_nurses_per_workday": 2,
                "first_week_workdays": ["0"],
            },
        )

        self.assertEqual(response.status_code, 302)
        assignments_by_date = {}
        for nurse_id, work_date in NurseWorkday.objects.filter(
            work_date__year=2027, work_date__month=1
        ).values_list("nurse_id", "work_date"):
            assignments_by_date.setdefault(work_date, set()).add(nurse_id)
        self.assertTrue(assignments_by_date)
        self.assertTrue(
            all(
                assigned_nurses == {junior.pk, supervisor.pk}
                for assigned_nurses in assignments_by_date.values()
            )
        )

    def test_schedule_generation_includes_previous_month_work_in_streak_limit(self):
        """シナリオ:
        - 入力: 1人が12月30日と31日に勤務し、連続勤務上限を2日にする。
        - 処理: 1月の金曜日勤務表を自動作成する。
        - 期待値: 1月1日の勤務にその看護師を割り当てず、12月勤務は維持する。
        """
        first_nurse, second_nurse = self.nurses
        first_nurse.userAttribute.max_consecutive_workdays = 2
        first_nurse.userAttribute.save(update_fields=["max_consecutive_workdays"])
        prior_workdays = [date(2026, 12, 30), date(2026, 12, 31)]
        NurseWorkday.objects.bulk_create(
            [
                NurseWorkday(nurse=first_nurse, work_date=work_date)
                for work_date in prior_workdays
            ]
        )

        response = self.client.post(
            reverse("hsp:nurse_workday_schedule_create"),
            {
                "month": "2027-01",
                "required_nurses_per_workday": 1,
                "first_week_workdays": ["4"],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            NurseWorkday.objects.filter(
                nurse=second_nurse, work_date=date(2027, 1, 1)
            ).exists()
        )
        self.assertEqual(
            set(
                NurseWorkday.objects.filter(work_date__in=prior_workdays).values_list(
                    "nurse_id", "work_date"
                )
            ),
            {(first_nurse.pk, work_date) for work_date in prior_workdays},
        )

    def test_schedule_form_rejects_experienced_minimum_above_staffing(self):
        """シナリオ:
        - 入力: 1勤務日に必要な人数1人、経験者の最低人数2人を指定する。
        - 処理: 勤務表フォームの入力検証を行う。
        - 期待値: 両立しない設定を経験者数フィールドのエラーにする。
        """
        form = NurseScheduleForm(
            {
                "month": "2027-01",
                "required_nurses_per_workday": "1",
                "minimum_experienced_nurses_per_workday": "2",
                "minimum_experience_years": "5",
                "first_week_workdays": ["0"],
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn(
            "経験者数は1日に必要な看護師数以下にしてください。",
            form.errors["minimum_experienced_nurses_per_workday"],
        )

    def test_schedule_generation_reports_a_day_with_no_available_nurses(self):
        """シナリオ:
        - 入力: 月曜を基本勤務日とし、特定の月曜に全看護師が休み希望を出す。
        - 処理: その月の勤務表を1人/日で自動作成する。
        - 期待値: 不可能な勤務日を除外せず、条件の衝突を画面に表示する。
        """
        work_date = date(2027, 1, 4)
        NurseWorkdayPreference.objects.bulk_create(
            [
                NurseWorkdayPreference(
                    nurse=nurse,
                    work_date=work_date,
                    preference=NurseWorkdayPreference.Preference.DAY_OFF,
                )
                for nurse in self.nurses
            ]
        )

        response = self.client.post(
            reverse("hsp:nurse_workday_schedule_create"),
            {
                "month": "2027-01",
                "required_nurses_per_workday": 1,
                "first_week_workdays": ["0"],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "休み希望と必要人数が両立しません")
        self.assertFalse(NurseWorkday.objects.exists())

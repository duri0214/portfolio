from datetime import date, timedelta

from ortools.sat.python import cp_model


class NurseScheduleSolverService:
    """勤務上のハード制約を守り、希望・契約割合・週末負担を最適化する。"""

    @staticmethod
    def solve(
        nurse_ids: list[int],
        work_dates: list[date],
        required_nurses_per_workday: int,
        day_off_preferences: set[tuple[int, date]],
        work_preferences: set[tuple[int, date]],
        *,
        experience_years: dict[int, int] | None = None,
        minimum_experience_years: int = 0,
        minimum_experienced_nurses_per_workday: int = 0,
        nurses_requiring_supervision: set[int] | None = None,
        nurses_can_supervise: set[int] | None = None,
        contract_work_ratios: dict[int, int] | None = None,
        max_consecutive_workdays: dict[int, int] | None = None,
        fixed_workdays: set[tuple[int, date]] | None = None,
    ) -> list[tuple[int, date]] | None:
        """CP-SATで各勤務日の看護師を割り当てる。

        Args:
            nurse_ids: 勤務表に含める看護師ID
            work_dates: 看護師を割り当てる日付
            required_nurses_per_workday: 各勤務日に必要な看護師数
            day_off_preferences: 看護師ごとの休み希望
            work_preferences: 看護師ごとの勤務希望
            experience_years: 看護師ごとの経験年数
            minimum_experience_years: 経験者とみなす最低経験年数
            minimum_experienced_nurses_per_workday: 1勤務日に必要な経験者数
            nurses_requiring_supervision: 指導者との勤務が必要な看護師ID
            nurses_can_supervise: 指導者になれる看護師ID
            contract_work_ratios: 看護師ごとの契約稼働率 (0〜100)
            max_consecutive_workdays: 看護師ごとの連続勤務上限
            fixed_workdays: 対象月外に確定済みの勤務 (看護師ID, 日付)

        Returns:
            勤務日と看護師IDの組み合わせ。条件を満たす割当がない場合はNone。
        """
        nurse_ids = list(dict.fromkeys(nurse_ids))
        work_dates = sorted(set(work_dates))
        if (
            not nurse_ids
            or not work_dates
            or required_nurses_per_workday < 1
            or minimum_experience_years < 0
            or minimum_experienced_nurses_per_workday < 0
            or minimum_experienced_nurses_per_workday > required_nurses_per_workday
        ):
            return None

        experience_years = experience_years or {}
        nurses_requiring_supervision = nurses_requiring_supervision or set()
        nurses_can_supervise = nurses_can_supervise or set()
        contract_work_ratios = contract_work_ratios or {}
        max_consecutive_workdays = max_consecutive_workdays or {}
        fixed_workdays = fixed_workdays or set()

        ratios = {
            nurse_id: contract_work_ratios.get(nurse_id, 100) for nurse_id in nurse_ids
        }
        if any(ratio < 0 or ratio > 100 for ratio in ratios.values()):
            return None
        total_ratio = sum(ratios.values())
        if total_ratio == 0:
            ratios = {nurse_id: 1 for nurse_id in nurse_ids}
            total_ratio = len(nurse_ids)

        if any(
            limit < 1
            for nurse_id, limit in max_consecutive_workdays.items()
            if nurse_id in nurse_ids
        ):
            return None

        available_nurses_by_date = {
            work_date: [
                nurse_id
                for nurse_id in nurse_ids
                if (nurse_id, work_date) not in day_off_preferences
            ]
            for work_date in work_dates
        }
        if any(
            len(available_nurses) < required_nurses_per_workday
            for available_nurses in available_nurses_by_date.values()
        ):
            return None

        model = cp_model.CpModel()
        assignments = {
            (nurse_id, work_date): model.new_bool_var(
                f"nurse_{nurse_id}_{work_date:%Y%m%d}"
            )
            for work_date, available_nurses in available_nurses_by_date.items()
            for nurse_id in available_nurses
        }

        for work_date, available_nurses in available_nurses_by_date.items():
            model.add(
                sum(assignments[(nurse_id, work_date)] for nurse_id in available_nurses)
                == required_nurses_per_workday
            )

        experienced_nurses = [
            nurse_id
            for nurse_id in nurse_ids
            if experience_years.get(nurse_id, -1) >= minimum_experience_years
        ]
        for work_date, available_nurses in available_nurses_by_date.items():
            if minimum_experienced_nurses_per_workday:
                model.add(
                    sum(
                        assignments[(nurse_id, work_date)]
                        for nurse_id in available_nurses
                        if nurse_id in experienced_nurses
                    )
                    >= minimum_experienced_nurses_per_workday
                )

            for nurse_id in available_nurses:
                if nurse_id not in nurses_requiring_supervision:
                    continue
                mentors = [
                    mentor_id
                    for mentor_id in available_nurses
                    if mentor_id in nurses_can_supervise and mentor_id != nurse_id
                ]
                model.add(
                    assignments[(nurse_id, work_date)]
                    <= sum(assignments[(mentor_id, work_date)] for mentor_id in mentors)
                )

        def is_assigned(nurse_id: int, work_date: date):
            if work_date in work_date_set:
                return assignments.get((nurse_id, work_date), 0)
            return int((nurse_id, work_date) in fixed_workdays)

        work_date_set = set(work_dates)
        maximum_limit = max(
            (
                limit
                for nurse_id, limit in max_consecutive_workdays.items()
                if nurse_id in nurse_ids
            ),
            default=0,
        )
        if maximum_limit:
            first_date = work_dates[0] - timedelta(days=maximum_limit)
            last_date = work_dates[-1] + timedelta(days=maximum_limit)
            calendar_dates = [
                first_date + timedelta(days=offset)
                for offset in range((last_date - first_date).days + 1)
            ]
            for nurse_id in nurse_ids:
                limit = max_consecutive_workdays.get(nurse_id)
                if limit is None:
                    continue
                for start in range(len(calendar_dates) - limit):
                    window = calendar_dates[start : start + limit + 1]
                    if not any(work_date in work_date_set for work_date in window):
                        continue
                    model.add(
                        sum(is_assigned(nurse_id, work_date) for work_date in window)
                        <= limit
                    )

        total_work_slots = len(work_dates) * required_nurses_per_workday
        workloads = {
            nurse_id: sum(
                assignments.get((nurse_id, work_date), 0) for work_date in work_dates
            )
            for nurse_id in nurse_ids
        }
        contract_deviations = []
        for nurse_id in nurse_ids:
            deviation_bound = (
                total_ratio * len(work_dates) + total_work_slots * ratios[nurse_id]
            )
            deviation = model.new_int_var(
                0, deviation_bound, f"contract_deviation_{nurse_id}"
            )
            model.add_abs_equality(
                deviation,
                total_ratio * workloads[nurse_id] - total_work_slots * ratios[nurse_id],
            )
            contract_deviations.append(deviation)

        weekend_dates = [
            work_date for work_date in work_dates if work_date.weekday() >= 5
        ]
        weekend_work_slots = len(weekend_dates) * required_nurses_per_workday
        weekend_deviations = []
        for nurse_id in nurse_ids:
            deviation_bound = (
                total_ratio * len(weekend_dates) + weekend_work_slots * ratios[nurse_id]
            )
            deviation = model.new_int_var(
                0, deviation_bound, f"weekend_deviation_{nurse_id}"
            )
            model.add_abs_equality(
                deviation,
                total_ratio
                * sum(
                    assignments.get((nurse_id, work_date), 0)
                    for work_date in weekend_dates
                )
                - weekend_work_slots * ratios[nurse_id],
            )
            weekend_deviations.append(deviation)

        preferred_assignments = sum(
            assignments.get(pair, 0)
            for pair in work_preferences
            if pair[1] in work_date_set
        )
        maximum_contract_deviation = 2 * total_work_slots * total_ratio
        maximum_weekend_deviation = 2 * weekend_work_slots * total_ratio
        contract_weight = maximum_weekend_deviation + 1
        preference_weight = (
            maximum_contract_deviation * contract_weight + maximum_weekend_deviation + 1
        )
        model.minimize(
            sum(contract_deviations) * contract_weight
            + sum(weekend_deviations)
            - preferred_assignments * preference_weight
        )

        solver = cp_model.CpSolver()
        status = solver.solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None

        return [
            (nurse_id, work_date)
            for work_date in work_dates
            for nurse_id in available_nurses_by_date[work_date]
            if solver.value(assignments[(nurse_id, work_date)])
        ]

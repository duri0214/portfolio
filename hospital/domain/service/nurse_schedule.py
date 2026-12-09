from datetime import date

from ortools.sat.python import cp_model


class NurseScheduleSolverService:
    """休み希望を守り、勤務希望と勤務数の均等化を考慮して割り当てる。"""

    @staticmethod
    def solve(
        nurse_ids: list[int],
        work_dates: list[date],
        required_nurses_per_workday: int,
        day_off_preferences: set[tuple[int, date]],
        work_preferences: set[tuple[int, date]],
    ) -> list[tuple[int, date]] | None:
        """CP-SATで各勤務日の看護師を割り当てる。

        Args:
            nurse_ids: 勤務表に含める看護師ID
            work_dates: 看護師を割り当てる日付
            required_nurses_per_workday: 各勤務日に必要な看護師数
            day_off_preferences: 看護師ごとの休み希望
            work_preferences: 看護師ごとの勤務希望

        Returns:
            勤務日と看護師IDの組み合わせ。条件を満たす割当がない場合はNone。
        """
        if not nurse_ids or not work_dates or required_nurses_per_workday < 1:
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
            for nurse_id in nurse_ids
            for work_date in work_dates
            if (nurse_id, work_date) not in day_off_preferences
        }

        for work_date in work_dates:
            model.add(
                sum(
                    assignments[(nurse_id, work_date)]
                    for nurse_id in available_nurses_by_date[work_date]
                )
                == required_nurses_per_workday
            )

        nurse_workloads = [
            sum(
                assignments[(nurse_id, work_date)]
                for work_date in work_dates
                if (nurse_id, work_date) in assignments
            )
            for nurse_id in nurse_ids
        ]
        maximum_workload = model.new_int_var(0, len(work_dates), "maximum_workload")
        minimum_workload = model.new_int_var(0, len(work_dates), "minimum_workload")
        for workload in nurse_workloads:
            model.add(workload <= maximum_workload)
            model.add(workload >= minimum_workload)

        preferred_assignments = sum(
            assignments[pair] for pair in work_preferences if pair in assignments
        )
        preference_weight = len(work_dates) + 1
        model.maximize(
            preferred_assignments * preference_weight
            - (maximum_workload - minimum_workload)
        )

        solver = cp_model.CpSolver()
        status = solver.solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None

        return [
            (nurse_id, work_date)
            for work_date in work_dates
            for nurse_id in nurse_ids
            if (nurse_id, work_date) in assignments
            and solver.value(assignments[(nurse_id, work_date)])
        ]

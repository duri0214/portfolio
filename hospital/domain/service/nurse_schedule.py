from datetime import date

from django.contrib.auth.models import User
from ortools.sat.python import cp_model


class NurseScheduleSolverService:
    """勤務可能日と必要人数を満たし、看護師ごとの勤務数を均等にする。"""

    @staticmethod
    def solve(
        nurses: list[User],
        work_dates: list[date],
        required_nurses_per_workday: int,
    ) -> list[tuple[User, date]] | None:
        """CP-SATで各勤務日に割り当てる看護師を求める。

        Args:
            nurses: 勤務表に含める看護師
            work_dates: 看護師を割り当てる日付
            required_nurses_per_workday: 各勤務日に必要な看護師数

        Returns:
            勤務日と看護師の組み合わせ。条件を満たす割当がない場合はNone。
        """
        model = cp_model.CpModel()
        assignments = {
            (nurse.pk, work_date): model.new_bool_var(
                f"nurse_{nurse.pk}_{work_date:%Y%m%d}"
            )
            for nurse in nurses
            for work_date in work_dates
        }

        for work_date in work_dates:
            model.add(
                sum(assignments[(nurse.pk, work_date)] for nurse in nurses)
                == required_nurses_per_workday
            )

        total_assignments = len(work_dates) * required_nurses_per_workday
        minimum_assignments = total_assignments // len(nurses)
        maximum_assignments = (total_assignments + len(nurses) - 1) // len(nurses)
        for nurse in nurses:
            nurse_assignments = sum(
                assignments[(nurse.pk, work_date)] for work_date in work_dates
            )
            model.add(minimum_assignments <= nurse_assignments)
            model.add(nurse_assignments <= maximum_assignments)

        solver = cp_model.CpSolver()
        status = solver.solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None

        return [
            (nurse, work_date)
            for work_date in work_dates
            for nurse in nurses
            if solver.value(assignments[(nurse.pk, work_date)])
        ]

class ObservationService:
    """Toolの使用状況を集計する。"""

    @staticmethod
    def summarize(records):
        """評価用の実行記録を扱う。"""
        names = sorted(
            {name for run in records for name in run.registered_tools}
            | {call["name"] for run in records for call in run.calls}
        )
        total_calls = sum(len(run.calls) for run in records)
        rows = []
        for name in names:
            eligible = sum(name in run.registered_tools for run in records)
            selected = sum(
                name in run.registered_tools
                and any(call["name"] == name for call in run.calls)
                for run in records
            )
            calls = [
                call for run in records for call in run.calls if call["name"] == name
            ]
            observed = [call for call in calls if call["succeeded"] is not None]
            successes = sum(call["succeeded"] for call in observed)
            rows.append(
                {
                    "name": name,
                    "eligible": eligible,
                    "selected": selected,
                    "calls": len(calls),
                    "observed": len(observed),
                    "successes": successes,
                    "usage": round(100 * selected / eligible, 1) if eligible else None,
                    "share": (
                        round(100 * len(calls) / total_calls, 1)
                        if total_calls
                        else None
                    ),
                    "success": (
                        round(100 * successes / len(observed), 1) if observed else None
                    ),
                }
            )
        return rows

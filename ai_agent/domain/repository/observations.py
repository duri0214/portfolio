from ai_agent.models import ExecutionObservation


class ObservationRepository:
    """Agent実行の観測記録を保存・取得する。"""

    @staticmethod
    def save_game(run, model_name, registered_tools, expected_chain):
        """入出力本文を除き実行IDで重複なく保存する。"""
        results = {result.call_id: result for result in run.tool_results}
        calls = []
        seen = set()
        for call in run.tool_calls:
            if call.call_id in seen:
                continue
            seen.add(call.call_id)
            result = results.get(call.call_id)
            calls.append(
                {
                    "id": call.call_id,
                    "name": call.name,
                    "sequence": call.sequence,
                    "succeeded": result.succeeded if result else None,
                }
            )
        ExecutionObservation.objects.get_or_create(
            run_id=run.run_id,
            defaults={
                "domain": "game",
                "model_name": model_name,
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "status": run.status.value,
                "registered_tools": registered_tools,
                "calls": calls,
                "expected_chain": list(expected_chain),
            },
        )

    @staticmethod
    def list(domain, start=None, end=None, status=None):
        """評価用の実行記録を扱う。"""
        records = ExecutionObservation.objects.filter(domain=domain)
        if start:
            records = records.filter(started_at__date__gte=start)
        if end:
            records = records.filter(started_at__date__lte=end)
        if status:
            records = records.filter(status=status)
        return list(records.order_by("-started_at"))

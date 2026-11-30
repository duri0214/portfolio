from django.db import models


class ExecutionObservation(models.Model):
    """Agent実行の評価用記録。取引先調査の出典付き調査結果を保存する。

    Attributes:
        run_id: 実行ID。
        domain: ドメイン。
        model_name: モデル名。
        started_at: 開始日時。
        completed_at: 終了日時。
        status: 実行状態。
        registered_tools: 登録Tool一覧。
        calls: Tool呼び出しと結果状態。
        expected_chain: 期待Chain。
        usage: 利用量（取得できた場合のみ）。
        evidence: 取引先調査の根拠と出典。
        due_diligence_findings: 取引先調査の出典付き調査結果。
        investigation_input: 再調査に使う企業名・所在地・目的。
    """

    run_id = models.CharField("実行ID", max_length=64, primary_key=True)
    domain = models.CharField("ドメイン", max_length=32, db_index=True)
    model_name = models.CharField("モデル", max_length=128)
    started_at = models.DateTimeField("開始日時", db_index=True)
    completed_at = models.DateTimeField("終了日時", null=True)
    status = models.CharField("実行状態", max_length=32)
    registered_tools = models.JSONField("登録Tool")
    calls = models.JSONField("Tool呼び出し")
    expected_chain = models.JSONField("期待Chain", null=True)
    usage = models.JSONField("利用量", null=True)
    evidence = models.JSONField("出典と根拠", default=list)
    due_diligence_findings = models.JSONField("取引先調査結果", default=list)
    investigation_input = models.JSONField("取引先調査の入力", default=dict)

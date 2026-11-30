def migrate_investigation_domain(apps, schema_editor):
    """既存の取引先調査を新しいドメイン名へ移行する。"""
    observation = apps.get_model("ai_agent", "ExecutionObservation")
    observation.objects.using(schema_editor.connection.alias).filter(
        domain="dd"
    ).update(domain="due_diligence")

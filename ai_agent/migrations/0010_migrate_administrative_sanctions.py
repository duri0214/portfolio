from django.db import migrations


def migrate_sanctions(apps, schema_editor):
    """保存済みの行政処分を新しい調査項目へ移す。"""
    observation = apps.get_model("ai_agent", "ExecutionObservation")
    records = observation.objects.using(schema_editor.connection.alias).filter(
        domain="due_diligence"
    )
    updated = []
    for record in records.iterator():
        findings = record.due_diligence_findings or []
        sources = {
            (item.get("call_id"), item.get("sanction_url"))
            for item in findings
            if item.get("topic") == "許認可・行政処分" and item.get("sanction_url")
        }
        for item in findings:
            if item.get("topic") == "許認可・行政処分":
                item["topic"] = "行政処分"
        evidence = record.evidence or []
        evidence.extend(
            {**item, "topic": "行政処分"}
            for item in list(evidence)
            if item.get("topic") == "許認可・行政処分"
            and (
                (item.get("call_id"), item.get("url")) in sources
                or item.get("kind") == "unconfirmed"
            )
        )
        for call in record.calls or []:
            if call.get("name") == "licenses_and_sanctions":
                call["name"] = "administrative_sanctions"
        record.registered_tools = [
            "administrative_sanctions" if name == "licenses_and_sanctions" else name
            for name in record.registered_tools or []
        ]
        record.due_diligence_findings = findings
        record.evidence = evidence
        updated.append(record)
    if updated:
        records.bulk_update(
            updated, ["due_diligence_findings", "evidence", "calls", "registered_tools"]
        )


class Migration(migrations.Migration):
    dependencies = [("ai_agent", "0009_migrate_investigation_domain")]

    operations = [migrations.RunPython(migrate_sanctions)]

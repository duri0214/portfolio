import tldextract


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

    @staticmethod
    def chains(records):
        """期待Chainがある実行について、順序を含む一致件数を返す。"""
        candidates = [
            record
            for record in records
            if record.expected_chain is not None and record.status == "completed"
        ]
        matches = sum(
            record.expected_chain == [call["name"] for call in record.calls]
            for record in candidates
        )
        return {"matched": matches, "total": len(candidates)}

    @staticmethod
    def sources(records):
        """DD出典を登録可能ドメインとホスト別にまとめ、実行へ辿れるようにする。"""
        extractor = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
        groups = {}
        topics = set()
        cited_topics = set()
        for record in records:
            for source in record.evidence:
                if source["topic"]:
                    topics.add((record.run_id, source["topic"]))
                    if source["kind"] == "citation":
                        cited_topics.add((record.run_id, source["topic"]))
                if source["kind"] == "unconfirmed":
                    continue
                extracted = extractor(source["host"])
                domain = extracted.top_domain_under_public_suffix or source["host"]
                key = (domain, source["host"], source["kind"])
                groups.setdefault(key, []).append(
                    {
                        "url": source["url"],
                        "run_id": record.run_id,
                        "observed_at": record.completed_at,
                        "topic": source["topic"],
                        "call_id": source["call_id"],
                    }
                )
        return (
            [
                {"domain": key[0], "host": key[1], "kind": key[2], "items": items}
                for key, items in sorted(groups.items())
            ],
            len(cited_topics),
            len(topics),
        )

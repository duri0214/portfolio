from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from support import exercise


def prepare_app(data, monkeypatch):
    stats = SimpleNamespace(
        total_chunk_count=0,
        total_character_count=0,
        total_source_count=0,
        word_frequencies=[],
        source_volumes=[],
        date_volumes=[],
    )
    stats_service = MagicMock()
    stats_service.return_value.build_stats.return_value = stats
    monkeypatch.setattr(
        "llm_chat.views.RokunoheMinutesCollectionStatsService", stats_service
    )
    repository = MagicMock()
    repository.return_value.count_collection_items.return_value = 0
    repository.return_value.list_collection_items.return_value = []
    monkeypatch.setattr("llm_chat.views.RokunoheMinutesRagRepository", repository)
    return {}


@pytest.mark.django_db(transaction=True)
def test_llm_chat_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/llm_chat/", "page", 200, False),
        ("/llm_chat/rokunohe-minutes/", "page", 200, False),
        ("/llm_chat/riddle_admin/", "page", 200, False),
        ("/llm_chat/openai-rag-pdfs/", "page", 200, True),
        ("/llm_chat/openai-rag-pdfs/collection-viewer/", "page", 200, True),
        ("/llm_chat/rokunohe-collection-stats/", "page", 200, True),
        ("/llm_chat/rokunohe-collection-viewer/", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "llm_chat",
        cases,
        django_routes=(
            "llm:sync_response",
            "llm:riddle_csv_upload",
            "llm:streaming_result_save",
            "llm:clear_chat_logs",
            "llm:riddle_sample_csv",
            "llm:streaming_response",
            "llm:openai_rag_pdf_upload",
            "/llm_chat/openai-rag-pdfs/1/delete/",
            "llm:openai_rag_pdf_collection_delete_all",
            "llm:rokunohe_pdf_download",
            "llm:rokunohe_pdf_single_import",
            "llm:rokunohe_vector_db_reset",
            "/llm_chat/openai-rag-pdfs/samples/e2e-missing.pdf/",
        ),
    )

from types import SimpleNamespace
from unittest.mock import MagicMock

from django.contrib.auth import get_user_model
import pytest
from playwright.sync_api import expect

from lib.llm.valueobject.completion import StreamResponse
from support import exercise


def prepare_app(data, monkeypatch):
    # 未認証画面は既存のゲストユーザー (pk=1) を参照する。
    get_user_model().objects.get_or_create(pk=1, defaults={"username": "e2e-guest"})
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
    monkeypatch.setattr(
        "llm_chat.views.UseCaseFactory.create",
        lambda *args, **kwargs: SimpleNamespace(
            execute=lambda **execute_kwargs: iter(
                [
                    StreamResponse(content="固定応答です", finish_reason=None),
                    StreamResponse(content="", finish_reason="stop"),
                ]
            )
        ),
    )
    return {}


def check_admin_navigation(page, context, live_server, data):
    path = live_server.url + "/llm_chat/"
    page.add_init_script("""
        window.Cookies = window.Cookies || {
            get(name) {
                const cookie = document.cookie
                    .split(";")
                    .map((value) => value.trim())
                    .find((value) => value.startsWith(`${name}=`));
                return cookie ? decodeURIComponent(cookie.slice(name.length + 1)) : undefined;
            },
        };
        """)
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="RAG PDF管理")).to_be_disabled()
    expect(page.locator("#sendButton")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_role("button", name="RAG PDF管理")).to_be_disabled()
    with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
        page.locator("#id_question").fill("一般ユーザーからの画面テストの質問")
        page.locator("#sendButton").click()
        expect(page.get_by_text("固定応答です", exact=True)).to_be_visible(
            timeout=10000
        )
    expect(page.get_by_role("button", name="RAG PDF管理")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload(wait_until="domcontentloaded")
    page.get_by_role("link", name="RAG PDF管理").click()
    assert "/llm_chat/openai-rag-pdfs/" in page.url


@pytest.mark.django_db(transaction=True)
def test_llm_chat_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 権限別の管理導線とチャットの有効状態を確認し、一般ユーザーとして固定応答を送信して自動再読み込みを待つ。
    - 期待値: ゲストはチャットと管理操作が無効、一般ユーザーはチャットでき管理操作は不可、管理者は管理画面へ移動できる。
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
        extra_check=lambda page, context, server: check_admin_navigation(
            page, context, server, data
        ),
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

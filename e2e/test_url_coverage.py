from pathlib import Path

from django.urls import get_resolver

from support import url_owner, url_patterns


def test_url_apps_have_tests():
    """シナリオ:
    - 入力: 設定済み URL とテストファイル。
    - 処理: アプリごとに対応するテストの有無を確認する。
    - 期待値: API 専用アプリを除き、すべてのアプリに画面テストが存在する。
    """
    apps = {url_owner(route) for route in url_patterns(get_resolver().url_patterns)}
    test_apps = {
        path.stem.removeprefix("test_")
        for path in Path(__file__).parent.glob("test_*.py")
    }
    # LINE のコールバックは画面を持たず、linebot_engine/tests.py で確認する。
    api_only_apps = {"linebot_engine"}
    assert (
        not apps - test_apps - api_only_apps
    ), f"URL apps without tests: {sorted(apps - test_apps - api_only_apps)}"

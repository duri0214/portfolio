from pathlib import Path

from django.urls import get_resolver

from support import url_owner, url_patterns


def test_url_apps_have_tests():
    """シナリオ:
    - 入力: 設定済み URL とテストファイル。
    - 処理: アプリごとに対応するテストの有無を確認する。
    - 期待値: すべてのアプリにテストファイルが存在する。
    """
    apps = {url_owner(route) for route in url_patterns(get_resolver().url_patterns)}
    test_apps = {
        path.stem.removeprefix("test_")
        for path in Path(__file__).parent.glob("test_*.py")
    }
    assert not apps - test_apps, f"URL apps without tests: {sorted(apps - test_apps)}"

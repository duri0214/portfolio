import pytest

from support import exercise
from welfare_services.models import Facility


def prepare_app(data, monkeypatch):
    facility = Facility.objects.create(name="E2E", address="E2E")
    return {"facility": facility}


@pytest.mark.django_db(transaction=True)
def test_welfare_services_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/welfare_services/facility-availability/complete/", "page", 200, False),
        ("/welfare_services/", "page", 200, False),
        ("/welfare_services/facilities/", "page", 200, False),
        ("/welfare_services/facility-availability/create/", "page", 200, False),
        (f"/welfare_services/facilities/{data['facility'].pk}/", "page", 200, False),
        ("/welfare_services/fetch-facilities/", "request", 405, False),
    ]
    exercise(live_server, data, "welfare_services", cases)

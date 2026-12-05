from datetime import date

import pytest

from hospital.models import City, CitySector, Election, ElectionLedger, Ward, WardType
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    ward_type = WardType.objects.create(name="E2E")
    ward = Ward.objects.create(abbreviation="E2E", name="E2E", ward_type=ward_type)
    city = City.objects.create(name="E2E")
    sector = CitySector.objects.create(name="E2E", city=city)
    election = Election.objects.create(name="E2E", execution_date=date(2025, 1, 1))
    ledger = ElectionLedger.objects.create(
        election=election, voter=user, vote_ward=ward, vote_city_sector=sector
    )
    return {"ledger": ledger}


@pytest.mark.django_db(transaction=True)
def test_hospital_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/hospital/", "page", 200, False),
        ("/hospital/election_ledger/create/", "page", 200, False),
        (f"/hospital/election_ledger/{data['ledger'].pk}/detail/", "page", 200, False),
        (f"/hospital/election_ledger/update/{data['ledger'].pk}/", "page", 200, False),
        (f"/hospital/election_ledger/delete/{data['ledger'].pk}/", "page", 200, False),
        ("/hospital/export/billing-list/", "request", 400, False),
        ("/hospital/export/voting-management-list/", "request", 400, False),
    ]
    exercise(live_server, data, "hospital", cases)

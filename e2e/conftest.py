import pytest

from support import prepare


@pytest.fixture(scope="session", autouse=True)
def initialize_database(django_db_setup):
    yield


@pytest.fixture
def e2e_data(request, transactional_db, monkeypatch):
    data = prepare()
    prepare_app = getattr(request.module, "prepare_app", None)
    if prepare_app is not None:
        data.update(prepare_app(data, monkeypatch))
    return data

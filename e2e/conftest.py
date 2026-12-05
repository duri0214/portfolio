import pytest


@pytest.fixture(scope="session", autouse=True)
def initialize_database(django_db_setup):
    yield

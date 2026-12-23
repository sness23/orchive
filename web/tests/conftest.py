from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "dump"


@pytest.fixture
def db_path(tmp_path):
    from orchive.importer import import_dump

    p = tmp_path / "data" / "orchive.db"
    p.parent.mkdir()
    import_dump(FIXTURES, p, force=False)
    return p


@pytest.fixture
def assets_dir(tmp_path):
    d = tmp_path / "assets"
    d.mkdir()
    return d


@pytest.fixture
def app(db_path, assets_dir):
    from orchive.app import create_app

    return create_app({"DB_PATH": db_path, "ASSETS_DIR": assets_dir, "TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()

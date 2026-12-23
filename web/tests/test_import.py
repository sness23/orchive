import pytest

from conftest import FIXTURES
from orchive.db import connect, current_user_id
from orchive.importer import import_dump, load_ruby_yaml


def test_ruby_tags_become_attribute_dicts():
    rows = load_ruby_yaml(FIXTURES / "recordings.yml")
    assert rows[0]["name"] == "1985_001A" and rows[0]["id"] == "269"


def test_import_counts_and_types(tmp_path):
    counts = import_dump(FIXTURES, tmp_path / "o.db", force=False)
    assert counts["recordings"] == 4
    conn = connect(tmp_path / "o.db")
    assert conn.execute("select year from recordings where id=269").fetchone()[0] == 1985
    assert conn.execute("select start_time from recordings where id=269").fetchone()[0] == "1985-08-04 16:44:00"


def test_empty_yaml_imports_zero_rows(tmp_path):
    assert import_dump(FIXTURES, tmp_path / "o.db", force=False)["visualizations"] == 0


def test_newer_dump_columns_kept(tmp_path):
    import_dump(FIXTURES, tmp_path / "o.db", force=False)
    conn = connect(tmp_path / "o.db")
    assert conn.execute("select call_matriline_id from calls where id=1").fetchone()[0] == 1
    assert conn.execute("select name from call_matrilines where id=1").fetchone()[0] == "A04"


def test_users_only_id_and_login(tmp_path):
    import_dump(FIXTURES, tmp_path / "o.db", force=False)
    cols = [r[1] for r in connect(tmp_path / "o.db").execute("pragma table_info(users)")]
    assert cols == ["id", "login"]


def test_current_user_is_sness(tmp_path):
    import_dump(FIXTURES, tmp_path / "o.db", force=False)
    assert current_user_id(connect(tmp_path / "o.db")) == 1


def test_refuses_existing_db_without_force(tmp_path):
    db = tmp_path / "o.db"
    import_dump(FIXTURES, db, force=False)
    before = db.read_bytes()
    with pytest.raises(SystemExit):
        import_dump(FIXTURES, db, force=False)
    assert db.read_bytes() == before


def test_force_backs_up_first(tmp_path):
    db = tmp_path / "o.db"
    import_dump(FIXTURES, db, force=False)
    import_dump(FIXTURES, db, force=True)
    assert len(list((tmp_path / "backups").glob("orchive-*.db"))) == 1


def test_ruby_binary_tag_decodes_to_text(tmp_path):
    p = tmp_path / "a.yml"
    p.write_text('--- \n- !ruby/object:Annotation \n  attributes: \n    label: !binary |\n      w6lsYW4=\n\n    id: "1"\n')
    assert load_ruby_yaml(p)[0]["label"] == "\u00e9lan"


def test_ruby_binary_tag_non_utf8_falls_back_to_latin1(tmp_path):
    p = tmp_path / "a.yml"
    p.write_text('--- \n- !ruby/object:Annotation \n  attributes: \n    label: !binary |\n      6Q==\n\n    id: "1"\n')
    assert load_ruby_yaml(p)[0]["label"] == "\u00e9"


def test_failed_force_import_keeps_live_db(tmp_path):
    db = tmp_path / "o.db"
    import_dump(FIXTURES, db, force=False)
    before = db.read_bytes()
    with pytest.raises(SystemExit):
        import_dump(tmp_path / "typo_dump_dir", db, force=True)  # no users.yml → no sness → exit
    assert db.read_bytes() == before
    assert not db.with_suffix(".db.tmp").exists()

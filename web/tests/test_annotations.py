from orchive.annotations import parse_update_body
from orchive.db import connect

FORM = "application/x-www-form-urlencoded"


def post(client, payload: str, rid=269, extra="user_id=1&annotation_user_id=1&"):
    body = f"recording_id={rid}&{extra}annotations={payload}".encode()
    return client.post("/annotations/update", data=body, content_type=FORM)


def rows(db_path, rid=269):
    return {r["id"]: tuple(r)[1:] for r in connect(db_path).execute(
        "select id, start_time_ms, end_time_ms, label, user_id from annotations where recording_id=? order by id", (rid,))}


def labels(db_path, rid=269):
    return {r[2] for r in rows(db_path, rid).values()}


def test_parse_update_body_keeps_ampersands():
    assert parse_update_body(b"recording_id=269&user_id=1&annotation_user_id=1&annotations=0,1,2,a & b\n") == (269, ["0,1,2,a & b"])


def test_get_annotations_for_user(client):
    r = client.get("/recordings/annotations/269?user_id=1")
    assert r.mimetype == "text/plain"
    assert r.get_data(as_text=True) == "1,1000,2000,N4\n2,4000,5000,S1\n5,8000,9000,old\n"


def test_get_annotations_other_user_read_only_view(client):
    assert client.get("/recordings/annotations/269?user_id=2").get_data(as_text=True) == "3,6000,7000,N9\n"


def test_get_annotations_bad_user_is_empty(client):
    assert client.get("/recordings/annotations/269?user_id=-1").get_data(as_text=True) == ""
    assert client.get("/recordings/annotations/269").get_data(as_text=True) == ""


def test_create_with_id_zero(client, db_path):
    post(client, "0,100,200,S2\n")
    assert (100, 200, "S2", 1) in rows(db_path).values()


def test_update_existing(client, db_path):
    post(client, "2,4100,5100,S1b\n")
    assert rows(db_path)[2] == (4100, 5100, "S1b", 1)


def test_empty_label_deletes_and_keeps_processing(client, db_path):
    post(client, "5,8000,9000,\n0,300,400,S2\n")
    r = rows(db_path)
    assert 5 not in r and (300, 400, "S2", 1) in r.values()


def test_cannot_touch_other_users_annotation(client, db_path):
    resp = post(client, "3,1,2,hijack\n3,6000,7000,\n")
    assert rows(db_path)[3] == (6000, 7000, "N9", 2)
    assert resp.get_data(as_text=True).startswith("error")


def test_duplicate_is_skipped(client, db_path):
    post(client, "0,100,200,S2\n")
    post(client, "0,100,200,S2\n")
    assert list(rows(db_path).values()).count((100, 200, "S2", 1)) == 1


def test_raw_body_ampersand_and_plus(client, db_path):          # Review Focus 2
    post(client, "0,1,2,N4 & echo\n0,3,4,a+b\r\n")
    assert {"N4 & echo", "a b"} <= labels(db_path)


def test_comma_in_label_stored_as_semicolon(client, db_path):
    post(client, "0,1,2,S1,x\n")
    assert "S1;x" in labels(db_path)


def test_garbage_line_reported_not_crash(client, db_path):
    resp = post(client, "x,y,z,w\n0,5,6,ok\n")
    assert resp.status_code == 200 and "ok" in labels(db_path)


def test_response_is_refreshed_list(client):
    out = post(client, "0,100,200,S2\n").get_data(as_text=True)
    lines = out.splitlines()
    assert lines[:3] == ["1,1000,2000,N4", "2,4000,5000,S1", "5,8000,9000,old"]
    assert lines[3].endswith(",100,200,S2")


def test_ownership_ignores_posted_user_ids(client, db_path):
    post(client, "0,10,20,mine\n", extra="user_id=2&annotation_user_id=2&")
    assert (10, 20, "mine", 1) in rows(db_path).values()


def test_prediction_text(client):
    r = client.get("/predictions/show/7.txt")
    assert r.status_code == 200 and r.get_data(as_text=True).startswith("1,0,2560,b,0.4,0xFFFFFF\n")
    assert client.get("/predictions/show/999.txt").status_code == 404


def test_cross_origin_post_rejected(client, db_path):
    before = rows(db_path)
    r = client.post("/annotations/update", data=b"recording_id=269&annotations=1,0,0,\n2,0,0,\n",
                    headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
    assert r.status_code == 403
    assert rows(db_path) == before


def test_same_origin_post_allowed(client, db_path):
    r = client.post("/annotations/update", data=b"recording_id=269&annotations=0,100,200,X1\n",
                    headers={"Origin": "http://localhost"})
    assert r.status_code == 200
    assert "X1" in labels(db_path)

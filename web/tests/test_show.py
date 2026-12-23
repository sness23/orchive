from orchive.db import connect
from orchive.recordings import flashvars


def _rec(db_path, rid):
    return connect(db_path).execute("select * from recordings where id=?", (rid,)).fetchone()


def test_flashvars_match_legacy(db_path):
    fv = flashvars(_rec(db_path, 269), user_id=1)
    assert fv == ("recording_url=/assets/recordings/1985/001A&prediction_url=&visualization_url=/assets/visualizations/1985/001A/spectrogram"
                  "&recording_id=269&start_year=1985&start_month=8&start_day=4&start_hour=16&start_minute=44&recording_id=269"
                  "&user_id=1&annotation_user_id=1&mediaserver_url=&mediaserver_active=0")


def test_flashvars_defaults_when_no_start_time(db_path):
    fv = flashvars(_rec(db_path, 270), user_id=1)
    assert "&start_year=1923&start_month=1&start_day=1&start_hour=0&start_minute=0&" in fv


def test_show_embeds_original_swf_800x243(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert '<embed src="/orcaannotator.swf"' in html and 'width="800"' in html and 'height="243"' in html
    assert 'name="movie"' in html
    assert 'FlashVars="recording_url=/assets/recordings/1985/001A&amp;prediction_url=' in html


def test_show_find_form_prefilled(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert 'id="year" name="year" value="1985"' in html and 'id="tape" name="tape" value="001A"' in html
    assert '<a href="/recordings/show/270">next</a>' in html and '<a href="/recordings/show/268">prev</a>' in html


def test_show_user_annotation_picker(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert 'onChange="userAnnotationChange()"' in html
    assert '<option value="2"' in html and ">other" in html


def test_show_predictions_picker(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert '<option value="7">7 (01 Jan 00:00)</option>' in html


def test_show_defines_loaddtw_and_catalog(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert "function loadDtw(s)" in html and "<h3>Call catalog</h3>" in html
    assert "<th>\n\t\t\t\t\tN4\n\t\t\t\t  </th>" in html


def test_show_renders_without_audio(client):          # Review Focus 1
    assert client.get("/recordings/show/270").status_code == 200


def test_gap_id_is_404(client):                       # Review Focus 4 (271 is the gap)
    assert client.get("/recordings/show/271").status_code == 404


def test_upload_comment_saved_as_current_user(client, db_path):
    r = client.post("/recordings/upload_comments/269?user_id=2", data={"comments": "great calls"},
                    headers={"Referer": "/recordings/show/269"})
    assert r.status_code == 302
    rows = connect(db_path).execute("select text, user_id from recording_comments where recording_id=269").fetchall()
    assert [tuple(r) for r in rows] == [("great calls", 1)]
    assert "great calls" in client.get("/recordings/show/269").get_data(as_text=True)


def test_upload_comment_updates_existing(client, db_path):
    for text in ("one", "two"):
        client.post("/recordings/upload_comments/269", data={"comments": text})
    rows = connect(db_path).execute("select text from recording_comments where recording_id=269").fetchall()
    assert [r[0] for r in rows] == ["two"]


def test_edit_time_sets_start_time(client, db_path):
    data = {"recording[start_time(1i)]": "1985", "recording[start_time(2i)]": "8", "recording[start_time(3i)]": "5",
            "recording[start_time(4i)]": "09", "recording[start_time(5i)]": "30"}
    r = client.post("/recordings/edit_time/270", data=data)
    assert r.status_code == 302 and r.headers["Location"].endswith("/recordings/show/270")
    conn = connect(db_path)
    assert conn.execute("select start_time from recordings where id=270").fetchone()[0] == "1985-08-05 09:30:00"
    assert conn.execute("select count(*) from recording_start_times where recording_id=270 and user_id=1").fetchone()[0] == 1


def test_set_recording_time_form_markup(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert '<form action="/recordings/edit_time/269" method="post">' in html
    assert '<select id="recording_start_time_1i" name="recording[start_time(1i)]">' in html
    assert '<option value="1985" selected="selected">1985</option>' in html
    assert '<option value="8" selected="selected">August</option>' in html


def test_audacity_annotations_download(client):
    r = client.get("/recordings/audacity_annotations/269")
    assert r.status_code == 200 and r.mimetype == "text/plain"
    assert r.get_data(as_text=True).splitlines()[0] == "1.0\t2.0\tN4"

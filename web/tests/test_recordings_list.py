from orchive.models import pretty_name, year_tape_side


def test_year_tape_side():
    assert year_tape_side("1985_001A") == "1985/001A"


def test_pretty_name():
    assert pretty_name(1985, "1", "A") == "1985 001A"
    assert pretty_name(None, "1", "A") == "---"


def test_index_lists_years_with_counts(client):
    html = client.get("/recordings/index").get_data(as_text=True)
    assert '<td><a href="/recordings/year/1985">1985</a></td>\n\t<td>4</td>' in html


def test_year_page_orders_numerically(client):
    html = client.get("/recordings/year/1985").get_data(as_text=True)
    assert html.index("/recordings/show/272") < html.index("/recordings/show/273")
    assert '<a href="/recordings/show/269">1985 001A</a>' in html
    assert "Aug0485 16:44" in html


def test_year_page_annotation_counts(client):
    html = client.get("/recordings/year/1985").get_data(as_text=True)
    assert '1985 001A</a></td>\n\t<td>Aug0485 16:44</td>\n\t<td>4</td>' in html


def test_year_page_no_pagination_for_one_page(client):
    assert "pagination" not in client.get("/recordings/year/1985").get_data(as_text=True)


def test_find_exact_then_tape_then_year(client):
    assert client.post("/recordings/find", data={"year": "1985", "tape": "001B"}).headers["Location"].endswith("/recordings/show/270")
    assert client.post("/recordings/find", data={"year": "1985", "tape": "001C"}).headers["Location"].endswith("/recordings/show/269")
    assert client.post("/recordings/find", data={"year": "1985", "tape": "999"}).headers["Location"].endswith("/recordings/show/269")


def test_find_nothing_redirects_to_show_1(client):
    assert client.post("/recordings/find", data={"year": "1900", "tape": "1"}).headers["Location"].endswith("/recordings/show/1")


def test_bare_controller_url_serves_index(client):
    # Rails' default route made /recordings == /recordings/index; the archived show page links there.
    r = client.get("/recordings")
    assert r.status_code == 200
    assert "<h1>Recordings</h1>" in r.get_data(as_text=True)


def test_show_list_link_matches_rails(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert '&nbsp;<a href="/recordings">list</a>' in html

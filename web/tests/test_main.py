import pytest

PAGES = {
    "/": "Learn about the <a href=\"/main/about\">Orchive</a>",
    "/main/index": "<img alt=\"Orca-tail-flip\" src=\"/images/orca-tail-flip.jpg\" />",
    "/main/about": "<img alt=\"Orca-flipping\" class=\"photo\" src=\"/images/orca-flipping.jpg\" />",
    "/main/tour": "There are a total of <span class=\"infobox\">4</span> recordings",
    "/main/people": "<img alt=\"Sness\" class=\"photo\" src=\"/images/people/sness.jpg\" />",
    "/main/press": "<div id=\"content\">",
    "/main/contact": "<div id=\"content\">",
    "/main/player": "<embed src=\"/fftplay.swf\"",
    "/main/orchive": "<img alt=\"Year_graph\" src=\"/main/year_graph\" />",
    "/orchive/index": "<h3>Timeline</h3>",
    "/orchive": "<h3>Timeline</h3>",
}


@pytest.mark.parametrize("url,text", PAGES.items())
def test_page_renders_legacy_markup(client, url, text):
    r = client.get(url)
    assert r.status_code == 200
    assert text in r.get_data(as_text=True)


def test_unknown_main_page_404(client):
    assert client.get("/main/nope").status_code == 404


def test_home_rollover_selected_on_index(client):
    html = client.get("/").get_data(as_text=True)
    assert '<img id="index" name="index" src="/images/buttons/selected_home.jpg"' in html
    assert '<img id="orchive" name="orchive" src="/images/buttons/normal_orchive.jpg"' in html


def test_about_rollover_selected(client):
    html = client.get("/main/about").get_data(as_text=True)
    assert '<img id="about" name="about" src="/images/buttons/selected_about.jpg"' in html


def test_tour_minutes_and_years(client):
    html = client.get("/main/tour").get_data(as_text=True)
    assert '<span class="infobox">180</span> minutes of audio' in html
    assert '<span class="valuebox" id="outputvalue">0.0</span>' in html


def test_year_graph_png(client):
    r = client.get("/main/year_graph")
    assert r.status_code == 200 and r.mimetype == "image/png" and r.data[:4] == b"\x89PNG"


def test_bare_main_serves_index(client):
    r = client.get("/main")
    assert r.status_code == 200
    assert '<img id="index" name="index" src="/images/buttons/selected_home.jpg"' in r.get_data(as_text=True)

def test_static_root_serves_legacy_css(client):
    assert client.get("/stylesheets/orchive.css").status_code == 200


def test_swf_button_images_served(client):
    assert client.get("/src/library/play.png").status_code == 200


def test_original_swf_served(client):
    assert client.get("/orcaannotator.swf").status_code == 200


def test_layout_head_matches_legacy_order(client):
    html = client.get("/recordings/index").get_data(as_text=True)
    order = [html.index(s) for s in ("reset-fonts-grids.css", "orchive.css",
             "jquery.js", "jquery.tree.js", "jquery.tree.checkbox.js", "my.js")]
    assert order == sorted(order)
    assert "orchive-admin.css" not in html   # only admin controllers used it


def test_rails_tag_markup(client):
    html = client.get("/recordings/index").get_data(as_text=True)
    assert '<link href="/stylesheets/orchive.css" media="screen, projection" rel="stylesheet" type="text/css" />' in html
    assert '<script src="/javascripts/jquery.js" type="text/javascript"></script>' in html
    assert '<a href="/recordings/show/12920"><img alt="Orchive_header" src="/images/orchive_header.jpg" /></a>' in html


def test_topnav_orchive_selected_on_recordings(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    assert '<img id="orchive" name="orchive" src="/images/buttons/selected_orchive.jpg"' in html
    assert '<img id="index" name="index" src="/images/buttons/normal_home.jpg"' in html
    # Rails' rollover_link compared only action names, so recordings/index also lit up Home.
    html = client.get("/recordings/index").get_data(as_text=True)
    assert '<img id="index" name="index" src="/images/buttons/selected_home.jpg"' in html
    assert 'orchiveoff.src="/images/buttons/selected_orchive.jpg"' in html


def test_unknown_recording_is_404_in_layout(client):
    r = client.get("/recordings/show/999999")
    assert r.status_code == 404 and "orchive.css" in r.get_data(as_text=True)


def test_ruffle_loaded_in_head(client):
    html = client.get("/recordings/index").get_data(as_text=True)
    head = html[:html.index("</head>")]
    assert '<script src="/ruffle/ruffle.js"></script>' in head
    assert 'allowScriptAccess: true' in head


def test_ruffle_files_served(client):
    r = client.get("/ruffle/ruffle.js")
    assert r.status_code == 200 and b"RufflePlayer" in r.data


def test_movie_shim_for_legacy_js(client):
    html = client.get("/recordings/show/269").get_data(as_text=True)
    head = html[:html.index("</head>")]
    assert 'Object.defineProperty(window, "movie"' in head
    assert 'ruffle-embed[name=\\"movie\\"]' in head or "ruffle-embed[name='movie']" in head

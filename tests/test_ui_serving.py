from fastapi.testclient import TestClient

from app.main import create_app


def _client(services, dist):
    services.settings.ui_dist_dir = dist
    return TestClient(create_app(services=services), follow_redirects=False)


def test_ui_is_served_with_spa_fallback(services, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "favicon.svg").write_text("<svg/>")
    (dist / "assets" / "index-abc.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("nope")

    with _client(services, dist) as c:
        assert c.get("/").headers["location"] == "/ui/"
        assert c.get("/ui/").text == "<html>app</html>"
        assert c.get("/ui/documents").text == "<html>app</html>"  # client-side route
        assert c.get("/ui/assets/index-abc.js").text == "console.log(1)"
        assert c.get("/ui/favicon.svg").text == "<svg/>"
        assert "nope" not in c.get("/ui/../secret.txt").text
        assert c.get("/documents").json() == []  # API routes unaffected
        assert c.get("/health").json()["status"] == "ok"


def test_without_ui_build_root_redirects_to_docs(services, tmp_path):
    with _client(services, tmp_path / "missing") as c:
        assert c.get("/").headers["location"] == "/docs"
        assert c.get("/ui/").status_code == 404

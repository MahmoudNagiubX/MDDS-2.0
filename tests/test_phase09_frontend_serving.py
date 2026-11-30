from pathlib import Path

from app import create_app


def test_react_build_serves_assets_and_client_routes(tmp_path):
    build = tmp_path / "react-dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text("<div id='root'>MDDS React</div>", encoding="utf-8")
    (build / "assets" / "app.js").write_text("console.log('ready')", encoding="utf-8")
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "phase09-test-secret",
        "DATABASE_PATH": tmp_path / "fresh.db",
        "INSTANCE_PATH": tmp_path / "instance",
        "REACT_BUILD_DIR": str(build),
        "WTF_CSRF_ENABLED": False,
    })
    client = app.test_client()

    root = client.get("/")
    assert root.status_code == 302
    assert root.location.endswith("/app/")
    assert client.get("/app/assessments/heart").get_data(as_text=True) == "<div id='root'>MDDS React</div>"
    assert client.get("/app/assets/app.js").get_data(as_text=True) == "console.log('ready')"


def test_legacy_landing_remains_available_without_react_build(tmp_path):
    missing_build = tmp_path / "not-built"
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "phase09-test-secret",
        "DATABASE_PATH": tmp_path / "fresh.db",
        "INSTANCE_PATH": tmp_path / "instance",
        "REACT_BUILD_DIR": str(missing_build),
        "WTF_CSRF_ENABLED": False,
    })
    client = app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/app/").status_code == 404

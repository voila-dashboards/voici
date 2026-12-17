from contextlib import contextmanager
from pathlib import Path

import pytest
from voici_core.app import VoiciApp, VoiciBuildApp

CWD = Path(__file__).parent / "notebooks"


@pytest.fixture(autouse=True)
def change_test_dir(monkeypatch):
    monkeypatch.chdir(CWD)


@pytest.fixture()
def voici_app(tmp_path, monkeypatch):
    monkeypatch.setenv("JUPYTERLITE_OUTPUT_DIR", str(tmp_path))

    @contextmanager
    def _app(argv):
        app = VoiciApp.instance()
        try:
            app.initialize(argv[1:])
            yield app
        finally:
            if app.subapp is not None:
                app.subapp.clear_instance()
            app.clear_instance()

    return _app


@pytest.mark.parametrize(
    "argv, expected",
    [
        (["voici", "build", "--contents", "."], [CWD]),
        (["voici", "build", "--contents", "foo.ipynb"], [CWD / "foo.ipynb"]),
        (["voici", "build", "--lite-dir", "..", "--contents", "notebooks"], [CWD]),
        (["voici", "notebooks/foo.ipynb", "--lite-dir", ".."], [CWD / "foo.ipynb"]),
        (["voici", "--lite-dir", "..", "notebooks/foo.ipynb"], [CWD / "foo.ipynb"]),
        (["voici", "--contents", "foo.ipynb"], [CWD / "foo.ipynb"]),
        (["voici", "bar.ipynb"], [CWD / "files", CWD / "bar.ipynb"]),
        (["voici", "."], [CWD / "files", CWD]),
        # Test incorrect syntaxes
        (["voici", "build", "."], [CWD / "files"]),
        (["voici", "build", "foo.ipynb"], [CWD / "files"]),
    ],
)
def test_initialize(argv, voici_app, expected):
    with voici_app(argv) as app:
        subapp = app.subapp
        assert isinstance(subapp, VoiciBuildApp)
        assert expected == list(subapp.lite_manager.contents)


def test_build_options_before_notebook(voici_app):
    with voici_app(["voici", "--force", "--theme", "dark", "foo.ipynb"]) as app:
        assert isinstance(app.subapp, VoiciBuildApp)
        assert app.subapp.force
        assert app.subapp.config.VoilaConfiguration.theme == "dark"
        assert CWD / "foo.ipynb" in app.subapp.lite_manager.contents


def test_global_options_do_not_build(voici_app):
    with voici_app(["voici", "--log-level", "WARN"]) as app:
        assert app.subapp is None


@pytest.mark.parametrize(
    "argv, notebooks, static_file",
    [
        (
            ["voici", "build", "--contents", f"{CWD / 'voici.ipynb'}"],
            ["voici.ipynb"],
            False,
        ),
        (
            ["voici", "build", "--contents", f"{CWD}"],
            ["foo.ipynb", "voici.ipynb"],
            False,
        ),
        (["voici", f"{CWD / 'foo.ipynb'}"], ["foo.ipynb"], True),
        (["voici", f"{CWD}"], ["foo.ipynb", "voici.ipynb"], True),
    ],
)
def test_start(argv, voici_app, notebooks, static_file, tmp_path):
    with voici_app(argv) as app:
        with pytest.raises(SystemExit) as info:
            app.start()
        assert info.value.code == 0
        tree = (tmp_path / "voici/tree/index.html").read_text(encoding="utf-8")
        assert "Voici Home" in tree
        assert "cdn.jsdelivr.net/npm/font-awesome" not in tree
        assert (tmp_path / "files/bar.txt").exists() == static_file
        for file in notebooks:
            assert (tmp_path / f"files/{file}").exists()
            dashboard = tmp_path / "voici/render" / Path(file).with_suffix(".html")
            assert "cdn.jsdelivr.net/npm/@fortawesome" not in dashboard.read_text(encoding="utf-8")

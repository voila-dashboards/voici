from io import StringIO
from pathlib import Path
from shutil import copyfile

import pytest
from jupyterlite_core.manager import LiteManager
from voici_core.addon import VoiciAddon
from voici_core.tree_exporter import VoiciTreeExporter, patch_page_config
from voila.configuration import VoilaConfiguration


def test_disabled_extensions():
    config = {
        "federated_extensions": [{"name": "bqplot"}, {"name": "ipycanvas"}],
        "disabledExtensions": ["bqplot", "ipycanvas:one-plugin"],
    }

    page = patch_page_config(config, Path(), VoilaConfiguration())

    # A disabled package should never be loaded. Individual plugins are
    # filtered in the client after loading the rest of the package.
    assert page["federated_extensions"] == [{"name": "ipycanvas"}]
    assert page["disabledExtensions"] == config["disabledExtensions"]


def test_nested_notebook_paths(tmp_path):
    directory = tmp_path / "reports.v2"
    directory.mkdir()
    notebook = directory / "summary #1.html.ipynb"
    copyfile(Path(__file__).parent / "notebooks/foo.ipynb", notebook)

    addon = VoiciAddon(LiteManager())
    addon.voici_configuration.classic_tree = True
    exporter = VoiciTreeExporter(addon.jinja2_env, addon.voici_configuration)
    pages = dict(exporter.generate_contents(tmp_path, tmp_path))

    config = {"federated_extensions": []}
    tree = pages[Path("tree/reports.v2/index.html")](config).getvalue()
    assert "voici/render/reports.v2/summary%20%231.html.html" in tree
    dashboard = pages[Path("render/reports.v2/summary #1.html.html")](config).getvalue()
    assert "reports.v2/summary #1.html.ipynb" in dashboard


def test_single_notebook_redirect(tmp_path):
    notebook = tmp_path / "Sam's #1.ipynb"
    notebook.touch()
    addon = VoiciAddon(LiteManager(contents=[notebook]))
    index = tmp_path / "index.html"
    copyfile(addon.voici_static_path / "index.html", index)

    addon.update_index(tmp_path)

    assert "/voici/render/Sam%27s%20%231.html" in index.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "script, kept",
    [
        # The classic tree has no bundle to provide the icon font.
        ("", True),
        ('<script src="../build/treepage.js"></script>', False),
        ('<script src="../../build/voici.js"></script>', False),
    ],
)
def test_font_awesome_stylesheet(tmp_path, script, kept):
    link = (
        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/'
        'font-awesome@4.5.0/css/font-awesome.min.css" type="text/css" />'
    )
    (tmp_path / "jupyter-lite.json").write_text("{}", encoding="utf-8")
    addon = VoiciAddon(LiteManager(output_dir=tmp_path))
    dest = tmp_path / "voici/tree/index.html"

    page = StringIO(f"<html><head>{link}</head><body>{script}</body></html>")
    addon.create_dashboard_or_tree(lambda config: page, dest)

    assert (link in dest.read_text(encoding="utf-8")) == kept

import pytest
from jupyter_server.services.contents.largefilemanager import LargeFileManager
from nbconvert.filters.markdown_mistune import MarkdownWithMath
from voici_core.exporter import VoiciMarkdownRenderer


@pytest.fixture
def markdown(tmp_path):
    renderer = VoiciMarkdownRenderer(
        contents_manager=LargeFileManager(root_dir=str(tmp_path)),
        files_url_prefix="../../../files/reports%20v2/",
        attachments={"icon.png": {"image/png": "aWNvbg=="}},
    )
    return MarkdownWithMath(renderer=renderer)


@pytest.mark.parametrize(
    "url, expected",
    [
        ("#overview", "#overview"),
        ("?file=other.ipynb", "?file=other.ipynb"),
        ("../other.ipynb?theme=dark#intro", "../other.html?theme=dark#intro"),
        ("./data.csv?x=a/../b#p", "../../../files/reports%20v2/data.csv?x=a/../b#p"),
        ("../data.csv", "../data.csv"),
        ("https://example.org/a.ipynb", "https://example.org/a.ipynb"),
    ],
)
def test_markdown_links(markdown, url, expected):
    assert f'href="{expected}"' in markdown.render(f"[link]({url})")


def test_image_urls(markdown, tmp_path):
    (tmp_path / "my image.png").write_bytes(b"image")
    for url in ("my%20image.png", "missing.png", "icon.svg?size=2#logo"):
        assert f'src="../../../files/reports%20v2/{url}"' in markdown.render(f"![image]({url})")
    for url in ("../image.png", "//example.org/image.png", "/images/logo.png"):
        assert f'src="{url}"' in markdown.render(f"![image]({url})")


def test_inline_images(markdown, tmp_path):
    (tmp_path / "image.png").write_bytes(b"image")
    assert 'src="data:image/png;base64,aW1hZ2U="' in markdown.render("![image](image.png)")
    assert 'src="data:image/png;base64,aWNvbg=="' in markdown.render("![icon](attachment:icon.png)")

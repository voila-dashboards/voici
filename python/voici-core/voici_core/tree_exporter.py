from collections.abc import Callable, Iterator
from copy import deepcopy
from functools import partial
from io import StringIO
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

import jinja2
from jupyter_server.utils import url_escape, url_path_join
from nbconvert.exporters.html import HTMLExporter
from voila.configuration import VoilaConfiguration
from voila.utils import filter_extension, include_lab_theme

from .exporter import VoiciExporter

PageRenderer = Callable[[dict[str, Any]], StringIO]


class TreeEntry(TypedDict):
    """
    A tree item with its original name and a URL for the HTML template.
    """

    type: Literal['directory', 'notebook']
    name: str
    path: str
    content: NotRequired[list['TreeEntry']]


def path_to_content(path: Path, relative_to: Path) -> TreeEntry | None:
    """
    Collect directories and notebooks in the format used by the tree templates.
    """
    if path.is_dir():
        content = [
            item
            for child in path.iterdir()
            if (item := path_to_content(child, relative_to)) is not None
        ]
        content.sort(key=lambda item: item['name'])
        return TreeEntry(
            type='directory',
            name=path.name,
            path=url_escape(path.relative_to(relative_to).as_posix()),
            content=content,
        )
    if path.is_file() and path.suffix == '.ipynb':
        return TreeEntry(
            type='notebook',
            name=path.name,
            path=url_escape(path.relative_to(relative_to).with_suffix('.html').as_posix()),
        )
    return None


def patch_page_config(
    page_config: dict[str, Any], relative_path: Path, config: VoilaConfiguration
) -> dict[str, Any]:
    """
    Update page config JSON to use ``voici`` paths.
    """
    page_config_copy = deepcopy(page_config)

    voici_prefix = '../' * (1 + len(relative_path.parts))
    base_prefix = f'../{voici_prefix}'

    # emulate upstream ``config-utils.js``
    patch_relative_urls(page_config_copy, base_prefix)

    page_config_copy.update(
        # Align the base URL with the relative path
        baseUrl=base_prefix,
        # Grabbing from the Voici static folder
        fullStaticUrl=f'{voici_prefix}build',
        # Grabbing from the jupyterlite static folders
        settingsUrl=f'{base_prefix}build/schemas',
        fullLabextensionsUrl=f'{base_prefix}extensions',
        # The Themes URL will be joined with the base URL in the
        # JupyterLite main application
        themesUrl='./build/themes',
    )

    if config.theme == 'light':
        themeName = 'JupyterLab Light'
    elif config.theme == 'dark':
        themeName = 'JupyterLab Dark'
    else:
        themeName = config.theme
    page_config_copy['jpThemeName'] = themeName
    page_config_copy['extensionConfig'] = config.extension_config
    federated_extensions = page_config_copy['federated_extensions']
    disabled_extensions = [
        '@voila-dashboards/jupyterlab-preview',
        '@jupyter/collaboration-extension',
        '@jupyter-widgets/jupyterlab-manager',
        *page_config_copy.get('disabledExtensions', []),
    ]
    page_config_copy['federated_extensions'] = filter_extension(
        federated_extensions=federated_extensions,
        disabled_extensions=disabled_extensions,
    )
    return page_config_copy


def patch_relative_urls(config_dict: dict[str, Any], path_prefix: str) -> None:
    """Update one ``page_config`` object in place with relative URLs.

    See: https://github.com/jupyterlite/jupyterlite/blame/v0.7.0b1/app/config-utils.js
    """
    for key, value in config_dict.items():
        if key in ['licensesUrl', 'themesUrl', 'federated_extensions']:
            # these are left unchanged, as they are handled in upstream JS code
            continue
        elif isinstance(value, dict):
            # nested config objects may also contain relative paths
            patch_relative_urls(value, path_prefix)
        elif key.endswith('Url') and isinstance(value, str) and value.startswith('./'):
            config_dict[key] = f'{path_prefix}{value[2:]}'
        elif key.endswith('Urls') and isinstance(value, list):
            config_dict[key] = [f'{path_prefix}{v[2:]}' if v.startswith('./') else v for v in value]


class VoiciTreeExporter(HTMLExporter):
    def __init__(
        self,
        jinja2_env: jinja2.Environment,
        voici_configuration: VoilaConfiguration,
        **kwargs,
    ):
        self.jinja2_env = self._environment_cached = jinja2_env
        self.voici_configuration = voici_configuration

        self.theme = voici_configuration.theme
        self.template_name = voici_configuration.template

        self.notebook_paths = []
        self.resources = self._init_resources()

    def _init_resources(self):
        resources = super()._init_resources({})
        resources['include_lab_theme'] = partial(include_lab_theme, None)
        resources['theme'] = self.validate_theme(self.theme, False)

        return resources

    def allowed_content(self, content: dict) -> bool:
        return content['type'] in ('notebook', 'directory')

    def generate_breadcrumbs(self, path: Path, depth: int) -> list[tuple[str, str]]:
        root = '../../' + '../' * depth
        breadcrumbs = [(url_path_join(root, 'voici/tree'), '')]
        parts = path.parts

        for i, part in enumerate(parts):
            if part:
                link = url_path_join(
                    root,
                    'voici/tree',
                    url_escape(url_path_join(*parts[: i + 1])),
                )
                breadcrumbs.append((link, part))

        return breadcrumbs

    def generate_page_title(self, path: Path) -> str:
        parts = path.parts
        if len(parts) > 3:  # not too many parts
            parts = parts[-2:]
        return '/'.join(parts) + '/' if parts else 'Voici Home'

    def will_render_tree(
        self, template, contents, page_title, breadcrumbs, relative_path
    ) -> PageRenderer:
        """Return a function that will render the tree into a StringIO and return it."""

        def render_tree(page_config) -> StringIO:
            page_config = patch_page_config(page_config, relative_path, self.voici_configuration)
            return StringIO(
                template.render(
                    frontend='voici',
                    contents=contents,
                    page_title=page_title,
                    breadcrumbs=breadcrumbs,
                    page_config=page_config,
                    base_url=page_config['baseUrl'],
                    **self.resources,
                )
            )

        return render_tree

    def will_render_notebook(
        self, notebook_path, relative_path, notebook_file_path
    ) -> PageRenderer:
        """Return a function that will render the notebook into a StringIO and return it."""

        def render_notebook(page_config) -> StringIO:
            page_config = patch_page_config(page_config, relative_path, self.voici_configuration)
            # Pass the notebook path to the frontend so the kernel can set the correct working directory
            page_config['notebookPath'] = notebook_file_path

            files_url_prefix = '../' * (2 + len(relative_path.parts)) + 'files/'
            if relative_path.parts:
                files_url_prefix += url_escape(relative_path.as_posix()) + '/'

            voici_exporter = VoiciExporter(
                voici_config=self.voici_configuration,
                page_config=page_config,
                base_url=page_config['baseUrl'],
                notebook_path=str(notebook_path),
                files_url_prefix=files_url_prefix,
            )

            return StringIO(voici_exporter.from_filename(notebook_path)[0])

        return render_notebook

    def generate_contents(
        self, path: Path, lite_files_output: Path, relative_to: Path | None = None
    ) -> Iterator[tuple[Path, PageRenderer]]:
        """
        Yield each output path and a function that renders the page.
        """
        if relative_to is None:
            relative_to = path
        contents = path_to_content(path, relative_to)
        if contents is None:
            return

        template_name = 'tree.html' if self.voici_configuration.classic_tree else 'tree-lab.html'
        template = self.jinja2_env.get_template(template_name)
        yield from self._generate_pages(
            contents, path.relative_to(relative_to), lite_files_output, template
        )

    def _generate_pages(
        self,
        contents: TreeEntry,
        relative_path: Path,
        lite_files_output: Path,
        template: jinja2.Template,
    ) -> Iterator[tuple[Path, PageRenderer]]:
        """
        Walk the collected tree without rescanning subdirectories.
        """
        page_title = self.generate_page_title(relative_path)
        breadcrumbs = []
        if relative_path.parts:
            breadcrumbs = self.generate_breadcrumbs(relative_path, len(relative_path.parts))
        yield (
            Path('tree') / relative_path / 'index.html',
            self.will_render_tree(template, contents, page_title, breadcrumbs, relative_path),
        )

        for item in contents.get('content', []):
            # The template URL is escaped. Use the original name for filesystem paths.
            child = relative_path / item['name']
            if item['type'] == 'notebook':
                yield (
                    Path('render') / child.with_suffix('.html'),
                    self.will_render_notebook(
                        lite_files_output / child, relative_path, child.as_posix()
                    ),
                )
            else:
                yield from self._generate_pages(item, child, lite_files_output, template)

    def validate_theme(self, theme: str, classic_tree: bool) -> str:
        """Check the compatibility between the requested theme and the tree page"""
        if classic_tree:
            supported_themes = ['dark', 'light', 'JupyterLab Dark', 'JupyterLab Light']
            if theme not in supported_themes:
                self.log.warning('Custom JupyterLab theme is not supported in the classic tree')
                return 'light'
            else:
                if theme == 'JupyterLab Dark':
                    return 'dark'
                if theme == 'JupyterLab Light':
                    return 'light'
        return theme

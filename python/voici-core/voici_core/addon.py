import gettext
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote

import jinja2
from jupyter_server.config_manager import recursive_update
from jupyterlite_core.addons.base import BaseAddon
from jupyterlite_core.constants import (
    JSON_FMT,
    JUPYTER_CONFIG_DATA,
    JUPYTERLITE_JSON,
    UTF8,
)
from traitlets.config import Config
from voila.configuration import VoilaConfiguration
from voila.paths import ROOT, collect_static_paths, collect_template_paths

from .tree_exporter import PageRenderer, VoiciTreeExporter

# Both Voici bundles include Font Awesome. Drop the redundant CDN stylesheets
# from the pages that load a bundle so offline startup never waits for them.
_FONT_AWESOME_LINK = re.compile(
    r'<link rel="stylesheet" href="https://cdn\.jsdelivr\.net/npm/'
    r'(?:font-awesome@4\.5\.0/css/font-awesome|@fortawesome/fontawesome-free@\^5/css/(?:all|v4-shims))'
    r'\.min\.css" type="text/css" />'
)
_BUNDLE_SCRIPT = re.compile(r'<script src="[^"]*/(?:voici|treepage)\.js"')


class VoiciAddon(BaseAddon):
    """The Voici JupyterLite app"""

    __all__ = ['post_build']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.voici_configuration = VoilaConfiguration(parent=self)
        self.setup_template_dirs()

    @property
    def output_files_dir(self):
        return self.manager.output_dir / 'files'

    @property
    def voici_static_path(self):
        return Path(__file__).resolve().parent / 'static'

    def setup_template_dirs(self):
        template_name = self.voici_configuration.template
        self.template_paths = collect_template_paths(
            ['voila', 'nbconvert'], template_name, prune=True
        )
        self.static_paths = collect_static_paths(['voila', 'nbconvert'], template_name)
        for directory in self.template_paths:
            config_path = Path(directory) / 'conf.json'
            if not config_path.is_file():
                continue
            config = json.loads(config_path.read_text(**UTF8))
            if 'traitlet_configuration' in config:
                # Preserve CLI overrides when applying template defaults.
                defaults = config['traitlet_configuration']
                recursive_update(defaults, self.voici_configuration.config.VoilaConfiguration)
                self.voici_configuration.config.VoilaConfiguration = Config(defaults)

        self.jinja2_env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(self.template_paths),
            extensions=['jinja2.ext.i18n'],
            autoescape=True,
        )
        nbui = gettext.translation('nbui', localedir=Path(ROOT) / 'i18n', fallback=True)
        self.jinja2_env.install_gettext_translations(nbui, newstyle=False)

    def post_build(self, manager):
        """Copies the Voici application files to the JupyterLite output
        and generate static dashboards."""

        # Do nothing if Voici is disabled
        if not self.manager.apps or 'voici' not in self.manager.apps:
            return

        # Patch the main jupyter-lite.json
        yield dict(
            name=f'voici:patch:{JUPYTERLITE_JSON}',
            actions=[
                (
                    self.patch_main_jupyterlite_json,
                    [],
                )
            ],
        )

        # Copy static assets
        yield dict(
            name=f'voici:copy:{self.voici_static_path}',
            actions=[
                (
                    self.copy_one,
                    [self.voici_static_path, self.manager.output_dir / 'voici'],
                )
            ],
        )

        # Convert Notebooks content into static dashboards
        tree_exporter = VoiciTreeExporter(
            jinja2_env=self.jinja2_env, voici_configuration=self.voici_configuration
        )

        for file_path, generate_file in tree_exporter.generate_contents(
            self.output_files_dir, self.output_files_dir
        ):
            yield dict(
                name=f'voici:generate:{file_path}',
                actions=[
                    (
                        self.create_dashboard_or_tree,
                        [generate_file, self.manager.output_dir / 'voici' / file_path],
                    )
                ],
            )

        # Update index page
        yield dict(
            name=f'voici:update_index:{self.manager.output_dir}',
            actions=[
                (
                    self.update_index,
                    [self.manager.output_dir / 'voici'],
                )
            ],
        )

    def update_index(self, desc: Path) -> None:
        """Update the redirect URL"""

        new_url = '/voici/tree/index.html'
        for path in self.manager.contents:
            if path.suffix == '.ipynb' and path.is_file():
                new_url = f'/voici/render/{quote(path.stem)}.html'
                break
        index_file = desc / 'index.html'
        content = index_file.read_text(**UTF8)
        index_file.write_text(content.replace('{{voici_index_url}}', new_url), **UTF8)

    def create_dashboard_or_tree(self, generate_file: PageRenderer, dest: Path) -> None:
        """generate a voici dashboard or tree view in the lite output"""
        # Get page_config
        jupyterlite_json = self.manager.output_dir / JUPYTERLITE_JSON
        config = json.loads(jupyterlite_json.read_text(**UTF8))
        page_config = config.get(JUPYTER_CONFIG_DATA, {})

        # TODO Update Voila templates so we don't need this,
        # the following monkey patch will not work if lite is served
        # in a sub directory
        page_config['baseUrl'] = '/'

        generated_file = generate_file(page_config)

        if dest.is_dir():
            shutil.rmtree(dest)
        elif dest.exists():
            dest.unlink()

        if not dest.parent.exists():
            self.log.debug(f'creating folder {dest.parent}')
            dest.parent.mkdir(parents=True)

        self.maybe_timestamp(dest.parent)

        html = generated_file.getvalue()
        # The classic tree loads no bundle and needs the CDN stylesheet for its icons.
        if _BUNDLE_SCRIPT.search(html):
            head, end, body = html.partition('</head>')
            html = _FONT_AWESOME_LINK.sub('', head) + end + body
        dest.write_text(html, **UTF8)

        self.maybe_timestamp(dest)

    def patch_main_jupyterlite_json(self):
        # Don't patch anything if Voici is not the only app
        if not self.manager.apps or len(self.manager.apps) != 1 or 'voici' not in self.manager.apps:
            return

        jupyterlite_json = self.manager.output_dir / JUPYTERLITE_JSON
        config = json.loads(jupyterlite_json.read_text(**UTF8))
        page_config = config.get(JUPYTER_CONFIG_DATA, {})

        # Patch appUrl
        page_config['appUrl'] = './voici'

        # Path favicon
        page_config['faviconUrl'] = './voici/favicon.ico'

        config[JUPYTER_CONFIG_DATA] = page_config

        jupyterlite_json.write_text(json.dumps(config, **JSON_FMT), **UTF8)

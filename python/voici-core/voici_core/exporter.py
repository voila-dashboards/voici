#############################################################################
# Copyright (c) 2022, Voilà Contributors                                    #
# Copyright (c) 2022, QuantStack                                            #
#                                                                           #
# Distributed under the terms of the BSD 3-Clause License.                  #
#                                                                           #
# The full license is in the file LICENSE, distributed with this software.  #
#############################################################################


import posixpath
from copy import deepcopy
from functools import partial
from pathlib import Path
from urllib.parse import SplitResult, urlsplit

import traitlets
from jupyter_server.services.contents.largefilemanager import LargeFileManager
from nbconvert.exporters.templateexporter import TemplateExporter
from nbconvert.filters.highlight import Highlight2HTML
from nbconvert.filters.markdown_mistune import IPythonRenderer, MarkdownWithMath
from nbconvert.preprocessors.clearoutput import ClearOutputPreprocessor
from traitlets import default
from traitlets.config import Config
from voila.exporter import VoilaExporter, VoilaMarkdownRenderer, pass_context
from voila.paths import collect_template_paths
from voila.utils import include_lab_theme


class VoiciMarkdownRenderer(VoilaMarkdownRenderer):
    """
    Render notebook links and static files relative to the exported dashboard.
    """

    def __init__(self, *args, files_url_prefix: str = '', **kwargs):
        """Initialize the renderer.

        Args:
            files_url_prefix: The URL prefix to prepend to relative non-notebook URLs
                              to make them point to the files/ directory.
                              e.g., '../../files/' for a notebook at the root level.
        """
        super().__init__(*args, **kwargs)
        self.files_url_prefix = files_url_prefix

    @staticmethod
    def _relative_url(url: str) -> SplitResult | None:
        """
        Leave absolute URLs and references to the current page alone.
        """
        parts = urlsplit(url)
        if parts.scheme or parts.netloc or not parts.path or parts.path.startswith('/'):
            return None
        return parts

    @staticmethod
    def _normalize_relative_path(path: str) -> str | None:
        """
        Only resolve files within the notebook's directory.
        """
        normalized = posixpath.normpath(path)
        if normalized in ('.', '..') or normalized.startswith('../'):
            return None
        return normalized

    def link(self, text: str, url: str, title: str | None = None) -> str:
        parts = self._relative_url(url)
        if parts is not None:
            if parts.path.endswith('.ipynb'):
                path = parts.path.removesuffix('.ipynb') + '.html'
                url = parts._replace(path=path).geturl()
            elif self.files_url_prefix and (path := self._normalize_relative_path(parts.path)):
                url = parts._replace(path=posixpath.join(self.files_url_prefix, path)).geturl()
        return super().link(text, url, title)

    def image(self, text: str, url: str, title: str | None = None) -> str:
        parts = self._relative_url(url)
        if parts is not None and (path := self._normalize_relative_path(parts.path)):
            if parts.path == url and '%' not in path and self.contents_manager.file_exists(path):
                return super().image(text, path, title)
            if self.files_url_prefix:
                url = parts._replace(path=posixpath.join(self.files_url_prefix, path)).geturl()

        # Voilà treats image URLs as local files. Let nbconvert handle browser
        # URLs and notebook attachments without looking them up on disk.
        return IPythonRenderer.image(self, text, url, title)


class VoiciExporter(VoilaExporter):
    markdown_renderer_class = traitlets.Type(
        default_value=VoiciMarkdownRenderer,
        klass=VoilaMarkdownRenderer,
        help="Custom markdown renderer that rewrites .ipynb links to .html",
    ).tag(config=True)

    @property
    def default_config(self):
        c = Config(
            {
                "VoiciExporter": {
                    "markdown_renderer_class": "voici_core.exporter.VoiciMarkdownRenderer"
                }
            }
        )
        c.merge(super().default_config)
        return c

    def __init__(self, *args, **kwargs):
        notebook_path = kwargs.pop('notebook_path', None)
        self.files_url_prefix = kwargs.pop('files_url_prefix', '')

        if 'contents_manager' not in kwargs:
            cm = LargeFileManager()
            if notebook_path:
                cm.root_dir = str(Path(notebook_path).parent)
            kwargs['contents_manager'] = cm

        self.voici_configuration = kwargs.pop('voici_config')
        self.page_config = kwargs.pop('page_config', {})
        self.theme = self.voici_configuration.theme
        self.template_name = self.voici_configuration.template

        super().__init__(*args, **kwargs)

        if self.voici_configuration.strip_sources:
            self.exclude_input = True
            self.exclude_output_prompt = True
            self.exclude_input_prompt = True

    @pass_context
    def markdown2html(self, context, source):
        """Override to pass files_url_prefix to the markdown renderer."""
        cell = context["cell"]
        attachments = cell.get("attachments", {})
        cls = self.markdown_renderer_class
        renderer = cls(
            escape=False,
            attachments=attachments,
            contents_manager=self.contents_manager,
            anchor_link_text=self.anchor_link_text,
            files_url_prefix=self.files_url_prefix,
        )
        return MarkdownWithMath(renderer=renderer).render(source)

    @default('template_paths')
    def _template_paths(self, prune=True, root_dirs=None):
        return collect_template_paths(['voila', 'nbconvert'], self.template_name, prune=True)

    def from_notebook_node(self, nb, resources=None, **kwargs):
        langinfo = nb.metadata.get('language_info', {})
        lexer = langinfo.get('pygments_lexer', langinfo.get('name'))
        highlight_code = self.filters.get(
            'highlight_code', Highlight2HTML(pygments_lexer=lexer, parent=self)
        )
        self.register_filter('highlight_code', highlight_code)

        # TODO: This part is already copied three times across
        # nbconvert and Voila, we should do something about it
        nb_copy, resources = super(TemplateExporter, self).from_notebook_node(
            nb, resources, **kwargs
        )

        resources.setdefault('raw_mimetypes', self.raw_mimetypes)
        resources['global_content_filter'] = {
            'include_code': not self.exclude_code_cell,
            'include_markdown': not self.exclude_markdown,
            'include_raw': not self.exclude_raw,
            'include_unknown': not self.exclude_unknown,
            'include_input': not self.exclude_input,
            'include_output': not self.exclude_output,
            'include_input_prompt': not self.exclude_input_prompt,
            'include_output_prompt': not self.exclude_output_prompt,
            'no_prompt': self.exclude_input_prompt and self.exclude_output_prompt,
        }

        def notebook_execute(nb, kernel_id):
            return ''

        page_config = self.update_page_config(nb, resources, self.page_config)

        # align the base url with the one used in the resources
        # this is because the base Voila template expects the base_url to be in the resources here:
        # https://github.com/voila-dashboards/voila/blob/0f4cc5360ff387eeaf7e647cee712b2ce08d573a/share/jupyter/voila/templates/lab/index.html.j2#L81
        # TODO: investigate whether there is something to do in Voila to avoid this
        base_url = page_config['baseUrl']
        resources['base_url'] = base_url
        html = self.template.generate(
            nb=nb_copy,
            resources=resources,
            frontend='voici',
            main_js='voici.js',
            voila_process=r'(cell_index, cell_count) => {}',
            voila_finish=r'() => {}',
            kernel_start=self.kernel_start,
            cell_generator=self.cell_generator,
            notebook_execute=notebook_execute,
            static_url=self.static_url,
            base_url=base_url,
            page_config=page_config,
        )

        return ''.join(html), resources

    def kernel_start(self, nb):
        return ''

    def cell_generator(self, nb, kernel_id):
        nb, _ = ClearOutputPreprocessor().preprocess(nb, {})
        for cell in nb.cells:
            yield cell.copy()

    def _init_resources(self, resources):
        # Not calling Voila's _init_resources, because we want to embed static
        # assets like CSS and theming instead of serving them from the server
        new_resources = super(VoilaExporter, self)._init_resources(resources)
        new_resources['include_lab_theme'] = partial(include_lab_theme, self.base_url)
        return new_resources

    def update_page_config(self, nb, resources, page_config):
        page_config_copy = deepcopy(page_config)

        page_config_copy['notebookSrc'] = nb

        # We need to forward some Jinja configuration options to the frontend rendering logic
        page_config_copy['include_output'] = resources['global_content_filter']['include_output']
        page_config_copy['include_output_prompt'] = resources['global_content_filter'][
            'include_output_prompt'
        ]

        return page_config_copy

import sys
from pathlib import Path

from jupyterlite_core.addons import merge_addon_aliases
from jupyterlite_core.app import (
    LiteApp,
    LiteArchiveApp,
    LiteBuildApp,
    LiteCheckApp,
    LiteInitApp,
    LiteListApp,
    LiteServeApp,
    LiteStatusApp,
    ManagedApp,
    lite_aliases,
)
from traitlets import default
from voila.configuration import VoilaConfiguration

from ._version import __version__

voici_aliases = dict(
    **lite_aliases,
    show_tracebacks='VoilaConfiguration.show_tracebacks',
    strip_sources='VoilaConfiguration.strip_sources',
    template='VoilaConfiguration.template',
    theme='VoilaConfiguration.theme',
    **{'classic-tree': 'VoilaConfiguration.classic_tree'},
)


class VoiciAppMixin(ManagedApp):
    classes = [VoilaConfiguration]

    @default('lite_manager')
    def _default_manager(self):
        manager = super()._default_manager()

        # If "apps" is not user-specified, we build only voici
        if not manager.apps:
            manager.apps = ['voici']
        # If it is specified, we make sure voici is included
        elif 'voici' not in manager.apps:
            manager.apps = list(manager.apps) + ['voici']

        return manager

    @property
    def aliases(self):
        """Get CLI aliases, including ones provided by addons."""
        return merge_addon_aliases(voici_aliases)


class VoiciListApp(LiteListApp, VoiciAppMixin):
    """describe a Voici site"""

    pass


class VoiciStatusApp(LiteStatusApp, VoiciAppMixin):
    """report about what a Voici build _might_ do"""

    pass


class VoiciInitApp(LiteInitApp, VoiciAppMixin):
    """initialize a Voici site from an app archive baseline"""

    pass


class VoiciBuildApp(LiteBuildApp, VoiciAppMixin):
    """build a Voici site, including user content"""

    pass


class VoiciCheckApp(LiteCheckApp, VoiciAppMixin):
    """verify a Voici site, using available schema and rules"""

    pass


class VoiciServeApp(LiteServeApp, VoiciAppMixin):
    """serve a Voici site, using best available HTTP server"""

    pass


class VoiciArchiveApp(LiteArchiveApp, VoiciAppMixin):
    """build a Voici app archive, which can be used as a baseline"""

    pass


class VoiciApp(LiteApp):
    """build ready-to-serve (or -publish) Voici sites"""

    version = __version__

    # The implicit build accepts the same options as "voici build".
    classes = [VoilaConfiguration]
    aliases = VoiciBuildApp.aliases
    flags = VoiciBuildApp.flags

    __sub_apps = dict(
        # special apps
        list=VoiciListApp,
        # task apps
        status=VoiciStatusApp,
        init=VoiciInitApp,
        build=VoiciBuildApp,
        check=VoiciCheckApp,
        serve=VoiciServeApp,
        archive=VoiciArchiveApp,
    )

    subcommands = {k: (v, v.__doc__.splitlines()[0].strip()) for k, v in __sub_apps.items()}

    def parse_command_line(self, argv=None):
        args = sys.argv[1:] if argv is None else argv
        if not args or args[0] in self.subcommands or args[0] == 'help':
            return super().parse_command_line(args)

        if args[0].startswith('-'):
            # Let traitlets distinguish option values from a positional path.
            # Global options such as --help and --version stay on the main app.
            super().parse_command_line(args)
            # The default contents may include an existing files/ directory.
            options = self.cli_config.get(type(self).__name__, {})
            if not self.extra_args and 'contents' not in options:
                return

        self.initialize_subcommand('build', args)
        subapp: VoiciBuildApp = self.subapp
        if len(subapp.extra_args) > 1:
            raise ValueError(f'Provided more than 1 argument: {subapp.extra_args}')
        if subapp.extra_args:
            subapp.contents += (Path(subapp.extra_args[0]),)


main = launch_new_instance = VoiciApp.launch_instance

if __name__ == '__main__':  # pragma: nocover
    main()

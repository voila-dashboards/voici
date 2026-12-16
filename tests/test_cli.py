import subprocess
import sys

from voici_core import __version__


def test_module_version():
    output = subprocess.check_output([sys.executable, "-m", "voici_core", "--version"], text=True)
    assert output.strip() == __version__

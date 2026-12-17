% Copyright (c) 2018, Voilà Contributors
% Copyright (c) 2018, QuantStack
%
% Distributed under the terms of the BSD 3-Clause License.
%
% The full license is in the file LICENSE, distributed with this software.

(install)=

# Installing Voici

Voici requires Python 3.11 or newer. To build an environment with JupyterLite Xeus, install [micromamba](https://mamba.readthedocs.io/en/latest/user_guide/micromamba.html) and make sure it is on your PATH.

## Using pip

You can install Voici using pip:

```bash
pip install voici
```

If you are using a `requirements.txt` file, you can add the following line:

```bash
# other dependencies
# ...
# add Voici as a dependency
voici
```

## Using conda/mamba

You can install Voici using mamba or conda:

```bash
mamba install -c conda-forge voici
```

To install the build tools from a file, save the following as `build-environment.yml`.
Keep `environment.yml` for the [packages that run in the browser](deploy.md).

```yaml
name: voici-demo
channels:
  - conda-forge
dependencies:
  - python>=3.11
  - micromamba
  - pip
  - pip:
      - voici
```

```bash
mamba env create -f build-environment.yml
mamba activate voici-demo
```

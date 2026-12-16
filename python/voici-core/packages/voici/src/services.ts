// Copyright (c) Jupyter Development Team.
// Distributed under the terms of the Modified BSD License.

import { IConnectionStatus } from '@jupyterlab/services';
import labServices from '@jupyterlab/services-extension';
import liteServices from '@jupyterlite/services-extension';
import type { Token } from '@lumino/coreutils';

// Both pages run without a server. Prefer Lite's in-browser implementations
// whenever it provides a JupyterLab service (including workspace management).
const replaced = new Set<Token<unknown>>([IConnectionStatus]);
for (const plugin of liteServices) {
  if (plugin.provides) {
    replaced.add(plugin.provides);
  }
}

export const services = [
  ...labServices.filter(({ provides }) => !provides || !replaced.has(provides)),
  ...liteServices,
];

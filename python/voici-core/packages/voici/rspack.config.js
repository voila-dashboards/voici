// Copyright (c) Jupyter Development Team.
// Copyright (c) Voila Development Team.
// Distributed under the terms of the Modified BSD License.

const path = require('path');
const { Build, WPPlugin } = require('@jupyter/builder');
const baseConfig = require('@jupyter/builder/lib/webpack.config.base');
const { container } = require('@rspack/core');
const { merge } = require('webpack-merge');

const { dependencies } = require('./package.json');
const distRoot = path.resolve(__dirname, '../../voici_core/static/build');

const packageNames = Object.keys(dependencies).filter((name) => {
  const packageData = require(path.join(name, 'package.json'));
  return packageData.jupyterlab !== undefined;
});

const extras = Build.ensureAssets({
  packageNames,
  output: path.resolve(__dirname, 'build'),
  schemaOutput: distRoot,
  themeOutput: distRoot,
});

// Federated kernels and widgets must use the same service tokens as Voici.
const shared = {};
for (const [name, requiredVersion] of Object.entries(dependencies)) {
  shared[name] = {
    requiredVersion,
    singleton: !name.endsWith('-extension'),
  };
}

const licensePlugins = [];
if (!process.env.NO_WEBPACK_LICENSES) {
  licensePlugins.push(new WPPlugin.JSONLicenseWebpackPlugin({}));
}

module.exports = [
  merge(baseConfig, {
    mode: 'development',
    entry: {
      voici: ['./publicpath.js', './lib/bootstrap.js'],
      treepage: ['./publicpath.js', './lib/treebootstrap.js'],
    },
    output: {
      path: distRoot,
      library: {
        type: 'var',
        name: ['_JUPYTERLAB', 'CORE_OUTPUT'],
      },
      filename: '[name].js',
      chunkFilename: '[name].[contenthash:7].js',
    },
    resolve: {
      alias: {
        // Use the same TeX font and browser entry point as JupyterLab.
        '#default-font': '@mathjax/mathjax-tex-font/mjs',
        '#root/root.js': '@jupyterlab/mathjax-extension/lib/mathjaxroot.js',
      },
      fallback: { util: false },
    },
    module: {
      rules: [
        { resourceQuery: /raw/, type: 'asset/source' },
        { test: /\.(jpeg|ico)$/i, type: 'asset/resource' },
        // Only ship the WOFF2 fonts, as in JupyterLite.
        {
          test: /fontawesome-free[\\/]webfonts[\\/].*\.(svg|eot|ttf|woff)$/,
          type: 'asset/inline',
          generator: { dataUrl: () => 'data:,' },
        },
        {
          resourceQuery: /text/,
          type: 'asset/resource',
          generator: { filename: '[name][ext]' },
        },
      ],
    },
    plugins: [
      ...licensePlugins,
      new container.ModuleFederationPlugin({
        library: {
          type: 'var',
          name: ['_JUPYTERLAB', 'CORE_LIBRARY_FEDERATION'],
        },
        name: 'CORE_FEDERATION',
        shared,
      }),
    ],
  }),
  ...extras,
];

import '@fortawesome/fontawesome-free/css/all.min.css';
import '@fortawesome/fontawesome-free/css/v4-shims.min.css';
import { WidgetRenderer } from '@jupyter-widgets/jupyterlab-manager';
import { PageConfig, PathExt } from '@jupyterlab/coreutils';
import type { INotebookContent } from '@jupyterlab/nbformat';
import {
  OutputArea,
  OutputAreaModel,
  SimplifiedOutputArea,
} from '@jupyterlab/outputarea';
import { IRenderMimeRegistry } from '@jupyterlab/rendermime';
import { ServiceManager } from '@jupyterlab/services';
import { IKernelConnection } from '@jupyterlab/services/lib/kernel/kernel';
import { IKernelSpecs } from '@jupyterlite/services';
import { Widget } from '@lumino/widgets';
import {
  App as VoilaAppNameSpace,
  RenderedCells,
  VoilaApp,
} from '@voila-dashboards/voila';
import { VoilaWidgetManager } from '@voila-dashboards/widgets-manager8/lib/manager';

const PACKAGE = require('../package.json');

const WIDGET_MIMETYPE = 'application/vnd.jupyter.widget-view+json';

class VoiciWidgetManager extends VoilaWidgetManager {
  protected override _loadFromKernel(): Promise<void> {
    // A fresh Xeus kernel has no widget control comm until the notebook
    // imports ipywidgets. Query existing models via comm_info instead.
    return this._loadFromKernelModels();
  }
}

/**
 * App is the main application class. It is instantiated once and shared.
 */
export class VoiciApp extends VoilaApp {
  /**
   * Construct a new App object.
   *
   * @param options The instantiation options for an application.
   */
  constructor(options: App.IOptions) {
    super(options);
    this._kernelspecs = options.kernelspecs;
    this._serviceManager = options.serviceManager;
  }

  /**
   * The name of the application.
   */
  readonly name: string = 'Voici';

  /**
   * The version of the application.
   */
  readonly version = PACKAGE['version'];

  async renderWidgets(): Promise<void> {
    const serviceManager = this._serviceManager;
    if (!serviceManager) {
      console.error('Missing service manager');
      return;
    }

    const rendermime = await this.resolveRequiredService(IRenderMimeRegistry);
    App.typesetMarkdown(rendermime);

    await serviceManager.ready;
    const sessionManager = serviceManager.sessions;
    await sessionManager.ready;

    // The exported notebook is read-only. Read its nbformat data directly
    // without creating an editor model and a collaborative Yjs document.
    const notebook: INotebookContent = JSON.parse(
      PageConfig.getOption('notebookSrc')
    );
    const requestedKernelspec = notebook.metadata.kernelspec ?? {
      name: 'python',
      language: 'python',
    };

    const specs = this._kernelspecs?.specs?.kernelspecs;
    let spec;
    if (!specs) {
      console.error('No kernel available');
      return;
    }

    // First look if the specified kernel is available
    if (requestedKernelspec.name in specs) {
      console.log(`${requestedKernelspec.name} kernel is available!`);
      spec = specs[requestedKernelspec.name];
    }
    // Otherwise fallback to trying to find an available kernel for that language
    else {
      for (const name in specs) {
        if (requestedKernelspec.language === specs[name]?.language) {
          console.log(
            `${requestedKernelspec.name} kernel is not available, fallback to using ${specs[name]?.name}`
          );
          spec = specs[name];
          break;
        }
      }
    }

    if (!spec) {
      console.error(`No kernel available for ${requestedKernelspec.language}`);
      return;
    }

    // Get the notebook path from the page config to set the correct working directory
    const notebookPath = PageConfig.getOption('notebookPath') || '';
    const notebookName = PathExt.basename(notebookPath);

    const connection = await sessionManager.startNew({
      name: notebookName,
      path: notebookPath,
      type: 'notebook',
      kernel: spec,
    });
    const kernel = connection.kernel;
    if (!kernel) {
      console.error('Can not start kernel');
      return;
    }

    window.update_loading_text(0, 0, 'Starting up kernel...');
    // Wait for the kernel handshake before opening widget comms. A connection
    // can already be idle by the time the session is returned.
    await kernel.info;

    const widgetManager = new VoiciWidgetManager(kernel, rendermime);
    rendermime.removeMimeType(WIDGET_MIMETYPE);
    rendermime.addFactory(
      {
        safe: false,
        mimeTypes: [WIDGET_MIMETYPE],
        createRenderer: (options) => new WidgetRenderer(options, widgetManager),
      },
      -10
    );
    this.widgetManager = widgetManager;

    await App.executeCells({ source: notebook, rendermime, kernel });
    const node = document.getElementById('rendered_cells');
    if (node) {
      this.shell.add(new RenderedCells({ node }), 'main');
    }
  }

  private _serviceManager?: ServiceManager;
  private _kernelspecs?: IKernelSpecs;
}

/**
 * A namespace for App statics.
 */
export namespace App {
  /**
   * The instantiation options for an App application.
   */
  export interface IOptions extends VoilaAppNameSpace.IOptions {
    kernelspecs?: IKernelSpecs;
    serviceManager?: ServiceManager;
  }

  export function typesetMarkdown(rendermime: IRenderMimeRegistry): void {
    // Render latex in markdown cells
    const mdOutput = document.body.querySelectorAll('div.jp-MarkdownOutput');
    mdOutput.forEach((md) => {
      rendermime.latexTypesetter?.typeset(md as HTMLElement);
    });
  }

  export async function executeCells(options: {
    source: INotebookContent;
    rendermime: IRenderMimeRegistry;
    kernel: IKernelConnection;
  }): Promise<void> {
    const { source, rendermime, kernel } = options;
    const cellCount = source.cells.length;
    for (let idx = 0; idx < cellCount; idx++) {
      const cell = source.cells[idx];
      window.update_loading_text(idx + 1, cellCount, null);
      if (cell.cell_type !== 'code') {
        continue;
      }
      const model = new OutputAreaModel({ trusted: true });

      let area: OutputArea | SimplifiedOutputArea;
      if (PageConfig.getOption('include_output_prompt') === 'true') {
        area = new OutputArea({
          model,
          rendermime,
        });
      } else {
        area = new SimplifiedOutputArea({
          model,
          rendermime,
        });
      }
      area.future = kernel.requestExecute({
        code: Array.isArray(cell.source) ? cell.source.join('') : cell.source,
      });

      await area.future.done;
      const element = document.querySelector(`[cell-index="${idx + 1}"]`);
      if (element && PageConfig.getOption('include_output')) {
        if (area.node.childNodes.length > 0) {
          element.lastElementChild?.classList.remove(
            'jp-mod-noOutputs',
            'jp-mod-noInput'
          );
          const wrapper = document.createElement('div');
          wrapper.classList.add('jp-Cell-outputWrapper');
          const collapser = document.createElement('div');
          collapser.classList.add(
            'jp-Collapser',
            'jp-OutputCollapser',
            'jp-Cell-outputCollapser'
          );
          wrapper.appendChild(collapser);
          element.lastElementChild?.appendChild(wrapper);

          area.node.classList.add('jp-Cell-outputArea');

          // Why do we need this? Are we missing a CSS class?
          area.node.style.display = 'flex';
          area.node.style.flexDirection = 'column';

          Widget.attach(area, wrapper);
        }
      }
    }

    window.display_cells();
    window.dispatchEvent(new Event('resize'));
  }
}

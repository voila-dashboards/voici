// Copyright (c) Jupyter Development Team.
// Distributed under the terms of the Modified BSD License.

import { expect, test } from '@playwright/test';

test.describe('Voici Tests', () => {
  let errors: string[];

  test.beforeEach(({ page }) => {
    page.setDefaultTimeout(600000);

    errors = [];
    page.on('console', (message) => {
      console.log('CONSOLE MSG ---', message.text());
      if (message.type() === 'error') {
        errors.push(message.text());
      }
    });
  });

  test.afterEach(async ({ page }) => {
    await page.close({ runBeforeUnload: true });
  });

  test('Render Tree', async ({ page }, testInfo) => {
    await page.goto('lite');

    const widget = await page.getByText('widgets');

    // Wait a bit for the theme to be applied
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-tree.png');

    // The tree has no widget registry for the widget extensions of the demo.
    expect(errors.filter((text) => text.includes('failed to activate'))).toEqual([]);

    await widget.click();

    expect(await page.screenshot()).toMatchSnapshot('voici-subtree.png');

    const goUp = await page.getByTitle('Jupyter Server Root').locator('svg');
    await goUp.click();

    expect(await page.screenshot()).toMatchSnapshot('voici-tree.png');
  });

  test('Keep the query and fragment when redirecting to the tree', async ({ page }) => {
    await page.goto('lite/voici/?theme=dark#overview');
    await expect(page).toHaveURL(/\/lite\/voici\/tree\/index\.html\?theme=dark#overview$/);
  });

  test('Render Simple Notebook', async ({ page, context }, testInfo) => {
    await page.goto('lite');
    // Wait for page to load
    const voici = await page.getByText('voici.ipynb');

    // Open the notebook in a new tab
    [page] = await Promise.all([context.waitForEvent('page'), voici.click()]);

    // Wait for page to load
    await page.waitForSelector('.jupyter-widgets');
    // Wait a bit for the theme to be applied
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-simple.png');

    // Changing the dropdown must reach the Python callback and update bqplot.
    const indicator = 'GDP growth (annual %)';
    await page.getByRole('combobox').first().selectOption({ label: indicator });
    await expect(page.locator('svg text').filter({ hasText: indicator })).toBeVisible();
  });

  test('Render bqplot Notebook', async ({ page, context }, testInfo) => {
    await page.goto('lite');
    const widget = await page.getByText('widgets');
    await widget.click();
    const bqplot = await page.getByText('bqplot.ipynb');

    // Open the notebook in a new tab
    [page] = await Promise.all([context.waitForEvent('page'), bqplot.click()]);

    // Wait for page to load
    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-bqplot.png');
  });

  test('Render ipycanvas Notebook', async ({ page, context }, testInfo) => {
    await page.goto('lite');

    const widget = await page.getByText('widgets');
    await widget.click();
    const ipycanvas = await page.getByText('ipycanvas.ipynb');

    // Open the notebook in a new tab
    [page] = await Promise.all([
      context.waitForEvent('page'),
      ipycanvas.click(),
    ]);

    // Wait for page to load
    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-ipycanvas.png');
  });

  test('Render dark theme', async ({ page }, testInfo) => {
    await page.goto('lite/voici/render/widgets/bqplot.html?theme=dark');

    // Wait for page to load
    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-dark.png');

    // A new kernel has no widget control comm to answer the widget manager.
    expect(errors.filter((text) => text.includes('No such comm registered'))).toEqual([]);
  });

  test('Local module imports', async ({ page, context }, testInfo) => {
    await page.goto('lite');

    const localModule = page.getByText('local_module');
    await localModule.click();

    // Open the local_imports notebook
    const notebook = page.getByText('local_imports.ipynb');
    [page] = await Promise.all([context.waitForEvent('page'), notebook.click()]);

    // Verify clean_column_names computed correctly
    await page.waitForSelector("text=['first_name', 'last_name', 'email_address']", { timeout: 60000 });

    // Verify filter_outliers removed the outlier (100)
    await expect(page.locator('text=[10, 12, 11, 13, 12, 11, 14, 12]')).toBeVisible();
  });

  test('Respect hidden outputs with only language_info for kernel fallback', async ({ page }) => {
    await page.route('**/local_imports.html', async (route) => {
      const response = await route.fetch();
      const body = (await response.text()).replace(
        /(<script id="jupyter-config-data"[^>]*>)([\s\S]*?)<\/script>/,
        (match, tag, json) => {
          const config = JSON.parse(json);
          delete config.notebookSrc.metadata.kernelspec.language;
          config.include_output = false;
          return tag + JSON.stringify(config) + '</script>';
        }
      );
      await route.fulfill({ response, body });
    });

    await page.goto('lite/voici/render/local_module/local_imports.html');
    await expect(page.locator('#rendered_cells')).toBeVisible({ timeout: 60000 });
    await expect(page.locator('.jp-Cell-outputArea')).toHaveCount(0);
  });

  test('Navigate via relative notebook link', async ({ page, context }, testInfo) => {
    await page.goto('lite');

    // Open the main voici.ipynb notebook which contains markdown links to other notebooks
    const voici = page.getByText('voici.ipynb');
    [page] = await Promise.all([context.waitForEvent('page'), voici.click()]);

    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    const bqplotLink = page.locator('a', { hasText: 'bqplot' }).first();
    await bqplotLink.click();

    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    // Verify the URL changed to the bqplot.html page
    expect(page.url()).toContain('bqplot.html');
  });

  test('Navigate via relative file link', async ({ page, context }, testInfo) => {
    await page.goto('lite');

    const voici = page.getByText('voici.ipynb');
    [page] = await Promise.all([context.waitForEvent('page'), voici.click()]);

    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    const readmeLink = page.locator('a', { hasText: 'README' }).first();
    await readmeLink.click();

    await page.waitForURL(/README\.md/);

    // Verify the URL changed to the README.md page
    expect(page.url()).toContain('README.md');
  });

  test('Download file via relative link', async ({ page, context }, testInfo) => {
    await page.goto('lite');

    const voici = page.getByText('voici.ipynb');
    [page] = await Promise.all([context.waitForEvent('page'), voici.click()]);

    await page.waitForSelector('.jupyter-widgets');
    await page.waitForTimeout(1000);

    const downloadPromise = page.waitForEvent('download');
    const csvLink = page.locator('a', { hasText: 'Download the data' }).first();
    await csvLink.click();

    const download = await downloadPromise;

    expect(download.suggestedFilename()).toBe('indicators.csv');
  });

  test('Render material template', async ({ page, context }, testInfo) => {
    await page.goto('material');

    const widget = await page.getByText('widgets');

    // Wait a bit for the theme to be applied
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot('voici-tree-material.png');
    await page.waitForTimeout(1000);

    await widget.click();
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot(
      'voici-subtree-material.png'
    );

    await page.click('a:text("..")');

    const voici = page.getByText('voici.ipynb');

    expect(await page.screenshot()).toMatchSnapshot('voici-tree-material.png');

    // Open the notebook (The material template does not open in a new tab?)
    await voici.click();

    // Wait for page to load
    await page.waitForSelector('.jupyter-widgets');
    // Wait a bit for the theme to be applied
    await page.waitForTimeout(1000);

    expect(await page.screenshot()).toMatchSnapshot(
      'voici-simple-material.png'
    );
  });
});

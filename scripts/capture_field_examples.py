"""Capture the CO/Cu density difference and Cu(111) potential walkthroughs."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from capture_readme_screenshots import (
    ASSET_DIR, ROOT, open_scene, save_gif, screenshot_frame, sync_github_readme_assets,
)


def save_media(name, frames, still):
    still.save(ASSET_DIR / (name + ".png"), optimize=True)
    save_gif(frames, ASSET_DIR / (name + ".gif"),
             duration=[1600, *([480] * (len(frames) - 2)), 1600])


def density_difference(browser):
    editor, page = open_scene(browser, str(ROOT / "v_ase/data/CO-on-Cu.vase"), viz_only=True)
    try:
        page.wait_for_function("""() => {
            const app = window.__ASE_APP__;
            return app.state.volumetricSurfaceSummary?.surfaceCount === 2 && app.densityGraph.lastExport;
        }""")
        page.evaluate("window.__ASE_APP__.openEditorRoute('volumetric')")
        page.locator('#density-settings').click()
        mode = page.locator('#density-graph-style')
        extent = page.locator('#density-graph-extent')

        def capture(ready):
            page.wait_for_function(ready)
            page.wait_for_timeout(300)
            return screenshot_frame(page)

        still = capture("window.__ASE_APP__.densityGraph.lastExport?.grid")
        mode.select_option('both')
        line_and_map = capture("""() => {
            const graph = window.__ASE_APP__.densityGraph.current;
            return graph.lastExport?.grid && graph.plot.data.some(trace => trace.type === 'contour');
        }""")
        extent.select_option('periodic')
        repeated = capture("window.__ASE_APP__.densityGraph.current.periodicAxes")
        repeated.save(ASSET_DIR / 'charge_density_periodic.png', optimize=True)
        save_media('readme_charge_density_difference', [still, line_and_map, repeated], still)
        still.save(ASSET_DIR / 'charge_density_difference.png', optimize=True)
    finally:
        page.close()
        editor.close()


def copper_potential(browser):
    with TemporaryDirectory() as directory, ZipFile(ROOT / 'examples/cu111_locpot/Cu111-LOCPOT.zip') as archive:
        path = Path(archive.extract('LOCPOT', directory))
        editor, page = open_scene(browser, str(path), viz_only=True)
        try:
            page.evaluate("window.__ASE_APP__.openEditorRoute('volumetric')")
            page.locator('#volume-open-average').click()
            page.wait_for_function("window.__ASE_APP__.densityGraph.current?.profileView?.profile.axis === 2")
            page.wait_for_function("""() => {
                const plot = window.__ASE_APP__.densityGraph.current.plot;
                return plot.querySelector('.xtitle')?.textContent.includes('Å')
                    && plot.querySelector('.ytitle')?.textContent.includes('eV');
            }""")
            page.locator('#density-settings').click()
            if not page.locator('#vac-region').is_visible():
                page.locator('#density-vacuum > summary').click()
            region = page.locator('#vac-region')
            region.select_option('1')
            page.wait_for_function("document.getElementById('vac-result').textContent.includes('Mean')")
            page.locator('#vac-result').scroll_into_view_if_needed()
            still = screenshot_frame(page)
            frames = [still]

            # Hover the actual plot so both the tooltip and the matching section
            # in the viewport follow the same physical z position.
            for fraction in (.10, .28, .36, .46, .54, .64, .79, .94):
                point = page.evaluate("""fraction => {
                    const graph = window.__ASE_APP__.densityGraph.current.plot;
                    const {xaxis, yaxis} = graph._fullLayout;
                    const data = graph.data[0];
                    const i = Math.round(fraction * (data.x.length - 1));
                    const bounds = graph.getBoundingClientRect();
                    return [bounds.left + xaxis._offset + xaxis.l2p(data.x[i]),
                        bounds.top + yaxis._offset + yaxis.l2p(data.y[i])];
                }""", fraction)
                page.mouse.move(*point)
                page.wait_for_function("window.__ASE_APP__.densityGraph.current?.probe")
                page.wait_for_timeout(120)
                frames.append(screenshot_frame(page))
            save_media('readme_cu111_locpot', frames, still)
        finally:
            page.close()
            editor.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('example', choices=['both', 'density', 'potential'], default='both', nargs='?')
    args = parser.parse_args()
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            if args.example in ('both', 'density'):
                density_difference(browser)
            if args.example in ('both', 'potential'):
                copper_potential(browser)
        finally:
            browser.close()
    sync_github_readme_assets()

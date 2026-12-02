import base64

import numpy as np
from ase import Atoms
from ase.io.cube import write_cube
from playwright.sync_api import expect, sync_playwright

from tests.ui_navigation import open_editor_route
from v_ase.project import read_project_archive
from v_ase.session import sessions
from v_ase.viewer import find_free_port, view
from v_ase.volumetric import VolumetricData


def test_imported_fields_signed_list_and_dataset_colors(tmp_path):
    atoms = Atoms("H", positions=[[1., 1., 1.]], cell=[4., 4., 4.])
    x = np.broadcast_to(np.linspace(-1, 1, 9)[:, None, None], (9, 8, 7))
    files = []
    for name, values in (("A", 2. + .1 * x), ("B", 2. + x), ("C", 4. + 2 * x)):
        path = tmp_path / f"{name}.cube"
        with path.open("w") as handle:
            write_cube(handle, atoms, data=values)
        files.append(path)
    editor = view(atoms, notebook=True, open_browser=False, block=False, port=find_free_port(),
                  close_on_disconnect=False, viz_only=True)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 950})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            open_editor_route(page, "volumetric")
            page.locator("#volume-import-precision").select_option("float64")
            for count, path in enumerate(files, start=1):
                page.locator("#volume-file").set_input_files(path)
                page.wait_for_function("""count => {
                    const app = window.__ASE_APP__;
                    return app.volumetricDatasets().length === count && !document.body.dataset.busy
                        && app.state.volumetricSurfaceSummary?.datasetId === app.volumetricDatasets().at(-1)?.id;
                }""", arg=count)
            session = sessions[editor.session_id]
            imported = tuple(session.volumetric_datasets)
            ids = [dataset.dataset_id for dataset in imported]
            page.locator("#volume-dataset").select_option(ids[0])
            expect(page.locator("#volume-positive-color")).to_be_visible()
            expect(page.locator("#volume-negative-color")).to_be_hidden()
            page.locator("#volume-positive-color").fill("#1447a1")

            open_editor_route(page, "scene-fields")
            page.locator("#scene-field-combine").click()
            combine = page.get_by_role("button", name="Combine Fields", exact=True)
            expect(combine).to_be_disabled()
            rows = [page.locator(f'#volume-difference-terms [data-dataset-id="{dataset_id}"]') for dataset_id in ids]
            for row, operation in zip(rows, ("add", "add", "subtract")):
                row.locator("select").select_option(operation)
            expect(page.locator("#volume-combination-expression")).to_have_text(
                f"{imported[0].name} + {imported[1].name} − {imported[2].name}"
            )
            expect(combine).to_be_disabled()
            page.locator("#volume-assume-compatible").check()
            combine.click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__, surface = app.state.volumetricSurfaceSummary;
                return app.volumetricDatasets().length === 4
                    && surface?.datasetId === app.volumetricDatasets()[3].id && surface.surfaceCount === 2;
            }""")
            signed = session.volumetric_datasets[3]
            expected = imported[0].values + imported[1].values - imported[2].values
            np.testing.assert_array_equal(signed.values, expected)
            assert signed.precision == "float64"
            assert signed.minimum < 0 < signed.maximum
            assert signed.metadata["coefficients"] == [1., 1., -1.]
            assert signed.metadata["units_compatibility"] == "user_declared"

            page.locator("#volume-positive-color").fill("#39af24")
            page.locator("#volume-negative-color").fill("#d42b70")
            page.wait_for_function("""() => {
                const surfaces = window.__ASE_APP__.renderer.volumetricSurfaces;
                return surfaces.some(s => s.level > 0 && s.material.color.getHexString() === '39af24')
                    && surfaces.some(s => s.level < 0 && s.material.color.getHexString() === 'd42b70');
            }""")
            open_editor_route(page, "scene-fields")
            page.locator(f'#scene-field-list [data-object-id="{ids[0]}"]').click()
            expect(page.locator("#volume-positive-color")).to_have_value("#1447a1")
            expect(page.locator("#volume-negative-color")).to_be_hidden()
            page.locator(f'#scene-field-list [data-object-id="{signed.dataset_id}"]').click()
            expect(page.locator("#volume-positive-color")).to_have_value("#39af24")
            expect(page.locator("#volume-negative-color")).to_have_value("#d42b70")

            page.locator("#scene-field-combine").click()
            rows[2].locator("input").fill(".5")
            page.locator("#volume-assume-compatible").check()
            combine.click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.volumetricDatasets().length === 5
                    && app.state.volumetricSurfaceSummary?.datasetId === app.volumetricDatasets()[4].id;
            }""")
            scaled = session.volumetric_datasets[4]
            np.testing.assert_array_equal(scaled.values, imported[0].values + imported[1].values - .5 * imported[2].values)
            assert scaled.metadata["coefficients"] == [1., 1., -.5]
            expect(page.locator("#volume-negative-color")).to_be_hidden()
            expect(page.locator("#volume-surface-mode")).to_have_value("single")

            page.locator("#volume-tool-tab-difference").click()
            rows[0].locator("select").select_option("exclude")
            rows[1].locator("select").select_option("subtract")
            rows[2].locator("input").fill("1")
            page.locator("#volume-assume-compatible").check()
            combine.click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__, surface = app.state.volumetricSurfaceSummary;
                return app.volumetricDatasets().length === 6 && surface?.datasetId === app.volumetricDatasets()[5].id
                    && surface.renderedLevels.length === 1 && surface.renderedLevels[0] < 0;
            }""")
            np.testing.assert_array_equal(session.volumetric_datasets[5].values, -imported[1].values - imported[2].values)
            expect(page.locator("#volume-positive-color")).to_be_hidden()
            expect(page.locator("#volume-negative-color")).to_be_visible()

            payload = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const blob = await app.api.saveProject(null, app.projectSettingsSnapshot('vase'));
                return await app.blobToDataUrl(blob);
            }""")
            project = tmp_path / "fields.vase"
            project.write_bytes(base64.b64decode(payload.split(",")[1]))
            display = read_project_archive(project).settings["display"]
            assert display["volumetricDatasetColors"][signed.dataset_id] == {"positive": "#39af24", "negative": "#d42b70"}
            reopened = view(project, notebook=True, open_browser=False, block=False, port=find_free_port(),
                            close_on_disconnect=False)
            try:
                page.goto(reopened.url)
                page.wait_for_function("window.__ASE_APP__?.collaborationReady")
                open_editor_route(page, "scene-fields")
                page.locator(f'#scene-field-list [data-object-id="{signed.dataset_id}"]').click()
                expect(page.locator("#volume-positive-color")).to_have_value("#39af24")
                expect(page.locator("#volume-negative-color")).to_have_value("#d42b70")
            finally:
                reopened.close()
            browser.close()
    finally:
        editor.close()


def test_frame_bound_combination_keeps_its_surface_and_plane_identity():
    first = Atoms("H", positions=[[1., 1., 1.]], cell=[4., 4., 4.])
    second = first.copy()
    second.positions[0, 0] = 2.
    x = np.broadcast_to(np.linspace(-1, 1, 9)[:, None, None], (9, 8, 7))
    fields = [
        VolumetricData(name, data, first.cell.array, pbc=first.pbc,
                       units="e/angstrom^3", quantity="charge_density",
                       metadata={"source_file": "source.CHG", "source_frame": source,
                                 "trajectory_frame": frame})
        for name, data, source, frame in (("Frame 1", 2. + x, 0, 0), ("Common", 2. + .1 * x, 1, None),
                                          ("Frame 2", 2. - x, 1, 1))
    ]
    editor = view([first, second], volumetric_datasets=fields, initial_frame=0,
                  notebook=True, open_browser=False, block=False, port=find_free_port(),
                  close_on_disconnect=False, viz_only=True)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 950})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            open_editor_route(page, "scene-fields")
            page.locator("#scene-field-combine").click()
            for field, method in zip(fields[:2], ("add", "subtract")):
                page.locator(f'#volume-difference-terms [data-dataset-id="{field.dataset_id}"] select').select_option(method)
            page.get_by_role("button", name="Combine Fields", exact=True).click()
            page.wait_for_function("window.__ASE_APP__.state.volumetricSurfaceSummary?.surfaceCount === 2")
            result = sessions[editor.session_id].volumetric_datasets[-1]
            assert result.metadata["trajectory_frame"] == 0
            assert page.evaluate("""id => window.__ASE_APP__.volumetricDatasetFrameAssignments().get(id)""",
                                 fields[1].dataset_id) is None
            page.evaluate("""id => window.v_aseAI.apply({operation: {
                name: 'add-volumetric-plane', datasetId: id, hkl: [0, 0, 1], resolution: 128
            }})""", result.dataset_id)
            page.wait_for_function("""() => [...window.__ASE_APP__.renderer.volumetricPlanes.values()]
                .some(record => record.group.visible)""")

            page.locator("#btn-frame-next").click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.metadata.current_frame === 1
                    && document.getElementById('volume-status').textContent.includes('No scalar field for frame 2');
            }""")
            # A direct request after switching frames must also respect the binding.
            page.evaluate("window.__ASE_APP__.updateVolumetricSurface({recordHistory: false})")
            state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const [plane] = app.volumetricPlanes();
                return { selected: app.state.display.volumetricDatasetId, plane: plane.datasetId,
                    surfaces: app.renderer.volumetricSurfaces.length,
                    planeVisible: app.renderer.volumetricPlanes.get(plane.id)?.group.visible ?? false };
            }""")
            assert state == {"selected": result.dataset_id, "plane": result.dataset_id,
                             "surfaces": 0, "planeVisible": False}

            page.locator("#btn-frame-prev").click()
            page.wait_for_function("""id => {
                const app = window.__ASE_APP__;
                return app.state.atoms.metadata.current_frame === 0
                    && app.state.volumetricSurfaceSummary?.datasetId === id
                    && [...app.renderer.volumetricPlanes.values()].some(record => record.group.visible);
            }""", arg=result.dataset_id)
            browser.close()
    finally:
        editor.close()

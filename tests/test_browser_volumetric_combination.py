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
            open_editor_route(page, "isosurfaces")
            for count, path in enumerate(files, start=1):
                page.locator("#volume-file").set_input_files(path)
                page.locator("#volume-import-precision").select_option("float64")
                page.locator("#volume-import button[type=submit]").click()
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

            open_editor_route(page, "isosurfaces")
            page.locator("#volume-tool-tab-difference").click()
            combine = page.get_by_role("button", name="Combine datasets", exact=True)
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
            for source in ids:
                row = page.locator(f'#objects-list [data-scene-id="dataset:{source}"]')
                expect(row).to_have_attribute("data-parent-id", "dataset:" + signed.dataset_id)
                expect(row.locator("input")).not_to_be_checked()
            parent = page.locator(f'#objects-list [data-scene-id="dataset:{signed.dataset_id}"] .scene-disclosure')
            parent.click()
            expect(row).to_be_hidden()
            page.evaluate("window.__ASE_APP__.renderSceneNavigatorObjects()")
            expect(row).to_be_hidden()
            parent.click()
            expect(row).to_be_visible()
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
            open_editor_route(page, "isosurfaces")
            page.locator(f'#objects-list [data-object-id="dataset:{ids[0]}"]').click()
            expect(page.locator("#volume-positive-color")).to_have_value("#1447a1")
            expect(page.locator("#volume-negative-color")).to_be_hidden()
            page.locator(f'#objects-list [data-object-id="dataset:{signed.dataset_id}"]').click()
            expect(page.locator("#volume-positive-color")).to_have_value("#39af24")
            expect(page.locator("#volume-negative-color")).to_have_value("#d42b70")

            page.locator("#volume-tool-tab-difference").click()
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
                open_editor_route(page, "isosurfaces")
                page.locator(f'#objects-list [data-object-id="dataset:{signed.dataset_id}"]').click()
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
            open_editor_route(page, "isosurfaces")
            page.locator("#volume-tool-tab-difference").click()
            for field, method in zip(fields[:2], ("add", "subtract")):
                page.locator(f'#volume-difference-terms [data-dataset-id="{field.dataset_id}"] select').select_option(method)
            page.get_by_role("button", name="Combine datasets", exact=True).click()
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
                    && document.getElementById('volume-status').textContent.includes('No volumetric data for frame 2');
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


def test_renamed_locpot_profile_and_viewport_export(tmp_path):
    atoms = Atoms("Cu", positions=[[2, 2, 10]], cell=[4, 4, 20], pbc=True)
    source = tmp_path / "potential.txt"
    profile = [4] * 14 + list(range(12)) + [6] * 14
    source.write_text(
        "Slab\n1\n4 0 0\n0 4 0\n0 0 20\nCu\n1\nDirect\n0.5 0.5 0.5\n\n3 3 40\n"
        + "".join(" ".join([str(value)] * 9) + "\n" for value in profile)
    )
    editor = view(atoms, notebook=True, open_browser=False, block=False, port=find_free_port(),
                  close_on_disconnect=False, viz_only=True)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1500, "height": 940})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            open_editor_route(page, "isosurfaces")
            page.locator("#volume-file").set_input_files(source)
            page.locator("#import-format").select_option("locpot")
            page.locator("#import-potential").select_option("LVHAR")
            page.locator("#volume-import-precision").select_option("float64")
            page.locator("#import-name").fill("Slab potential")
            page.locator("#volume-import button[type=submit]").click()
            page.wait_for_function("window.__ASE_APP__.volumetricDatasets().length === 1")
            page.locator(".volume-style-only[data-editor-route=volumetric]").click()
            page.locator("#volume-open-average").click()
            page.wait_for_function("!!window.__ASE_APP__.densityGraph.profileView")
            regions = page.evaluate("window.__ASE_APP__.densityGraph.profileView.profile.regions")
            assert [region["mean_eV"] for region in regions] == [4, 6]
            expect(page.locator("#density-graph-plot .xtitle")).to_contain_text("(Å)")
            expect(page.locator("#density-graph-plot .ytitle")).to_contain_text("(eV)")
            assert page.evaluate("window.__ASE_APP__.volumetricPlanes().length") == 0
            page.locator("#density-graph-plot .nsewdrag").first.hover()
            page.wait_for_function("!!window.__ASE_APP__.densityGraph.probe")
            page.locator("#density-placement").click()
            page.wait_for_function("!window.__ASE_APP__.densityGraph.probe")
            assert page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const image = await app.renderOptimizedImage(800, 600, {includeGraph: true});
                return image.size;
            }""") > 1000
            browser.close()
    finally:
        editor.close()


def test_drop_grids_combine_only_included_terms_and_keep_plots_independent():
    atoms = Atoms("H", positions=[[1., 1., 1.]], cell=[4., 4., 4.], pbc=True)
    potential = VolumetricData("LOCPOT", np.zeros((5, 6, 7)), atoms.cell.array, pbc=True,
                               quantity="electrostatic_potential", units="eV")
    editor = view([atoms, atoms.copy()], initial_frame=1, notebook=True, open_browser=False,
                  block=False, port=find_free_port(), close_on_disconnect=False,
                  volumetric_datasets=[potential])
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1520, "height": 980})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.collaborationReady")
            for i in range(2):
                data = "H\n1\n4 0 0\n0 4 0\n0 0 4\nH\n1\nDirect\n.25 .25 .25\n\n4 4 4\n"
                data += " ".join(str(1 + (j + i) % 7) for j in range(64)) + "\n"
                page.evaluate('''text => {
                    const transfer = new DataTransfer();
                    transfer.items.add(new File([text], "CHGCAR"));
                    document.body.dispatchEvent(new DragEvent("drop", {bubbles:true, dataTransfer: transfer}));
                }''', data)
                page.locator('[name=open-file-mode][value=volume]').check()
                page.locator('#open-file-confirm').click()
                expect(page.locator('#import-format')).to_have_value("chgcar")
                page.locator('#volume-import button[type=submit]').click()
                page.wait_for_function("n => window.__ASE_APP__.volumetricDatasets().length === n", arg=i+2)
            session = sessions[editor.session_id]
            assert session.frame_count == 2
            assert all(d.metadata["trajectory_frame"] == 1 for d in session.volumetric_datasets[1:])
            page.locator("#volume-tool-tab-difference").click()
            operations = page.locator("#volume-difference-terms select")
            operations.nth(0).select_option("exclude")
            operations.nth(1).select_option("add")
            operations.nth(2).select_option("subtract")
            page.locator("#btn-volume-difference").click()
            page.wait_for_function("window.__ASE_APP__.volumetricDatasets().length === 4")
            assert session.volumetric_datasets[-1].values.shape == (4, 4, 4)
            assert potential.dataset_id not in session.volumetric_datasets[-1].metadata["sources"]
            open_editor_route(page, "volumetric")
            for _ in range(2):
                page.locator("#btn-volume-plane-add").click()
                page.locator("#volume-open-section").click()
                page.wait_for_function("window.__ASE_APP__.densityGraph.lastExport?.grid")
            page.locator("#density-cell").check()
            page.locator("#density-labels").uncheck()
            page.wait_for_function("window.__ASE_APP__.densityGraph.plot.data.some(t => t.name === 'Unit cell')")
            page.evaluate('''() => Plotly.relayout(window.__ASE_APP__.densityGraph.plot,
                {'xaxis.range': [0, .5], 'yaxis.range': [1, 3]})''')
            page.locator("#density-reset").click()
            page.wait_for_function("window.__ASE_APP__.densityGraph.plot._fullLayout.xaxis.range[1] > .5")
            expect(page.locator("#density-cell")).to_be_checked()
            expect(page.locator("#density-labels")).not_to_be_checked()
            page.locator("#volume-open-average").click()
            page.wait_for_function("window.__ASE_APP__.densityGraph.profileView")
            expect(page.locator(".density-graph")).to_have_count(3)
            expect(page.locator("#objects-list [data-scene-id^='plot:']")).to_have_count(3)
            page.locator("#density-graph-close").click()
            expect(page.locator(".density-graph")).to_have_count(2)
            browser.close()
    finally:
        editor.close()

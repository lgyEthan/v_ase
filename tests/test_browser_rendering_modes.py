import base64
from tests.ui_navigation import open_document_menu
from tests.ui_navigation import click_view_control
import io
import math
import hashlib
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from ase import Atoms
from ase.build import molecule
from ase.constraints import FixAtoms, FixedLine, FixedPlane, FixScaled, Hookean
from ase.io import read, write
from PIL import Image
from playwright._impl._errors import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

from examples.readme_scenes import make_ai_pyridinic_graphene_scene
from v_ase.io import set_atom_labels
from v_ase.session import sessions
from v_ase.viewer import find_free_port, view
from tests.ui_navigation import open_editor_route, expand_appearance_rows
from v_ase.volumetric import VolumetricData


def _expand_inspector(page):
    page.wait_for_function('window.__ASE_APP__?.collaborationReady && !document.body.dataset.busy')
    if page.locator('body').evaluate("element => element.classList.contains('inspector-collapsed')"):
        page.click('#editor-inspector-toggle')
        page.wait_for_function("!document.body.classList.contains('inspector-collapsed')")
        page.wait_for_function("document.getElementById('inspector').getBoundingClientRect().width >= 320")
    page.wait_for_function("() => !document.body.getAnimations().some(a=>a.playState==='running' || a.pending)")


def _open_panel(page, panel):
    open_editor_route(page, panel)
    details = page.locator(f'[data-panel="{panel}"]')
    if not details.evaluate("element => element.open"):
        details.locator('summary').click()


def _select_structure_section(page, section):
    open_editor_route(page, section)
    page.wait_for_function(
        """section => {
            const panel = document.querySelector(`[data-panel="${section}"]`);
            if (!panel) return false;
            const inspector = document.getElementById('inspector');
            const inspectorRect = inspector.getBoundingClientRect();
            const panelRect = panel.getBoundingClientRect();
            return panel.open
                && panelRect.bottom >= inspectorRect.top
                && panelRect.top <= inspectorRect.bottom;
        }""",
        arg=section,
    )


def test_help_dialog_stays_inside_viewport_and_scrolls_to_every_section():
    port = find_free_port()
    editor = view(
        Atoms("H", positions=[[0.0, 0.0, 0.0]]),
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 980, "height": 620})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1")
            open_document_menu(page, 'Help')
            page.click('[data-editor-menu-action="shortcuts"]')
            metrics = page.evaluate("""() => {
                const modal = document.querySelector('#modal-container .modal');
                const content = document.getElementById('modal-content');
                const actions = document.querySelector('#modal-container .modal-actions');
                const modalRect = modal.getBoundingClientRect();
                const actionsRect = actions.getBoundingClientRect();
                return {
                    modalTop: modalRect.top,
                    modalBottom: modalRect.bottom,
                    actionsBottom: actionsRect.bottom,
                    viewportHeight: window.innerHeight,
                    clientHeight: content.clientHeight,
                    scrollHeight: content.scrollHeight,
                    overflowY: getComputedStyle(content).overflowY,
                    helpClass: modal.classList.contains('help-modal'),
                };
            }""")
            assert metrics["helpClass"] is True
            assert metrics["modalTop"] >= 0
            assert metrics["modalBottom"] <= metrics["viewportHeight"]
            assert metrics["actionsBottom"] <= metrics["viewportHeight"]
            assert metrics["scrollHeight"] > metrics["clientHeight"]
            assert metrics["overflowY"] == "auto"
            page.locator("#modal-content").hover()
            page.mouse.wheel(0, 1200)
            page.wait_for_function("document.getElementById('modal-content').scrollTop > 100")
            assert page.locator("#modal-content .help-section-title").last.is_visible()
            page.click("#modal-close")
            browser.close()
    finally:
        editor.close()


def test_export_capture_defers_resize_until_exact_frame_is_finished():
    editor = view(
        Atoms("H", positions=[[0, 0, 0]]), notebook=True, block=False,
        port=find_free_port(), close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                pytest.skip(f"Playwright Chromium unavailable: {error}")
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1")
            result = page.evaluate("""() => {
                const viewer = window.__ASE_APP__.renderer;
                const capture = viewer.beginExportCapture(800, 500);
                const size = () => {
                    const target = {x: 0, y: 0, set(x, y) {this.x = x; this.y = y;}};
                    viewer.renderer.getSize(target);
                    return [target.x, target.y];
                };
                const during = size();
                viewer.container.getBoundingClientRect = () => ({width: 420, height: 300});
                viewer.onResize();
                const deferred = size();
                const pending = viewer.exportCaptureResizePending;
                viewer.endExportCapture(capture);
                return {during, deferred, pending, restored: size(), active: viewer.exportCaptureActive};
            }""")
            assert result["during"] == [800, 500]
            assert result["deferred"] == [800, 500]
            assert result["pending"] is True
            assert result["restored"] == [420, 300]
            assert result["active"] is False
            browser.close()
    finally:
        editor.close()


def test_supported_rotation_pivots_select_the_explicit_geometric_or_mass_weighted_center():
    atoms = Atoms("HHe", positions=[[0, 0, 0], [2, 0, 0]], masses=[1, 3])
    editor = view(atoms, notebook=True, block=False, port=find_free_port(), viz_only=False,
                  close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")
            options = page.locator("#rotate-pivot option").all_text_contents()
            assert options[:2] == ["Selection centroid", "Center of mass"]
            result = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const indices = [0, 1];
                const gui = ['selection', 'com'].map(mode => {
                    app.state.display.rotatePivot = mode;
                    return app.rotationPivotPosition(indices).x;
                });
                const semantic = ['centroid', 'com'].map(pivot =>
                    app.aiRotationPivot({pivot}, indices, app.state.atoms.positions).x);
                return {gui, semantic};
            }""")
            assert result == {"gui": [1.0, 1.5], "semantic": [1.0, 1.5]}
            browser.close()
    finally:
        editor.close()


def test_camera_fit_and_box_selection_follow_optical_zoom_and_visual_translation():
    positions = [[-6, -2, 0], [6, 2, 0], [0, -3, 1], [0, 3, -1]]
    atoms = Atoms("C4", positions=positions)
    editor = view(atoms, notebook=True, block=False, port=find_free_port(), viz_only=False,
                  close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(editor.url)
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4"
                " && window.__ASE_APP__?.collaborationReady"
            )
            result = page.evaluate("""() => {
                const {renderer: r, selection, state} = window.__ASE_APP__;
                r.setProjectionMode('perspective');
                r.controls.target.set(0, 0, 0);
                r.camera.position.set(9, 12, 20);
                r.camera.lookAt(r.controls.target);
                r.setPixelsPerAngstrom(r.currentPixelsPerAngstrom() * 3,
                    {optical:true, notify:false});
                document.getElementById('btn-fit-view').click();
                r.camera.updateMatrixWorld(true);
                const zoom = r.camera.zoom;
                const extent = Math.max(...r.boxCorners(r.structureBounds()).map(corner => {
                    const p = corner.project(r.camera);
                    return Math.max(Math.abs(p.x), Math.abs(p.y));
                }));
                r.setProjectionMode('orthographic');
                r.camera.position.set(30, 10, 0);
                document.getElementById('btn-fit-view').click();
                r.camera.updateMatrixWorld(true);
                const old = r.projectWorldToClient(r.getAtomPosition(0));
                r.setDisplayOptions({translationMode:'cartesian', translation:[0,0,2]});
                r.scene.updateMatrixWorld(true);
                const shifted = r.projectWorldToClient(r.toVisualAtomPosition(r.getAtomPosition(1)));
                const box = p => [...selection.boxSelect(
                    {left:p.x-2, right:p.x+2, top:p.y-2, bottom:p.y+2}, r.atomMeshes, r.camera
                )].sort();
                const event = {clientX:shifted.x, clientY:shifted.y};
                return {zoom, extent, old:box(old), shifted:box(shifted),
                    ray:selection.pick(event, r.atomMeshes),
                    fallback:selection.nearestProjectedAtom(event, r.atomMeshes),
                    positions:state.atoms.positions};
            }""")
            assert result["zoom"] == pytest.approx(3.0)
            assert result["extent"] < 1
            assert result["old"] == []
            assert result["shifted"] == [0, 1]
            assert result["ray"] == 1
            assert result["fallback"] in (0, 1)
            assert result["positions"] == positions
            browser.close()
    finally:
        editor.close()


def test_exact_selection_rotation_panel_commits_and_undoes_backend_coordinates():
    # Unequal masses distinguish the geometric centroid from physical COM.
    atoms = Atoms(
        "HHeLi",
        positions=[
            [1.0, 0.0, 0.0],
            [3.0, 0.0, 0.0],
            [0.0, 5.0, 0.0],
        ],
        cell=[10.0, 10.0, 10.0],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(0);
                app.addSelectionReference(1);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")

            _expand_inspector(page)
            _select_structure_section(page, "transform")
            page.select_option("#rotate-pivot", "selection")
            page.select_option("#selection-rotate-axis", "Z")
            page.fill("#selection-rotate-angle", "90")
            page.click("#btn-rotate-selection-exact")
            page.wait_for_function("""() => {
                const positions = window.__ASE_APP__.state.atoms.positions;
                return Math.abs(positions[0][0] - 2) < 1e-6
                    && Math.abs(positions[0][1] + 1) < 1e-6
                    && Math.abs(positions[1][0] - 2) < 1e-6
                    && Math.abs(positions[1][1] - 1) < 1e-6;
            }""")
            rotated = page.evaluate("window.__ASE_APP__.state.atoms.positions")
            assert np.asarray(rotated) == pytest.approx(
                np.asarray([[2.0, -1.0, 0.0], [2.0, 1.0, 0.0], [0.0, 5.0, 0.0]]),
                abs=1e-6,
            )

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Control+z")
            page.wait_for_function("""() => {
                const positions = window.__ASE_APP__.state.atoms.positions;
                return Math.abs(positions[0][0] - 1) < 1e-6
                    && Math.abs(positions[0][1]) < 1e-6
                    && Math.abs(positions[1][0] - 3) < 1e-6
                    && Math.abs(positions[1][1]) < 1e-6;
            }""")

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(0);
                app.addSelectionReference(1);
                app.addSelectionReference(2);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.select_option("#rotate-pivot", "active")
            pivot = page.evaluate(
                "window.__ASE_APP__.rotationPivotPosition([0, 1, 2]).toArray()"
            )
            assert pivot == pytest.approx([0.0, 5.0, 0.0])

            page.fill("#selection-rotate-angle", "90")
            page.click("#btn-rotate-selection-exact")
            page.wait_for_function("""() => {
                const positions = window.__ASE_APP__.state.atoms.positions;
                return Math.abs(positions[0][0] - 5) < 1e-6
                    && Math.abs(positions[0][1] - 6) < 1e-6
                    && Math.abs(positions[1][0] - 5) < 1e-6
                    && Math.abs(positions[1][1] - 8) < 1e-6
                    && Math.abs(positions[2][0]) < 1e-6
                    && Math.abs(positions[2][1] - 5) < 1e-6;
            }""")
            browser.close()
    finally:
        editor.close()


def test_rdf_drawer_controls_and_selected_active_bond_pairs():
    atoms = Atoms(
        "COCOC",
        positions=[
            [0.0, 0.0, 0.0],
            [1.2, 0.0, 0.0],
            [0.0, 1.2, 0.0],
            [1.2, 1.2, 0.0],
            [0.0, 2.4, 0.0],
        ],
        pbc=False,
    )
    set_atom_labels(atoms, ["C_site", "O_site", "C_site", "O_site", "C_site"])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            try:
                page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
                page.wait_for_function(
                    "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 5"
                )
                _expand_inspector(page)
                open_editor_route(page, 'rdf')
                assert page.locator('#workbench-tools [data-tool-group]:not([hidden]) button').evaluate_all('(buttons) => buttons.map(button => button.getAttribute("aria-label"))') == [
                    'Measure', 'Distributions', 'Local crystallinity', 'Energy graph', 'Displacements',
                    'Forces', 'Volumetric data', 'Registry'
                ]
                open_editor_route(page, 'export')
                assert page.locator('#workbench-tools [data-tool-group]:not([hidden]) button').evaluate_all('(buttons) => buttons.map(button => button.getAttribute("aria-label"))') == [
                    'Renderer', 'Image', 'Video', 'Interactive HTML', 'Geometry'
                ]
                open_editor_route(page, 'appearance')
                label_font, apply_font = page.evaluate("""() => [
                    getComputedStyle(document.getElementById('selected-atom-label')).fontSize,
                    getComputedStyle(document.getElementById('selected-atom-material')).fontSize
                ]""")
                assert apply_font == label_font
                open_editor_route(page, 'scientific-tools')
                page.select_option("#calc-cutoff-mode", "absolute")
                page.fill("#calc-cutoff-distance", "1.35")
                page.locator("#calc-cutoff-distance").dispatch_event("change")
                page.wait_for_function("""() => {
                    const details = window.__ASE_APP__.state.atoms.metadata.calculator_details;
                    return details.cutoff_mode === 'absolute'
                        && Math.abs(details.cutoff_distance - 1.35) < 1e-9;
                }""")
                assert page.locator("#calc-cutoff-distance-row").is_visible()
                assert not page.locator("#calc-cutoff-scale-row").is_visible()
                initial = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        const manualPairs = [[0, 1], [0, 2], [2, 3], [2, 4]];
                        app.state.display.showBonds = true;
                        app.state.display.bondMode = 'manual';
                        app.state.display.manualBondPairs = manualPairs;
                        app.renderer.setDisplayOptions({
                            showBonds: true,
                            bondMode: 'manual',
                            manualBondPairs: manualPairs
                        });
                        app.clearAtomSelection();
                        app.addSelectionReference(0);
                        app.addSelectionReference(1);
                        app.updateSelectionVisuals();
                        document.getElementById('rdf-pair-mode').value = 'selected';
                        document.getElementById('rdf-cutoff').value = '3.0';
                        document.getElementById('rdf-bins').value = '32';
                        await app.calculateRdf();
                        return {
                            pairMode: app.state.rdfResult.pair_mode,
                            partial: Object.keys(app.state.rdfResult.partial),
                            selectedPairs: app.selectedActiveRdfPairs()
                        };
                    }"""
                )
                assert initial == {
                    "pairMode": "selected",
                    "partial": ["C_site|O_site"],
                    "selectedPairs": [["C_site", "O_site"]],
                }
                page.wait_for_selector("#rdf-plot .plotly", state="attached")
                drawer = page.locator("#analysis-drawer")
                assert drawer.evaluate("element => getComputedStyle(element).pointerEvents") == "auto"
                for button_id in ("btn-analysis-export", "btn-analysis-drawer-close"):
                    assert page.evaluate(
                        """buttonId => {
                            const button = document.getElementById(buttonId);
                            const rect = button.getBoundingClientRect();
                            return document.elementFromPoint(
                                rect.left + rect.width / 2,
                                rect.top + rect.height / 2
                            )?.closest('button')?.id || '';
                        }""",
                        button_id,
                    ) == button_id

                with page.expect_download(timeout=15_000) as download_info:
                    page.click("#btn-analysis-export")
                assert download_info.value.suggested_filename == "v_ase_rdf.csv"
                assert Path(download_info.value.path()).read_text(
                    encoding="utf-8"
                ).splitlines()[0] == (
                    "r_angstrom,total_pair_probability_per_angstrom,C_site|O_site"
                )

                page.click("#btn-analysis-drawer-close")
                page.wait_for_function(
                    "document.getElementById('analysis-drawer').classList.contains('hidden')"
                )
                assert page.evaluate("window.__ASE_APP__.state.activeAnalysisPlot") is None
                closed_token = page.evaluate("window.__ASE_APP__.state.rdfRequestToken")
                page.evaluate(
                    """() => {
                        const app = window.__ASE_APP__;
                        app.clearAtomSelection();
                        app.addSelectionReference(0);
                        app.addSelectionReference(2);
                        app.updateSelectionVisuals();
                    }"""
                )
                page.wait_for_timeout(250)
                assert page.evaluate("window.__ASE_APP__.state.rdfRequestToken") == closed_token
                assert drawer.evaluate("element => element.classList.contains('hidden')")

                reopened = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        await app.calculateRdf();
                        return Object.keys(app.state.rdfResult.partial);
                    }"""
                )
                assert reopened == ["C_site|C_site"]
                page.evaluate(
                    """() => {
                        const app = window.__ASE_APP__;
                        app.clearAtomSelection();
                        app.addSelectionReference(0);
                        app.addSelectionReference(1);
                        app.updateSelectionVisuals();
                    }"""
                )
                page.wait_for_function(
                    """() => {
                        const result = window.__ASE_APP__.state.rdfResult;
                        return result?.pair_mode === 'selected'
                            && JSON.stringify(Object.keys(result.partial))
                                === JSON.stringify(['C_site|O_site']);
                    }"""
                )
                token_before = page.evaluate("window.__ASE_APP__.state.rdfRequestToken")
                page.evaluate(
                    """() => {
                        const app = window.__ASE_APP__;
                        app.clearAtomSelection();
                        app.addSelectionReference(2);
                        app.addSelectionReference(3);
                        app.updateSelectionVisuals();
                    }"""
                )
                page.wait_for_timeout(350)
                assert page.evaluate("window.__ASE_APP__.state.rdfRequestToken") == token_before
                assert page.evaluate(
                    "Object.keys(window.__ASE_APP__.state.rdfResult.partial)"
                ) == ["C_site|O_site"]

                page.evaluate(
                    """() => {
                        const app = window.__ASE_APP__;
                        app.clearAtomSelection();
                        app.addSelectionReference(1);
                        app.addSelectionReference(3);
                        app.updateSelectionVisuals();
                    }"""
                )
                page.wait_for_function(
                    """() => {
                        const app = window.__ASE_APP__;
                        return app.state.rdfResult?.pair_mode === 'selected'
                            && Object.keys(app.state.rdfResult.partial).length === 0
                            && document.getElementById('rdf-status').dataset.state === 'warning';
                    }"""
                )
                bounded_cache = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        const originalFrameCount = app.loadedFrameCount;
                        const originalFetch = app.api.fetchRdf;
                        const originalCurrentFrame = app.state.atoms.metadata.current_frame;
                        let requests = 0;
                        app.loadedFrameCount = () => 1000;
                        app.api.fetchRdf = async options => {
                            requests += 1;
                            return {
                                frame_index: options.frame_index,
                                bins: options.bins,
                                cutoff: options.cutoff,
                                title: 'Pair-distribution function',
                                analysis_kind: 'pair-distribution',
                                pair_mode: options.pair_mode,
                                warnings: [],
                                r: [0.5],
                                total: [0],
                                partial: {}
                            };
                        };
                        app.clearRdfFrameCache();
                        const options = {
                            cutoff: 3,
                            bins: 5000,
                            pair_mode: 'all',
                            active_pairs: []
                        };
                        try {
                            await app.precomputeRdfTrajectory(options, {showBusy: false});
                            const firstWindow = [...app.state.rdfFrameCache.keys()]
                                .sort((a, b) => a - b);
                            app.state.atoms.metadata.current_frame = 500;
                            await app.precomputeRdfTrajectory(options, {showBusy: false});
                            return {
                                requests,
                                size: app.state.rdfFrameCache.size,
                                complete: app.state.rdfFrameCacheComplete,
                                firstWindow,
                                indices: [...app.state.rdfFrameCache.keys()].sort((a, b) => a - b)
                            };
                        } finally {
                            app.state.atoms.metadata.current_frame = originalCurrentFrame;
                            app.loadedFrameCount = originalFrameCount;
                            app.api.fetchRdf = originalFetch;
                            app.clearRdfFrameCache();
                        }
                    }"""
                )
                assert bounded_cache["requests"] == 82
                assert bounded_cache["size"] == 41
                assert bounded_cache["complete"] is False
                assert bounded_cache["firstWindow"] == [
                    *range(33),
                    *range(992, 1000),
                ]
                assert bounded_cache["indices"] == list(range(492, 533))
            finally:
                browser.close()
    finally:
        editor.close()


def test_active_trajectory_frame_updates_rdf_volume_colors_and_displacements():
    first = Atoms(
        "H3",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [3.0, 0.0, 0.0]],
        cell=[4.0, 4.0, 4.0],
        pbc=False,
    )
    second = first.copy()
    second.positions[:] = [[0.0, 0.0, 0.0], [1.8, 0.0, 0.0], [3.8, 0.0, 0.0]]
    third = first.copy()
    third.positions[:] = [[0.0, 0.0, 0.0], [0.5, 0.0, 0.0], [2.5, 0.0, 0.0]]
    set_atom_labels(first, ["H_left", "H_middle", "H_right"])
    set_atom_labels(second, ["H_left", "H_middle", "H_right"])
    set_atom_labels(third, ["H_left", "H_middle", "H_right"])

    fractional = np.indices((12, 12, 12), dtype=float) / 12.0
    first_values = np.exp(-70.0 * np.sum(
        (fractional - np.array([0.3, 0.5, 0.5])[:, None, None, None]) ** 2,
        axis=0,
    )).astype(np.float32)
    second_values = np.exp(-70.0 * np.sum(
        (fractional - np.array([0.7, 0.5, 0.5])[:, None, None, None]) ** 2,
        axis=0,
    )).astype(np.float32)
    first_field = VolumetricData(
        name="frame 1 density",
        values=first_values,
        cell=first.cell.array,
        pbc=first.pbc,
        quantity="density",
        metadata={"trajectory_frame": 0},
    )
    second_field = VolumetricData(
        name="frame 2 density",
        values=second_values,
        cell=second.cell.array,
        pbc=second.pbc,
        quantity="density",
        metadata={"trajectory_frame": 1},
    )

    port = find_free_port()
    editor = view(
        [first, second, third],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
        volumetric_datasets=[first_field, second_field],
        initial_design_settings={
            "display": {
                "showVolumetric": True,
                "volumetricDatasetId": first_field.dataset_id,
                "volumetricLevel": 0.3,
                "volumetricStepSize": 1,
                "volumetricSmearingSigma": 0,
                "volumetricSmoothingIterations": 0,
            }
        },
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3"
            )
            initial = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                Object.assign(app.state.display, {
                    atomColorScaleEnabled: true,
                    atomColorScaleField: 'position:x',
                    atomColorScaleRangeMode: 'manual',
                    atomColorScaleMin: 0,
                    atomColorScaleMax: 4,
                    atomColorScaleGamma: 1,
                    atomColorScaleScope: 'all',
                    showDisplacements: true,
                    displacementReferenceMode: 'frame',
                    displacementReferenceFrame: 0,
                    displacementMic: false
                });
                document.getElementById('rdf-cutoff').value = '4.0';
                document.getElementById('rdf-bins').value = '40';
                document.getElementById('rdf-pair-mode').value = 'none';
                await app.updateAtomColorScale({quiet: true, refreshCatalog: true});
                await app.updateVolumetricSurface({recordHistory: false});
                await app.calculateRdf();
                return {
                    rdf: [...app.state.rdfResult.total],
                    colors: [...app.renderer.atomColorScaleColors],
                    volume: app.state.volumetricSurfaceSummary.datasetId,
                    rdfCacheSize: app.state.rdfFrameCache.size,
                    rdfCacheComplete: app.state.rdfFrameCacheComplete
                };
            }""")
            assert initial["volume"] == first_field.dataset_id
            assert initial["rdfCacheSize"] == 3
            assert initial["rdfCacheComplete"] is True

            restored = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                await app.refreshVolumetricDataForCurrentFrame();
                // A brief frame visit can invalidate the mesh before its
                // debounced refresh runs. Returning must rebuild that mesh.
                app.state.atoms.metadata.current_frame = 1;
                app.hideStaleVolumetricDataForCurrentFrame();
                if (app.state.volumetricSurfaceSummary !== null) {
                    throw new Error('The stale field was not hidden.');
                }
                app.state.atoms.metadata.current_frame = 0;
                await app.refreshVolumetricDataForCurrentFrame();
                return app.state.volumetricSurfaceSummary?.datasetId || null;
            }""")
            assert restored == first_field.dataset_id

            page.evaluate("window.__ASE_APP__.startPlayback()")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                const plot = document.getElementById('rdf-plot');
                return app.state.atoms.metadata.current_frame !== 0
                    && app.state.rdfResult?.frame_index === app.state.atoms.metadata.current_frame
                    && Array.isArray(plot?.data)
                    && plot.data.length > 0;
            }""", timeout=20_000)
            assert page.locator("#rdf-plot .plotly").count() == 1
            page.evaluate("window.__ASE_APP__.stopPlayback()")

            page.evaluate("window.__ASE_APP__.loadFrame(1)")
            page.wait_for_function(
                """expected => {
                    const app = window.__ASE_APP__;
                    return app.state.atoms.metadata.current_frame === 1
                        && app.state.rdfResult?.frame_index === 1
                        && app.state.volumetricSurfaceSummary?.datasetId === expected
                        && app.state.displacementStats?.current_frame === 1;
                }""",
                arg=second_field.dataset_id,
                timeout=20_000,
            )
            updated = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    rdf: [...app.state.rdfResult.total],
                    colors: [...app.renderer.atomColorScaleColors],
                    volume: app.state.volumetricSurfaceSummary.datasetId,
                    displacementFrame: app.state.displacementStats.current_frame,
                    displacementMax: app.state.displacementStats.stats.max,
                    analysis: app.aiDescribe({includePositions: false}).analysis
                };
            }""")
            assert updated["rdf"] != initial["rdf"]
            assert updated["colors"] != initial["colors"]
            assert updated["volume"] == second_field.dataset_id
            assert updated["displacementFrame"] == 1
            assert updated["displacementMax"] == pytest.approx(0.8)
            assert updated["analysis"]["displacement"]["currentFrame"] == 1
            assert updated["analysis"]["frameSynchronization"] == {
                "displayedFrame": 1,
                "rdfFrame": 1,
                "atomColorScaleFrame": 1,
                "forceVectorFrame": None,
                "displacementFrame": 1,
                "volumetricSurfaceFrame": 1,
                "volumetricSurfaceDatasetId": second_field.dataset_id,
            }

            page.evaluate("window.__ASE_APP__.loadFrame(2)")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.metadata.current_frame === 2
                    && app.state.rdfResult?.frame_index === 2
                    && app.state.volumetricSurfaceSummary === null
                    && app.renderer.volumetricSurfaces.length === 0
                    && app.state.displacementStats?.current_frame === 2;
            }""", timeout=20_000)
            missing = page.evaluate(
                "window.__ASE_APP__.aiDescribe({includePositions: false}).analysis"
            )
            assert missing["frameSynchronization"]["displayedFrame"] == 2
            assert missing["frameSynchronization"]["rdfFrame"] == 2
            assert missing["frameSynchronization"]["displacementFrame"] == 2
            assert missing["frameSynchronization"]["volumetricSurfaceDatasetId"] is None
            assert missing["volumetricSurface"] is None
            browser.close()
    finally:
        editor.close()


def test_pdf_stays_open_for_g_move_and_relaxation_movie_frames():
    atoms = Atoms(
        "H3",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [3.2, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=False,
    )
    set_atom_labels(atoms, ["H_left", "H_middle", "H_right"])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3"
            )
            initial = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                document.getElementById('rdf-cutoff').value = '5.0';
                document.getElementById('rdf-bins').value = '80';
                document.getElementById('rdf-pair-mode').value = 'none';
                await app.calculateRdf();
                app.state.selected = new Set([1]);
                app.updateSelectionVisuals();
                return [...app.state.rdfResult.total];
            }""")

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.enterTransformMode('MOVE');
                app.transform.setAxis('X', app.renderer.camera);
                app.transform.buffer = '0.65';
                app.applyTransformPreview();
            }""")
            page.wait_for_function(
                """initial => {
                    const app = window.__ASE_APP__;
                    return app.transform.mode === 'MOVE'
                        && app.state.rdfResult?.total?.some(
                            (value, index) => Math.abs(value - initial[index]) > 1e-12
                        )
                        && !document.getElementById('analysis-drawer').classList.contains('hidden');
                }""",
                arg=initial,
                timeout=20_000,
            )
            page.evaluate("window.__ASE_APP__.commitTransform()")
            page.wait_for_function(
                """() => window.__ASE_APP__.transform.mode === 'IDLE'
                    && window.__ASE_APP__.state.activeAnalysisPlot === 'rdf'
                    && !document.getElementById('analysis-drawer').classList.contains('hidden')""",
                timeout=20_000,
            )

            page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const start = app.currentPositionsFromScene();
                app.startRelaxTrajectory();
                app.appendRelaxFrame([
                    [...start[0]],
                    [start[1][0] + 0.55, start[1][1], start[1][2]],
                    [...start[2]]
                ]);
                app.state.relaxTrajectory.finished = true;
                await app.loadRelaxFrame(1);
            }""")
            page.wait_for_function(
                """() => {
                    const result = window.__ASE_APP__.state.rdfResult;
                    return result?.display_source === 'relax'
                        && result?.display_frame_index === 1
                        && result?.display_frame_count === 2;
                }""",
                timeout=20_000,
            )
            relaxation = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    source: app.state.rdfResult?.display_source,
                    frame: app.state.rdfResult?.display_frame_index,
                    count: app.state.rdfResult?.display_frame_count,
                    curve: [...(app.state.rdfResult?.total || [])],
                    visible: !document.getElementById('analysis-drawer').classList.contains('hidden')
                };
            }""")
            assert relaxation["source"] == "relax"
            assert relaxation["frame"] == 1
            assert relaxation["count"] == 2
            assert relaxation["visible"] is True

            page.evaluate("window.__ASE_APP__.loadRelaxFrame(0)")
            page.wait_for_function(
                """curve => {
                    const result = window.__ASE_APP__.state.rdfResult;
                    return result?.display_source === 'relax'
                        && result?.display_frame_index === 0
                        && result.total.some(
                            (value, index) => Math.abs(value - curve[index]) > 1e-12
                        )
                        && !document.getElementById('analysis-drawer').classList.contains('hidden');
                }""",
                arg=relaxation["curve"],
                timeout=20_000,
            )
            browser.close()
    finally:
        editor.close()


def test_volumetric_isosurface_rdf_drawer_csv_and_supercell_roundtrip(
    tmp_path,
    monkeypatch,
):
    coordinates = np.linspace(1.0, 7.0, 3)
    positions = np.asarray(
        [
            [x, y, z]
            for x in coordinates
            for y in coordinates
            for z in coordinates
        ],
        dtype=float,
    )
    symbols = ["C" if index % 2 == 0 else "O" for index in range(len(positions))]
    atoms = Atoms(symbols, positions=positions, cell=[9.0, 9.0, 9.0], pbc=True)
    set_atom_labels(
        atoms,
        ["C_bulk" if symbol == "C" else "O_bulk" for symbol in symbols],
    )

    shape = (24, 24, 24)
    axes = [np.arange(size, dtype=float) / size for size in shape]
    fractional = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    values = np.zeros(shape, dtype=float)
    for scaled_position, symbol in zip(
        atoms.get_scaled_positions(wrap=True),
        symbols,
    ):
        delta = fractional - scaled_position
        delta -= np.rint(delta)
        cartesian = delta * 9.0
        radius_squared = np.einsum("...i,...i->...", cartesian, cartesian)
        values += (1.0 if symbol == "C" else -1.0) * np.exp(
            -radius_squared / (2.0 * 0.55**2)
        )
    cube_path = tmp_path / "signed-density.cube"
    write(cube_path, atoms, data=values, format="cube")

    monkeypatch.chdir(tmp_path)
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            try:
                page.goto(
                    f"http://127.0.0.1:{port}/?session_id={editor.session_id}"
                )
                page.wait_for_function(
                    "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 27"
                )
                pre_load_revision = page.evaluate(
                    """async () => {
                        await window.__ASE_APP__.flushCollaborationEvents();
                        const state = await window.v_aseAI.describe({
                            includePositions: false
                        });
                        return state.collaboration.revision;
                    }"""
                )
                loaded = page.evaluate(
                    """async path => {
                        await window.v_aseAI.apply({
                            operation: {name: 'load-volumetric', path, precision: 'float64'}
                        });
                        return await window.v_aseAI.describe({
                            includePositions: false
                        });
                    }""",
                    cube_path.name,
                )
                datasets = loaded["analysis"]["volumetricDatasets"]
                assert len(datasets) == 1
                assert datasets[0]["shape"] == list(shape)
                assert datasets[0]["precision"] == "float64"
                assert datasets[0]["memory_bytes"] == int(values.size * 8)
                assert len(datasets[0]["histogram"]["counts"]) == 256
                assert len(datasets[0]["histogram"]["edges"]) == 257
                assert sum(datasets[0]["histogram"]["counts"]) == values.size
                assert len(datasets[0]["absolute_histogram"]["counts"]) == 256
                assert sum(datasets[0]["absolute_histogram"]["counts"]) == values.size
                # The Style entry mounts the existing dataset controls, not a copy.
                open_editor_route(page, 'isosurfaces')
                assert page.locator('#volume-level').is_visible()
                assert page.locator('#workbench-tabs [data-workbench="style"]').get_attribute('aria-selected') == 'true'
                assert page.locator('#volume-level').count() == 1
                source_descriptor = datasets[0]
                dataset_id = datasets[0]["id"]
                collaboration_events = page.evaluate(
                    """async ({sessionId, after}) => {
                        const response = await fetch(
                            `/api/ai/events/${encodeURIComponent(sessionId)}`
                            + `?after=${after}&timeout=0`
                        );
                        return await response.json();
                    }""",
                    {
                        "sessionId": editor.session_id,
                        "after": pre_load_revision,
                    },
                )
                agent_events = [
                    event
                    for event in collaboration_events["events"]
                    if event["source"] == "agent"
                ]
                assert agent_events
                assert any(
                    "analysis" in event["categories"]
                    for event in agent_events
                )
                assert all(
                    "trajectory.frames" not in event["changed_paths"]
                    for event in agent_events
                )
                page.wait_for_function(
                    """() => Number(
                        window.__ASE_APP__.renderer.domElement.dataset
                            .volumetricSurfaceCount || 0
                    ) >= 2"""
                )
                assert page.locator("#chk-volume-visible").is_checked()
                assert (
                    page.locator('label[for="volume-opacity"]').inner_text()
                    == "Isosurface opacity"
                )

                active_pairs = page.evaluate(
                    """() => {
                        const app = window.__ASE_APP__;
                        const cc = app.labelPairKey('C_bulk', 'C_bulk');
                        const co = app.labelPairKey('C_bulk', 'O_bulk');
                        const oo = app.labelPairKey('O_bulk', 'O_bulk');
                        app.state.display.bondMode = 'pairwise';
                        app.state.display.pairwiseBondRanges = {
                            [cc]: {enabled: false, min: 0, max: 0},
                            [co]: {enabled: true, min: 0, max: 2.4},
                            [oo]: {enabled: false, min: 0, max: 0}
                        };
                        app.state.display.pairwiseBondCutoffs = {
                            [cc]: 0,
                            [co]: 2.4,
                            [oo]: 0
                        };
                        return app.activeRdfPairs();
                    }"""
                )
                assert active_pairs == [["C_bulk", "O_bulk"]]

                analyzed = page.evaluate(
                    """async ({datasetId, level}) => {
                        // Showing an isosurface must restore the renderer flag
                        // even when it was hidden before the semantic command.
                        await window.v_aseAI.apply({display:{showVolumetric:false}});
                        await window.v_aseAI.apply({
                            display: {
                                supercell: [2, 1, 1],
                                translationMode: 'fractional',
                                translation: [0.125, 0, 0]
                            },
                            operation: {
                                name: 'show-volumetric',
                                datasetId,
                                level,
                                surfaceMode: 'signed',
                                stepSize: 1,
                                smearingSigma: 0.45,
                                smoothingIterations: 7,
                                opacity: 0.65
                            }
                        });
                        await window.v_aseAI.apply({
                            operation: {
                                name: 'calculate-rdf',
                                cutoff: 4.0,
                                bins: 64,
                                pairMode: 'all'
                            }
                        });
                        return await window.v_aseAI.describe({
                            includePositions: false
                        });
                    }""",
                    {
                        "datasetId": dataset_id,
                        "level": float(np.max(np.abs(values)) * 0.35),
                    },
                )
                assert page.evaluate('window.__ASE_APP__.renderer.volumetricGroup.visible')
                assert page.evaluate('window.__ASE_APP__.aiSceneReadiness().ready')
                assert analyzed["analysis"]["rdf"]["bins"] == 64
                assert analyzed["analysis"]["volumetricDatasets"][0] == source_descriptor
                surface_summary = analyzed["analysis"]["volumetricSurface"]
                assert surface_summary["datasetId"] == dataset_id
                assert surface_summary["surfaceMode"] == "signed"
                assert surface_summary["surfaceCount"] == 2
                assert surface_summary["triangleCount"] > 0
                assert surface_summary["smearingSigma"] == pytest.approx(0.45)
                assert surface_summary["smoothingIterations"] == 7
                assert surface_summary["displayMinimum"] < 0
                assert surface_summary["displayMaximum"] > 0
                assert not surface_summary["partialSignedSurface"]
                assert sorted(surface_summary["renderedLevels"])[0] < 0
                assert sorted(surface_summary["renderedLevels"])[1] > 0
                refinement_state = page.evaluate(
                    """() => ({
                        smearing: window.__ASE_APP__.state.display.volumetricSmearingSigma,
                        smoothing: window.__ASE_APP__.state.display.volumetricSmoothingIterations,
                        smearingInput: document.getElementById('volume-smearing').value,
                        smoothingInput: document.getElementById('volume-smoothing').value,
                        status: document.getElementById('volume-status').textContent
                    })"""
                )
                assert refinement_state["smearing"] == pytest.approx(0.45)
                assert refinement_state["smoothing"] == 7
                assert refinement_state["smearingInput"] == "0.45"
                assert refinement_state["smoothingInput"] == "7"
                assert "σ 0.45 voxel" in refinement_state["status"]
                assert "7 smoothing passes" in refinement_state["status"]
                validation_errors = page.evaluate(
                    """async datasetId => {
                        const invalid = [
                            {name: 'show-volumetric', datasetId, level: 0.1,
                                surfaceMode: 'invalid'},
                            {name: 'show-volumetric', datasetId, level: 0.1,
                                smearingSigma: 8.1},
                            {name: 'show-volumetric', datasetId, level: 0.1,
                                smoothingIterations: 1.5},
                            {name: 'show-volumetric', datasetId, level: 0,
                                surfaceMode: 'signed'}
                        ];
                        const messages = [];
                        for (const operation of invalid) {
                            try {
                                await window.v_aseAI.apply({operation});
                                messages.push(null);
                            } catch (error) {
                                messages.push(error.message);
                            }
                        }
                        return messages;
                    }""",
                    dataset_id,
                )
                assert all(validation_errors)
                assert "surfaceMode" in validation_errors[0]
                assert "smearingSigma" in validation_errors[1]
                assert "smoothingIterations" in validation_errors[2]
                assert "non-zero" in validation_errors[3]
                assert analyzed["analysis"]["rdf"]["uniqueMicCutoff"] == pytest.approx(
                    4.5
                )
                assert analyzed["analysis"]["rdf"]["periodicImageSpan"] == [3, 3, 3]
                assert set(analyzed["analysis"]["rdf"]["partialCurves"]) == {
                    "C_bulk|C_bulk",
                    "C_bulk|O_bulk",
                    "O_bulk|O_bulk",
                }
                page.wait_for_function(
                    """() => Number(
                        window.__ASE_APP__.renderer.domElement.dataset
                            .volumetricSurfaceCount || 0
                    ) >= 2"""
                )
                page.wait_for_selector("#rdf-plot .plotly", state="attached")
                assert page.locator("#rdf-plot .scatterlayer path").count() >= 2
                assert not page.locator("#analysis-drawer").evaluate(
                    "element => element.classList.contains('hidden')"
                )
                assert page.locator("#rdf-plot .shapelayer path").count() >= 1
                assert "bulk limit" in (
                    page.locator("#rdf-plot .annotation-text").text_content() or ""
                )

                opacity_state = page.evaluate(
                    """() => {
                        const input = document.getElementById('volume-opacity');
                        input.value = '0.31';
                        input.dispatchEvent(new Event('input', {bubbles: true}));
                        const app = window.__ASE_APP__;
                        return {
                            readout: document.getElementById(
                                'volume-opacity-value'
                            ).textContent,
                            state: app.state.display.volumetricOpacity,
                            materials: app.renderer.volumetricSurfaces.map(
                                surface => ({
                                    opacity: surface.material.opacity,
                                    transparent: surface.material.transparent,
                                    depthWrite: surface.material.depthWrite
                                })
                            )
                        };
                    }"""
                )
                assert opacity_state["readout"] == "0.31"
                assert opacity_state["state"] == pytest.approx(0.31)
                assert opacity_state["materials"]
                assert all(
                    material["opacity"] == pytest.approx(0.31)
                    and material["transparent"] is True
                    and material["depthWrite"] is False
                    for material in opacity_state["materials"]
                )

                volumetric_visibility = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        const before = {
                            count: app.renderer.volumetricSurfaces.length,
                            visible: app.renderer.volumetricGroup.visible
                        };
                        await window.v_aseAI.apply({display: {showVolumetric: false}});
                        const hidden = {
                            count: app.renderer.volumetricSurfaces.length,
                            visible: app.renderer.volumetricGroup.visible,
                            state: app.state.display.showVolumetric
                        };
                        await window.v_aseAI.apply({display: {showVolumetric: true}});
                        return {
                            before,
                            hidden,
                            restored: {
                                count: app.renderer.volumetricSurfaces.length,
                                visible: app.renderer.volumetricGroup.visible,
                                state: app.state.display.showVolumetric
                            }
                        };
                    }"""
                )
                assert volumetric_visibility["before"]["count"] > 0
                assert volumetric_visibility["before"]["visible"] is True
                assert volumetric_visibility["hidden"]["count"] > 0
                assert volumetric_visibility["hidden"]["visible"] is False
                assert volumetric_visibility["hidden"]["state"] is False
                assert volumetric_visibility["restored"]["count"] > 0
                assert volumetric_visibility["restored"]["visible"] is True
                assert volumetric_visibility["restored"]["state"] is True

                planar_state = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        const first = app.createVolumetricPlane();
                        await app.renderAllVolumetricPlanes();
                        const firstOffset = first.offsetAngstrom;
                        app.setVolumetricPlaneSelection([first.id]);
                        app.enterVolumetricPlaneTransformMode('MOVE');
                        app.transform.buffer = '1';
                        app.applyVolumetricPlaneTransformPreview();
                        app.commitVolumetricPlaneTransform();
                        await app.renderAllVolumetricPlanes();
                        const movedOffset = first.offsetAngstrom;

                        app.enterVolumetricPlaneTransformMode('ROTATE');
                        app.transform.setAxis('X', app.renderer.camera);
                        app.transform.buffer = '90';
                        app.applyVolumetricPlaneTransformPreview();
                        app.commitVolumetricPlaneTransform();
                        await app.renderAllVolumetricPlanes();

                        const second = app.createVolumetricPlane();
                        second.hkl = [1, 0, 0];
                        const metrics = app.volumetricPlaneMetrics(second);
                        second.offsetAngstrom = (metrics.minimum + metrics.maximum) * 0.5;
                        app.setVolumetricPlaneSelection([first.id, second.id]);
                        await app.renderAllVolumetricPlanes();

                        app.state.display.supercell = [2, 1, 1];
                        await app.renderAllVolumetricPlanes();
                        const repeated = app.renderer.volumetricPlanes.get(first.id);
                        const positions = repeated.geometry.attributes.position.array;
                        let maximumX = -Infinity;
                        for (let index = 0; index < positions.length; index += 3) {
                            maximumX = Math.max(maximumX, positions[index]);
                        }
                        const renderedStatus = document.getElementById(
                            'volume-plane-status'
                        ).textContent;
                        app.setVolumetricPlaneSelection([first.id]);
                        let targetedRequestCount = 0;
                        const fetchPlane = app.api.fetchVolumetricPlane.bind(app.api);
                        app.api.fetchVolumetricPlane = async options => {
                            targetedRequestCount += 1;
                            return await fetchPlane(options);
                        };
                        await app.renderAllVolumetricPlanes({planeIds: [first.id]});
                        app.api.fetchVolumetricPlane = fetchPlane;
                        app.setVolumetricPlaneSelection([first.id, second.id]);
                        first.autoRange = true;
                        second.autoRange = false;
                        second.vmin = 1;
                        second.vmax = 0;
                        app.renderVolumetricPlaneControls();
                        document.getElementById('volume-plane-vmin').value = '';
                        document.getElementById('volume-plane-vmax').value = '';
                        document.getElementById('volume-plane-vmin').dispatchEvent(
                            new Event('change', {bubbles: true})
                        );
                        const atomicRangePreserved = first.autoRange === true;
                        second.autoRange = true;
                        second.vmin = null;
                        second.vmax = null;
                        const result = {
                            count: app.renderer.volumetricPlanes.size,
                            firstOffset,
                            movedOffset,
                            rotatedHkl: [...first.hkl],
                            selected: [...app.state.selectedVolumetricPlanes],
                            hPlaceholder: document.getElementById('volume-plane-h').placeholder,
                            atomicRangePreserved,
                            targetedRequestCount,
                            maximumX,
                            status: renderedStatus,
                            canvasWidth: document.getElementById('volume-histogram').width,
                            canvasHeight: document.getElementById('volume-histogram').height
                        };
                        app.state.display.supercell = [1, 1, 1];
                        await app.renderAllVolumetricPlanes();
                        app.flushVisualHistoryCommit();
                        app.resetHistoryTimeline();
                        return result;
                    }"""
                )
                assert planar_state["count"] == 2
                assert planar_state["movedOffset"] == pytest.approx(
                    planar_state["firstOffset"] + 1.0,
                    abs=1e-5,
                )
                assert planar_state["rotatedHkl"] == pytest.approx([0, -1, 0], abs=1e-6)
                assert len(planar_state["selected"]) == 2
                assert planar_state["hPlaceholder"] == "Mixed"
                assert planar_state["atomicRangePreserved"] is True
                assert planar_state["targetedRequestCount"] == 1
                assert planar_state["maximumX"] == pytest.approx(18.0, abs=1e-4)
                assert "trilinear interpolation" in planar_state["status"]
                assert planar_state["canvasWidth"] > 0
                assert planar_state["canvasHeight"] > 0

                semantic_plane = page.evaluate(
                    """async datasetId => {
                        const before = await window.v_aseAI.describe({
                            includePositions: false
                        });
                        const existing = new Set(
                            before.analysis.volumetricPlanes.map(plane => plane.id)
                        );
                        const added = await window.v_aseAI.apply({
                            operation: {
                                name: 'add-volumetric-plane',
                                datasetId,
                                planeName: 'Agent plane',
                                hkl: [0, 0, 1],
                                resolution: 128,
                                colormap: 'viridis',
                                opacity: 0.74
                            }
                        });
                        const plane = added.analysis.volumetricPlanes.find(
                            candidate => !existing.has(candidate.id)
                        );
                        await window.v_aseAI.apply({
                            operation: {
                                name: 'update-volumetric-planes',
                                planeIds: [plane.id],
                                colormap: 'plasma',
                                reverse: true,
                                autoRange: false,
                                vmin: -0.5,
                                vmax: 0.5,
                                opacity: 0.62
                            }
                        });
                        const updated = (await window.v_aseAI.describe({
                            includePositions: false
                        })).analysis.volumetricPlanes.find(
                            candidate => candidate.id === plane.id
                        );
                        window.__ASE_APP__.renderer.domElement.focus();
                        return {id: plane.id, initialOffset: updated.offsetAngstrom,
                            updated};
                    }""",
                    dataset_id,
                )
                assert semantic_plane["updated"]["colormap"] == "plasma"
                assert semantic_plane["updated"]["reverse"] is True
                assert semantic_plane["updated"]["autoRange"] is False
                assert semantic_plane["updated"]["vmin"] == pytest.approx(-0.5)
                assert semantic_plane["updated"]["vmax"] == pytest.approx(0.5)
                assert semantic_plane["updated"]["opacity"] == pytest.approx(0.62)

                page.evaluate(
                    """async id => {
                        const app = window.__ASE_APP__;
                        app.setVolumetricPlaneSelection([id]);
                        await app.switchRuntimeMode(true);
                        app.setInspectorCollapsed(false);
                        app.setInspectorGroup('analysis');
                        app.setVolumetricToolView('planes');
                    }""",
                    semantic_plane["id"],
                )
                page.fill("#volume-plane-h", "1")
                page.locator("#volume-plane-h").press("Tab")
                page.wait_for_timeout(220)
                requested_offset = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        const metrics = app.volumetricPlaneMetrics(plane);
                        return metrics.minimum + 0.55 * (metrics.maximum - metrics.minimum);
                    }""",
                    semantic_plane["id"],
                )
                page.fill("#volume-plane-offset", str(requested_offset))
                page.locator("#volume-plane-offset").press("Tab")
                page.wait_for_timeout(300)
                view_plane_controls = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        return {
                            vizOnly: app.state.vizOnly,
                            hkl: [...plane.hkl],
                            offset: plane.offsetAngstrom,
                            offsetInput: Number(document.getElementById(
                                'volume-plane-offset'
                            ).value),
                            slider: Number(document.getElementById(
                                'volume-plane-offset-slider'
                            ).value),
                            tool: app.state.volumetricToolView,
                            modeNote: document.getElementById(
                                'volume-plane-mode-note'
                            ).textContent,
                            rendered: app.renderer.volumetricPlanes.has(id)
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert view_plane_controls["vizOnly"] is True
                assert view_plane_controls["hkl"] == pytest.approx([1, 0, 1])
                assert view_plane_controls["offset"] == pytest.approx(
                    requested_offset,
                    abs=1e-5,
                )
                assert view_plane_controls["offsetInput"] == pytest.approx(
                    view_plane_controls["offset"], abs=1e-5
                )
                assert view_plane_controls["slider"] == pytest.approx(
                    view_plane_controls["offset"], abs=1e-5
                )
                assert view_plane_controls["tool"] == "planes"
                assert "G to move" in view_plane_controls["modeNote"]
                assert view_plane_controls["rendered"] is True

                page.evaluate("window.__ASE_APP__.switchRuntimeMode(false)")
                page.fill("#volume-plane-h", "0")
                page.locator("#volume-plane-h").press("Tab")
                page.wait_for_timeout(220)
                page.locator("#app-viewport canvas").focus()

                page.keyboard.press("g")
                page.keyboard.type("0.5")
                live_move = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        return {
                            offset: plane.offsetAngstrom,
                            input: Number(document.getElementById(
                                'volume-plane-offset'
                            ).value),
                            slider: Number(document.getElementById(
                                'volume-plane-offset-slider'
                            ).value)
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert live_move["input"] == pytest.approx(live_move["offset"], abs=1e-5)
                assert live_move["slider"] == pytest.approx(live_move["offset"], abs=1e-5)
                page.keyboard.press("Enter")
                page.wait_for_function(
                    "window.__ASE_APP__.transform.mode === 'IDLE'"
                )
                moved_plane = page.evaluate(
                    """async id => {
                        await new Promise(resolve => setTimeout(resolve, 320));
                        return (await window.v_aseAI.describe({includePositions: false}))
                            .analysis.volumetricPlanes.find(plane => plane.id === id);
                    }""",
                    semantic_plane["id"],
                )
                assert moved_plane["offsetAngstrom"] == pytest.approx(
                    view_plane_controls["offset"] + 0.5,
                    abs=1e-5,
                )

                page.keyboard.press("r")
                page.keyboard.press("x")
                page.keyboard.type("90")
                live_rotation = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        return {
                            hkl: [...plane.hkl],
                            inputs: ['h', 'k', 'l'].map(axis => Number(
                                document.getElementById(`volume-plane-${axis}`).value
                            ))
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert live_rotation["inputs"] == pytest.approx(
                    live_rotation["hkl"], abs=1e-6
                )
                page.keyboard.press("Enter")
                page.wait_for_function(
                    "window.__ASE_APP__.transform.mode === 'IDLE'"
                )
                rotated_plane = page.evaluate(
                    """async id => {
                        await new Promise(resolve => setTimeout(resolve, 320));
                        return (await window.v_aseAI.describe({includePositions: false}))
                            .analysis.volumetricPlanes.find(plane => plane.id === id);
                    }""",
                    semantic_plane["id"],
                )
                assert rotated_plane["hkl"] == pytest.approx([0, -1, 0], abs=1e-6)
                assert rotated_plane["repetitions"] == [1, 1, 1]

                page.locator("#app-viewport canvas").focus()
                page.keyboard.press("r")
                rotation_pivot = page.evaluate(
                    """() => {
                        const pivot = window.__ASE_APP__.state.rotationScreenPivot;
                        return {x: pivot.x, y: pivot.y};
                    }"""
                )
                page.mouse.move(rotation_pivot["x"] + 84, rotation_pivot["y"])
                page.mouse.move(
                    rotation_pivot["x"],
                    rotation_pivot["y"] + 84,
                    steps=6,
                )
                page.wait_for_timeout(80)
                mouse_rotation = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        return {
                            mode: app.transform.mode,
                            hkl: [...plane.hkl],
                            inputs: ['h', 'k', 'l'].map(axis => Number(
                                document.getElementById(`volume-plane-${axis}`).value
                            ))
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert mouse_rotation["mode"] == "ROTATE"
                assert mouse_rotation["hkl"] != pytest.approx([0, -1, 0], abs=1e-5)
                assert mouse_rotation["inputs"] == pytest.approx(
                    mouse_rotation["hkl"], abs=1e-6
                )
                page.keyboard.press("Escape")
                page.wait_for_function(
                    "window.__ASE_APP__.transform.mode === 'IDLE'"
                )
                cancelled_rotation = page.evaluate(
                    """id => {
                        const app = window.__ASE_APP__;
                        const plane = app.volumetricPlanes().find(item => item.id === id);
                        return {
                            hkl: [...plane.hkl],
                            inputs: ['h', 'k', 'l'].map(axis => Number(
                                document.getElementById(`volume-plane-${axis}`).value
                            ))
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert cancelled_rotation["hkl"] == pytest.approx([0, -1, 0], abs=1e-6)
                assert cancelled_rotation["inputs"] == pytest.approx(
                    cancelled_rotation["hkl"], abs=1e-6
                )

                removed_plane = page.evaluate(
                    """async id => {
                        const state = await window.v_aseAI.apply({
                            operation: {
                                name: 'remove-volumetric-planes',
                                planeIds: [id]
                            }
                        });
                        return {
                            exists: state.analysis.volumetricPlanes.some(
                                plane => plane.id === id
                            ),
                            operations: (await window.v_aseAI.capabilities()).operations
                        };
                    }""",
                    semantic_plane["id"],
                )
                assert removed_plane["exists"] is False
                assert {
                    "add-volumetric-plane",
                    "update-volumetric-planes",
                    "remove-volumetric-planes",
                }.issubset(removed_plane["operations"])

                csv_result = page.evaluate(
                    """async () => await window.v_aseAI.export({
                        format: 'rdf-csv',
                        cutoff: 4.0,
                        bins: 64,
                        pairMode: 'all'
                    })"""
                )
                assert csv_result["mimeType"] == "text/csv"
                encoded = csv_result["dataUrl"].split(",", 1)[1]
                csv_lines = base64.b64decode(encoded).decode("utf-8").splitlines()
                assert len(csv_lines) == 65
                assert csv_lines[0].split(",") == [
                    "r_angstrom",
                    "total_g_r",
                    "C_bulk|C_bulk",
                    "C_bulk|O_bulk",
                    "O_bulk|O_bulk",
                ]

                stale_result = page.evaluate(
                    """async () => {
                        const app = window.__ASE_APP__;
                        const previousFetch = app.api.fetchRdf;
                        const result = structuredClone(app.state.rdfResult);
                        let resolveFetch = null;
                        app.api.fetchRdf = () => new Promise(resolve => {
                            resolveFetch = resolve;
                        });
                        try {
                            const pending = app.aiApplyOperation({
                                name: 'calculate-rdf',
                                cutoff: 4.0,
                                bins: 64,
                                pairMode: 'all'
                            }).then(
                                () => ({ok: true, message: ''}),
                                error => ({ok: false, message: error.message})
                            );
                            while (!resolveFetch) {
                                await new Promise(resolve => setTimeout(resolve, 0));
                            }
                            app.invalidateRdfResult(
                                'The trajectory frame changed during RDF analysis.'
                            );
                            resolveFetch(result);
                            return await pending;
                        } finally {
                            app.api.fetchRdf = previousFetch;
                        }
                    }"""
                )
                assert stale_result["ok"] is False
                assert "changed while RDF was being calculated" in stale_result["message"]
                assert page.locator("#btn-analysis-export").is_disabled()

                repeated = page.evaluate(
                    """async () => {
                        await window.v_aseAI.apply({
                            operation: {
                                name: 'set-supercell',
                                reps: [2, 1, 1]
                            }
                        });
                        return await window.v_aseAI.describe({
                            includePositions: false
                        });
                    }"""
                )
                assert repeated["atomCount"] == 54
                assert repeated["analysis"]["volumetricDatasets"][0]["shape"] == [
                    48,
                    24,
                    24,
                ]
                assert repeated["analysis"]["rdf"] is None
                assert page.locator("#btn-analysis-export").is_disabled()
                assert page.locator("#analysis-drawer").evaluate(
                    "element => element.classList.contains('hidden')"
                )
                assert (
                    page.locator("#rdf-status .analysis-status-title").inner_text()
                    == "RDF needs recalculation"
                )
                restored = page.evaluate(
                    """async () => {
                        await window.v_aseAI.apply({operation: 'undo'});
                        return await window.v_aseAI.describe({
                            includePositions: false
                        });
                    }"""
                )
                assert restored["atomCount"] == 27
                assert restored["analysis"]["volumetricDatasets"][0]["shape"] == [
                    24,
                    24,
                    24,
                ]
            finally:
                browser.close()
    finally:
        editor.close()


def test_fixed_plane_move_keeps_local_ring_without_a_filled_motion_sheet():
    atoms = Atoms(
        "LiOH",
        positions=[
            [0.0, 0.0, 0.0],
            [2.2, 0.0, 0.0],
            [2.8, 0.7, 0.0],
        ],
        cell=[8.0, 8.0, 8.0],
        pbc=False,
    )
    atoms.set_constraint(FixedPlane(0, [0, 0, 1]))
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")

            state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.selected = new Set([0]);
                app.updateSelectionVisuals();
                app.enterTransformMode('MOVE');
                app.transform.setAxis('X', app.renderer.camera);
                app.transform.buffer = '1.25';
                app.applyTransformPreview();
                const guide = app.renderer.constraintGuideGroup.children[0];
                return {
                    atom: app.renderer.atomMeshByIndex.get(0).position.toArray(),
                    guidePosition: guide.position.toArray(),
                    kind: guide.userData.kind,
                    ring: guide.children[0].userData.fixedPlanePerimeter,
                    detail: guide.children.find(child => child.userData.fixedPlaneDetail)?.visible,
                    motionCount: app.renderer.constraintMotionGuideGroup.children.length
                };
            }""")
            assert state["atom"] == pytest.approx([1.25, 0.0, 0.0])
            assert state["guidePosition"] == pytest.approx(state["atom"])
            assert state["kind"] == "fixed_plane"
            assert state["ring"] is True
            assert state["detail"] is True
            assert state["motionCount"] == 0

            page.evaluate("window.__ASE_APP__.cancelTransform()")
            assert page.evaluate(
                "window.__ASE_APP__.renderer.constraintMotionGuideGroup.children.length"
            ) == 0
            browser.close()
    finally:
        editor.close()


def test_line_constraints_use_one_center_axis_and_move_guide_while_only_planes_use_rings():
    atoms = Atoms(
        "Li4",
        positions=[
            [0.0, 0.0, 0.0],
            [2.0, 0.0, 0.0],
            [4.0, 0.0, 0.0],
            [6.0, 0.0, 0.0],
        ],
        cell=[[8.0, 0.0, 0.0], [0.8, 7.0, 0.0], [0.4, 0.6, 6.0]],
        pbc=True,
    )
    atoms.set_constraint([
        FixedLine(0, [0, 0, 1]),
        FixedPlane(1, [0, 0, 1]),
        FixScaled(2, [True, True, False]),
        FixScaled(3, [True, False, False]),
    ])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.constraintGuideGroup?.children?.length === 4"
            )

            guides = page.evaluate("""() => (
                window.__ASE_APP__.renderer.constraintGuideGroup.children
                    .map(group => ({
                        index: group.userData.constraintGuideFor,
                        kind: group.userData.kind,
                        rings: group.children.filter(
                            child => child.userData?.fixedPlanePerimeter
                        ).length,
                        axes: group.children.filter(
                            child => child.userData?.fixedLineAxis
                        ).length
                    }))
                    .sort((left, right) => left.index - right.index)
            )""")
            assert guides == [
                {"index": 0, "kind": "fixed_line", "rings": 0, "axes": 1},
                {"index": 1, "kind": "fixed_plane", "rings": 1, "axes": 0},
                {"index": 2, "kind": "fixed_line", "rings": 0, "axes": 1},
                {"index": 3, "kind": "fixed_plane", "rings": 1, "axes": 0},
            ]

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.selected = new Set([0]);
                app.updateSelectionVisuals();
            }""")
            selection_geometry = page.evaluate("""() => (
                window.__ASE_APP__.renderer.selectionOutlines.children.map(
                    child => child.geometry?.type || ''
                )
            )""")
            assert selection_geometry == ["SphereGeometry"]

            motion = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.enterTransformMode('MOVE');
                const guide = app.renderer.constraintMotionGuideGroup.children[0];
                return {
                    count: app.renderer.constraintMotionGuideGroup.children.length,
                    kind: guide?.userData?.kind,
                    index: guide?.userData?.atomIndex,
                    anchor: guide?.userData?.anchor,
                    direction: guide?.userData?.direction,
                    axes: guide?.children.filter(
                        child => child.userData?.fixedLineMotionAxis
                    ).length
                };
            }""")
            assert motion == {
                "count": 1,
                "kind": "fixed_line_motion",
                "index": 0,
                "anchor": [0.0, 0.0, 0.0],
                "direction": [0.0, 0.0, 1.0],
                "axes": 1,
            }
            page.evaluate("window.__ASE_APP__.cancelTransform()")
            browser.close()
    finally:
        editor.close()


def test_axis_shortcuts_restore_canonical_roll_before_opposite_view():
    atoms = Atoms(
        "H2",
        positions=[[0.0, 0.0, 0.0], [0.75, 0.0, 0.0]],
        cell=[6.0, 6.0, 6.0],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")
            canvas = page.locator("#app-viewport canvas")

            for axis, canonical_direction, canonical_up in (
                ("x", [1, 0, 0], [0, 0, 1]),
                ("y", [0, 1, 0], [0, 0, 1]),
                ("z", [0, 0, 1], [0, 1, 0]),
            ):
                page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const camera = app.renderer.camera;
                    const target = app.renderer.controls.target;
                    const distance = Math.max(camera.position.distanceTo(target), 4);
                    camera.position.copy(target).add(
                        new camera.position.constructor(0.41, -0.63, 0.66)
                            .normalize()
                            .multiplyScalar(distance)
                    );
                    camera.up.set(0.2, 0.9, 0.35).normalize();
                    app.completeCameraViewChange('test-noncanonical-view');
                }""")
                canvas.focus()
                page.keyboard.press(axis)
                canonical = page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const basis = app.cameraViewBasis();
                    return {
                        direction: basis.offset.clone().normalize().toArray(),
                        up: basis.up.toArray()
                    };
                }""")
                assert canonical["direction"] == pytest.approx(canonical_direction, abs=1e-8)
                assert canonical["up"] == pytest.approx(canonical_up, abs=1e-8)

                page.evaluate("window.__ASE_APP__.rotateCameraView('roll-cw', 37)")
                rolled = page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const basis = app.cameraViewBasis();
                    return {
                        direction: basis.offset.clone().normalize().toArray(),
                        up: basis.up.toArray()
                    };
                }""")
                assert rolled["direction"] == pytest.approx(canonical_direction, abs=1e-8)
                assert rolled["up"] != pytest.approx(canonical_up, abs=1e-4)

                canvas.focus()
                page.keyboard.press(axis)
                restored = page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const basis = app.cameraViewBasis();
                    return {
                        direction: basis.offset.clone().normalize().toArray(),
                        up: basis.up.toArray()
                    };
                }""")
                assert restored["direction"] == pytest.approx(canonical_direction, abs=1e-8)
                assert restored["up"] == pytest.approx(canonical_up, abs=1e-8)

                page.keyboard.press(axis)
                opposite = page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const basis = app.cameraViewBasis();
                    return {
                        direction: basis.offset.clone().normalize().toArray(),
                        up: basis.up.toArray()
                    };
                }""")
                assert opposite["direction"] == pytest.approx(
                    [-value for value in canonical_direction],
                    abs=1e-8,
                )
                assert opposite["up"] == pytest.approx(canonical_up, abs=1e-8)
            browser.close()
    finally:
        editor.close()


def test_ai_semantic_graphene_defect_edit_matches_documented_cif():
    source, expected, metadata = make_ai_pyridinic_graphene_scene()
    port = find_free_port()
    editor = view(
        source,
        notebook=False,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
        open_browser=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(editor.url)
            page.wait_for_function("window.v_aseAI")

            final = page.evaluate(
                """async ({vacancy, neighbors, liPosition}) => {
                    const ai = window.v_aseAI;
                    await ai.ready();
                    await ai.apply({
                        mode: 'edit',
                        selection: {clear: true, indices: [vacancy]},
                        operation: {
                            name: 'delete-selection',
                            indices: [vacancy]
                        }
                    });
                    await ai.apply({
                        selection: {clear: true, indices: neighbors},
                        operation: {
                            name: 'set-identity',
                            indices: neighbors,
                            label: 'N_pyridinic',
                            element: 'N'
                        }
                    });
                    await ai.apply({
                        operation: {
                            name: 'add-atom',
                            label: 'Li_site',
                            element: 'Li',
                            position: liPosition
                        }
                    });
                    await ai.apply({
                        display: {
                            showBonds: true,
                            showGrid: false,
                            showAxes: false,
                            viewportBackground: 'white',
                            lightingMode: 'studio-shadow',
                            labelColors: {
                                C: '#686d73',
                                N_pyridinic: '#3157d5',
                                Li_site: '#8f4fd6'
                            },
                            labelMaterials: {
                                C: 'standard',
                                N_pyridinic: 'metal',
                                Li_site: 'metal'
                            }
                        },
                        quality: {
                            antiAliasing: true,
                            sphereQuality: 'ultra'
                        },
                        camera: {axis: '+Z', fit: 'structure'}
                    });
                    return await ai.describe({includePositions: true});
                }""",
                {
                    "vacancy": metadata["vacancy_index"],
                    "neighbors": metadata["neighbors_after"],
                    "liPosition": metadata["li_position"],
                },
            )
            assert final["atomCount"] == len(expected) == 72
            assert np.allclose(
                np.asarray(final["positions"], dtype=float),
                expected.positions,
                atol=1e-8,
                rtol=0,
            )
            assert final["chemicalSymbols"] == expected.get_chemical_symbols()
            assert final["labels"].count("N_pyridinic") == 3
            assert final["labels"].count("Li_site") == 1
            assert final["chemicalSymbols"].count("N") == 3
            assert final["chemicalSymbols"].count("Li") == 1
            assert [item["index"] for item in final["selection"]] == metadata[
                "neighbors_after"
            ]

            rendered = page.evaluate("""async () => {
                const image = await window.v_aseAI.render({
                    format: 'png',
                    width: 420,
                    height: 420,
                    options: {
                        includeGrid: false,
                        includeAxes: false,
                        includeCell: true,
                        backgroundColor: '#ffffff',
                        renderMode: 'studio-shadow',
                        sphereQuality: 'ultra'
                    }
                });
                return {
                    width: image.width,
                    height: image.height,
                    bytes: image.bytes,
                    dataUrl: image.dataUrl
                };
            }""")
            assert rendered["width"] == 420
            assert rendered["height"] == 420
            assert rendered["bytes"] > 0
            image_bytes = base64.b64decode(rendered["dataUrl"].split(",", 1)[1])
            with Image.open(io.BytesIO(image_bytes)) as image:
                assert image.size == (420, 420)
                pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
            assert float(pixels.std()) > 12.0
            browser.close()
    finally:
        editor.close()


def test_ai_reference_figure_composition_is_periodic_index_scoped_and_reproducible():
    atoms = Atoms(
        "Cu4O2",
        positions=[
            [0.4, 0.5, 1.0],
            [2.4, 0.5, 1.0],
            [1.4, 2.5, 1.0],
            [3.4, 2.5, 1.0],
            [0.7, 1.2, 2.0],
            [2.7, 1.2, 2.0],
        ],
        cell=[[4.0, 0.0, 0.0], [1.0, 4.0, 0.0], [0.0, 0.0, 10.0]],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=False,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
        open_browser=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1100, "height": 760})
            page.goto(editor.url)
            page.wait_for_function("window.v_aseAI")

            state = page.evaluate("""async () => {
                const ai = window.v_aseAI;
                await ai.apply({
                    operation: {
                        name: 'set-visual-label',
                        indices: [0, 1],
                        label: 'Cu_substrate'
                    }
                });
                await ai.apply({
                    operation: {
                        name: 'style-atoms',
                        labels: ['Cu_substrate'],
                        color: '#f5f5f2',
                        material: 'unlit',
                        radiusAngstrom: 1.1,
                        opacity: 1,
                        affectBonds: true
                    }
                });
                const noBonds = await ai.apply({
                    operation: {
                        name: 'configure-bonds',
                        disableUnspecified: true,
                        clearEndpointOverrides: true,
                        pairs: []
                    }
                });
                if (noBonds.display.showBonds !== false) {
                    throw new Error('The explicit empty bond allow-list remained visible.');
                }
                await ai.apply({
                    operation: {
                        name: 'configure-bonds',
                        disableUnspecified: true,
                        clearEndpointOverrides: true,
                        indexPairs: [[0, 4], [1, 5]],
                        pairs: [{
                            labels: ['Cu_substrate', 'O'],
                            enabled: true,
                            maximumAngstrom: 3.0,
                            style: 'flat',
                            thicknessAngstrom: 0.12,
                            colorMode: 'custom',
                            color: '#202020'
                        }]
                    }
                });
                const policyBeforeIndexOnly = JSON.stringify(
                    (await ai.describe({profile: 'bonding'})).bonding.activeLabelPairs
                );
                const indexOnly = await ai.apply({
                    responseProfile: 'bonding',
                    operation: {
                        name: 'configure-bonds',
                        indexPairs: [[0, 4], [1, 5]]
                    }
                });
                const policyAfterIndexOnly = JSON.stringify(
                    (await ai.describe({profile: 'bonding'})).bonding.activeLabelPairs
                );
                if (policyBeforeIndexOnly !== policyAfterIndexOnly) {
                    throw new Error('An index-only bond edit changed label-pair policy.');
                }
                if (indexOnly.profile !== 'bonding'
                    || indexOnly.bonding.manualIndexPairs.length !== 2
                    || indexOnly.mutation.applied !== true) {
                    throw new Error('The focused bond mutation response is incomplete.');
                }
                const composed = await ai.apply({
                    operation: {
                        name: 'compose-view',
                        displaySupercell: [3, 3, 1],
                        centerMotif: {
                            indices: [4, 5],
                            targetFractional: [0.5, 0.5, 0.5],
                            axes: ['a', 'b']
                        },
                        viewFromCellAxis: '+c',
                        verticalReferences: [
                            {index: 4, cellOffset: [0, 0, 0]},
                            {index: 5, cellOffset: [0, 0, 0]}
                        ],
                        targetIndices: [4, 5],
                        atomDisplayMode: '2d',
                        projection: 'orthographic',
                        fit: 'displayed',
                        padding: 0.08
                    }
                });
                return composed;
            }""")
            editor_page = next(
                frame for frame in page.frames
                if "workspace_child=1" in frame.url
            )
            visual = editor_page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const bounds = app.renderer.structureBounds();
                const cameraDirection = app.renderer.camera.position.clone()
                    .sub(app.renderer.controls.target).normalize();
                const motifCenter = app.aiAverageVector(app.aiReferencePositions([
                    {index: 4, cellOffset: [0, 0, 0]},
                    {index: 5, cellOffset: [0, 0, 0]}
                ]));
                const motifFractional = app.renderer.cartToFrac(motifCenter);
                return {
                    radius: app.renderer.atomVisualRadius(0),
                    bounds: {min: bounds.min.toArray(), max: bounds.max.toArray()},
                    cameraDirection: cameraDirection.toArray(),
                    cameraUp: app.renderer.camera.up.toArray(),
                    motifFractional: motifFractional.toArray(),
                    target: app.renderer.controls.target.toArray(),
                    motifCenter: motifCenter.toArray(),
                    pairCutoffs: app.state.display.pairwiseBondCutoffs,
                    atomBondStyles: app.state.display.atomBondStyles,
                    bondMode: app.state.display.bondMode,
                    manualBondPairs: app.state.display.manualBondPairs,
                    atomDisplayMode: app.state.display.atomDisplayMode,
                    chemicalSymbols: [...app.state.atoms.chemical_symbols]
                };
            }""")

            assert state["labels"][:2] == ["Cu_substrate", "Cu_substrate"]
            assert visual["chemicalSymbols"] == atoms.get_chemical_symbols()
            assert state["display"]["supercell"] == [3, 3, 1]
            assert state["display"]["translationMode"] == "cartesian"
            assert np.linalg.norm(state["display"]["translation"][:2]) > 0.1
            assert visual["radius"] == pytest.approx(1.1, abs=1e-8)
            assert visual["atomDisplayMode"] == "2d"
            assert visual["atomBondStyles"] == {}
            assert visual["bondMode"] == "manual"
            assert visual["manualBondPairs"] == [[0, 4], [1, 5]]
            assert visual["cameraDirection"] == pytest.approx([0, 0, 1], abs=1e-8)
            assert abs(visual["cameraUp"][2]) < 1e-8
            assert visual["cameraUp"][0] > 0.999
            assert visual["motifFractional"][:2] == pytest.approx([0.5, 0.5], abs=1e-8)
            assert visual["target"] == pytest.approx(visual["motifCenter"], abs=1e-8)
            assert visual["bounds"]["min"][0] < 0
            assert visual["bounds"]["max"][0] > 8
            enabled = {
                key: value for key, value in visual["pairCutoffs"].items()
                if float(value) > 0
            }
            assert set(enabled) == {"Cu_substrate-O"}
            assert enabled["Cu_substrate-O"] == pytest.approx(3.0)
            browser.close()
    finally:
        editor.close()


def test_human_gui_changes_stream_to_agent_and_revision_guard_prevents_overwrite():
    atoms = Atoms(
        "H2",
        positions=[[0, 0, 0], [0.74, 0, 0]],
        cell=[8, 8, 8],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=False,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
        open_browser=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(editor.url)
            page.wait_for_function("window.v_aseAI")
            initial = page.evaluate(
                "async () => { await window.v_aseAI.ready(); return await window.v_aseAI.describe(); }"
            )
            initial_revision = initial["collaboration"]["revision"]
            assert initial_revision >= 1

            agent_state = page.evaluate(
                """async revision => await window.v_aseAI.apply({
                    expectedRevision: revision,
                    selection: {clear: true, indices: [0]},
                    display: {showGrid: false}
                })""",
                initial_revision,
            )
            agent_revision = agent_state["collaboration"]["revision"]
            assert agent_revision > initial_revision

            editor_page = next(
                frame for frame in page.frames
                if "workspace_child=1" in frame.url
            )
            editor_page.evaluate("""() => {
                const input = document.getElementById('viewport-background');
                input.value = 'dark';
                input.dispatchEvent(new Event('change', {bubbles: true}));
            }""")
            editor_page.wait_for_function(
                "revision => window.__ASE_APP__.collaborationRevision > revision",
                arg=agent_revision,
            )
            human_revision = editor_page.evaluate(
                "() => window.__ASE_APP__.collaborationRevision"
            )
            events = page.evaluate(
                """async ({sessionId, after}) => {
                    const response = await fetch(
                        `/api/ai/events/${encodeURIComponent(sessionId)}?after=${after}&timeout=0`
                    );
                    return await response.json();
                }""",
                {"sessionId": editor.session_id, "after": agent_revision},
            )
            human_events = [
                event for event in events["events"]
                if event["source"] == "human"
            ]
            assert human_events
            assert human_events[-1]["revision"] == human_revision
            assert "display" in human_events[-1]["categories"]
            assert "display.viewportBackground" in human_events[-1]["changed_paths"]

            conflict = page.evaluate(
                """async revision => {
                    try {
                        await window.v_aseAI.apply({
                            expectedRevision: revision,
                            camera: {axis: '+Z'}
                        });
                        return null;
                    } catch (error) {
                        return error.message;
                    }
                }""",
                agent_revision,
            )
            assert "Collaboration revision conflict" in conflict

            latest = page.evaluate(
                "async () => await window.v_aseAI.describe({includePositions: false})"
            )
            recovered = page.evaluate(
                """async revision => await window.v_aseAI.apply({
                    expectedRevision: revision,
                    camera: {axis: '+Z'}
                })""",
                latest["collaboration"]["revision"],
            )
            assert recovered["collaboration"]["revision"] > human_revision
            browser.close()
    finally:
        editor.close()


def test_real_cli_stdout_stream_reports_human_gui_change(tmp_path):
    structure = tmp_path / "collaboration.xyz"
    write(
        structure,
        Atoms(
            "H2",
            positions=[[0, 0, 0], [0.74, 0, 0]],
            cell=[8, 8, 8],
            pbc=True,
        ),
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "v_ase.cli",
            "gui",
            str(structure),
            "--cli",
            "--interactive",
        ],
        cwd=str(Path(__file__).resolve().parents[1]),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    stdout_lines: queue.Queue[str] = queue.Queue()

    def read_stdout():
        assert process.stdout is not None
        for line in process.stdout:
            stdout_lines.put(line)

    reader = threading.Thread(target=read_stdout, daemon=True)
    reader.start()

    try:
        handshake = json.loads(stdout_lines.get(timeout=20))
        assert handshake["protocol"] == "v_ase.ai.v1"
        assert handshake["event_delivery"] == "ndjson-after-handshake"

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(handshake["human_url"])
            page.wait_for_function("window.v_aseAI")
            page.evaluate("async () => await window.v_aseAI.ready()")
            editor_page = next(
                frame for frame in page.frames
                if "workspace_child=1" in frame.url
            )
            editor_page.evaluate("""() => {
                const input = document.getElementById('viewport-background');
                input.value = 'dark';
                input.dispatchEvent(new Event('change', {bubbles: true}));
            }""")

            human_event = None
            seen_events = []
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    event = json.loads(
                        stdout_lines.get(timeout=max(0.1, deadline - time.monotonic()))
                    )
                except queue.Empty:
                    break
                seen_events.append(event)
                if event.get("source") == "human" and "display" in event.get("categories", []):
                    human_event = event
                    break
            browser.close()

        assert human_event is not None, seen_events
        assert human_event["protocol"] == "v_ase.collaboration.v1"
        assert human_event["session_id"] == handshake["session_id"]
        assert "display.viewportBackground" in human_event["changed_paths"]
        assert human_event["state_url"].endswith(
            f"/api/ai/state/{handshake['session_id']}"
        )
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def test_ai_bridge_screen_relative_camera_and_constraint_vector_workflow():
    lattice = 2.46
    atoms = Atoms(
        "BN",
        scaled_positions=[[0, 0, 0.5], [1 / 3, 2 / 3, 0.5]],
        cell=[
            [lattice, 0, 0],
            [0.5 * lattice, math.sqrt(3) * lattice * 0.5, 0],
            [0, 0, 14],
        ],
        pbc=[True, True, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=False,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
        open_browser=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(editor.url)
            page.wait_for_function("window.v_aseAI")

            ready = page.evaluate("async () => await window.v_aseAI.ready()")
            assert ready["protocol"] == "v_ase.ai.v1"
            assert ready["ready"] is True
            editor_page = next(
                frame for frame in page.frames
                if "workspace_child=1" in frame.url
            )
            defaults = editor_page.evaluate("""() => ({
                bonds: document.getElementById('chk-bonds').checked,
                guide: document.getElementById('chk-commensurate-guide').checked,
                snap: document.getElementById('chk-commensurate-snap').checked
            })""")
            assert defaults == {"bonds": True, "guide": False, "snap": False}
            helix = editor_page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const points = renderer.makeHelicalSpringPoints(0, 3, 0.2, 7, 98);
                const xs = points.map(point => point.x);
                const zs = points.map(point => point.z);
                return {
                    points: points.length,
                    xSpan: Math.max(...xs) - Math.min(...xs),
                    zSpan: Math.max(...zs) - Math.min(...zs),
                    materialType: renderer.constraintMaterials.hookean.type,
                    wireRadius: renderer.hookeanSpringWireRadius()
                };
            }""")
            assert helix["points"] >= 100
            assert helix["xSpan"] > 0.38
            assert helix["zSpan"] > 0.38
            assert helix["materialType"] == "MeshStandardMaterial"
            assert helix["wireRadius"] == pytest.approx(0.022)

            result = page.evaluate("""async () => await window.v_aseAI.apply({
                display: {
                    showBonds: true,
                    showGrid: false,
                    viewportBackground: 'white',
                    atomDisplayMode: '2d'
                },
                quality: {antiAliasing: false, sphereQuality: 'low'},
                camera: {axis: '+Z', fit: 'structure'},
                selection: {clear: true, indices: [0]}
            })""")
            assert result["atomCount"] == 2
            assert result["selection"][0]["index"] == 0
            assert result["camera"]["projection"] == "orthographic"
            assert result["display"]["showBonds"] is True
            assert result["display"]["antiAliasing"] is False
            assert result["display"]["sphereQuality"] == "low"
            assert editor_page.evaluate("""() => ({
                antiAliasing: window.__ASE_APP__.renderer.displayOptions.antiAliasing,
                sphereQuality: window.__ASE_APP__.renderer.displayOptions.sphereQuality
            })""") == {"antiAliasing": False, "sphereQuality": "low"}

            axis_views = page.evaluate("""async () => {
                const snapshots = {};
                for (const axis of ['+X', '-X', '+Y', '-Y', '+Z', '-Z']) {
                    snapshots[axis] = (
                        await window.v_aseAI.apply({
                            camera: {axis, fit: 'structure'}
                        })
                    ).camera;
                }
                await window.v_aseAI.apply({
                    camera: {axis: '+Z', fit: 'structure'}
                });
                return snapshots;
            }""")
            expected_axes = {
                "+X": [1, 0, 0],
                "-X": [-1, 0, 0],
                "+Y": [0, 1, 0],
                "-Y": [0, -1, 0],
                "+Z": [0, 0, 1],
                "-Z": [0, 0, -1],
            }
            for axis, expected in expected_axes.items():
                position = np.asarray(axis_views[axis]["position"], dtype=float)
                target = np.asarray(axis_views[axis]["target"], dtype=float)
                direction = position - target
                direction /= np.linalg.norm(direction)
                assert direction.tolist() == pytest.approx(expected, abs=1e-8)

            rendered = page.evaluate("""async () => {
                const image = await window.v_aseAI.render({
                    format: 'png',
                    width: 320,
                    height: 240,
                    options: {
                        includeGrid: false,
                        includeAxes: false,
                        includeCell: true,
                        backgroundColor: '#ffffff'
                    }
                });
                const loaded = await new Promise((resolve, reject) => {
                    const element = new Image();
                    element.onload = () => resolve([element.naturalWidth, element.naturalHeight]);
                    element.onerror = reject;
                    element.src = image.dataUrl;
                });
                return {
                    protocol: image.protocol,
                    mimeType: image.mimeType,
                    filename: image.filename,
                    bytes: image.bytes,
                    dimensions: loaded,
                    prefix: image.dataUrl.slice(0, 22)
                };
            }""")
            assert rendered["protocol"] == "v_ase.ai.v1"
            assert rendered["mimeType"] == "image/png"
            assert rendered["filename"] == "v_ase-render.png"
            assert rendered["bytes"] > 0
            assert rendered["dimensions"] == [320, 240]
            assert rendered["prefix"] == "data:image/png;base64,"

            compact_rendered = page.evaluate("""async () => {
                const image = await window.v_aseAI.render({
                    width: 320,
                    height: 240,
                    format: 'webp',
                    options: {
                        includeGrid: false,
                        includeAxes: false,
                        includeCell: true,
                        backgroundColor: '#ffffff'
                    }
                });
                const loaded = await new Promise((resolve, reject) => {
                    const element = new Image();
                    element.onload = () => resolve([element.naturalWidth, element.naturalHeight]);
                    element.onerror = reject;
                    element.src = image.dataUrl;
                });
                return {
                    format: image.format,
                    mimeType: image.mimeType,
                    bytes: image.bytes,
                    dimensions: loaded,
                    prefix: image.dataUrl.slice(0, 23)
                };
            }""")
            assert compact_rendered["format"] == "webp"
            assert compact_rendered["mimeType"] == "image/webp"
            assert compact_rendered["bytes"] > 0
            assert compact_rendered["bytes"] < rendered["bytes"]
            assert compact_rendered["dimensions"] == [320, 240]
            assert compact_rendered["prefix"] == "data:image/webp;base64,"

            image_export = page.evaluate("""async () => {
                const image = await window.v_aseAI.export({
                    format: 'image',
                    imageFormat: 'png',
                    width: 256,
                    height: 256,
                    options: {includeGrid: false, includeAxes: false}
                });
                return {
                    exportFormat: image.exportFormat,
                    format: image.format,
                    filename: image.filename,
                    bytes: image.bytes,
                    prefix: image.dataUrl.slice(0, 22)
                };
            }""")
            assert image_export["exportFormat"] == "image"
            assert image_export["format"] == "png"
            assert image_export["filename"] == "v_ase-render.png"
            assert image_export["bytes"] > 0
            assert image_export["prefix"] == "data:image/png;base64,"

            capabilities = page.evaluate("async () => await window.v_aseAI.capabilities()")
            assert set(
                [
                    "wrap",
                    "translate-all",
                    "set-supercell",
                    "make-supercell",
                    "add-atom",
                    "delete-selection",
                    "set-identity",
                    "set-constraints",
                    "move-selection",
                    "rotate-selection",
                    "undo",
                    "redo",
                    "reset-coordinates",
                    "start-relaxation",
                    "stop-relaxation",
                    "refresh-displacements",
                ]
            ).issubset(capabilities["operations"])
            assert {"image", "video", "poscar", "pickle", "blender", "3dm", "obj", "html", "project", "settings"}.issubset(
                capabilities["exports"]
            )

            moved = page.evaluate("""async () => {
                await window.v_aseAI.apply({mode: 'edit'});
                await window.v_aseAI.apply({
                    selection: {clear: true, indices: [1]},
                    operation: {
                        name: 'move-selection',
                        vector: [0.1, 0.2, 0.0],
                        applyConstraints: true
                    }
                });
                return await window.v_aseAI.describe();
            }""")
            assert moved["positions"][1] == pytest.approx(
                (atoms.positions[1] + np.array([0.1, 0.2, 0.0])).tolist(),
                abs=1e-8,
            )
            page.evaluate("async () => await window.v_aseAI.apply({operation: 'undo'})")
            restored_position = page.evaluate(
                "async () => (await window.v_aseAI.describe()).positions[1]"
            )
            assert restored_position == pytest.approx(atoms.positions[1].tolist(), abs=1e-8)

            active_rotated = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'rotate-selection',
                        indices: [1, 0],
                        axis: [0, 0, 1],
                        angleDeg: 90,
                        pivot: 'active',
                        applyConstraints: true
                    }
                });
                return await window.v_aseAI.describe({includePositions: true});
            }""")
            pivot = atoms.positions[0]
            relative = atoms.positions[1] - pivot
            expected_active = pivot + np.array([-relative[1], relative[0], relative[2]])
            assert active_rotated["positions"][0] == pytest.approx(pivot.tolist(), abs=1e-8)
            assert active_rotated["positions"][1] == pytest.approx(expected_active.tolist(), abs=1e-8)
            page.evaluate("async () => await window.v_aseAI.apply({operation: 'undo'})")

            page.evaluate(
                "async () => await window.v_aseAI.apply({selection: {clear: true, indices: [0]}})"
            )

            exported = page.evaluate("""async () => {
                const result = await window.v_aseAI.export({format: 'poscar'});
                return {
                    format: result.format,
                    filename: result.filename,
                    mimeType: result.mimeType,
                    bytes: result.bytes,
                    prefix: result.dataUrl.slice(0, 37)
                };
            }""")
            assert exported["format"] == "poscar"
            assert exported["filename"] == "POSCAR"
            assert exported["bytes"] > 0
            assert exported["prefix"].startswith("data:application/octet-stream;base64,")

            obj_export = page.evaluate("""async () => {
                const result = await window.v_aseAI.export({
                    format: 'obj',
                    includeCell: true
                });
                return {
                    format: result.format,
                    filename: result.filename,
                    mimeType: result.mimeType,
                    bytes: result.bytes,
                    prefix: result.dataUrl.slice(0, 28)
                };
            }""")
            assert obj_export["format"] == "obj"
            assert obj_export["filename"] == "v_ase_obj_scene.zip"
            assert obj_export["mimeType"] == "application/zip"
            assert obj_export["bytes"] > 0
            assert obj_export["prefix"].startswith("data:application/zip;base64,")

            _expand_inspector(editor_page)
            _select_structure_section(editor_page, "constraints")
            editor_page.select_option("#constraint-kind", "fixed_line")
            x_input = editor_page.locator("#constraint-x")
            x_input.fill("0")
            x_input.press("Tab")
            assert editor_page.locator("#constraint-y").is_enabled()
            editor_page.locator("#constraint-y").fill("0")
            editor_page.locator("#constraint-y").press("Tab")
            assert editor_page.locator("#constraint-z").is_enabled()
            editor_page.locator("#constraint-z").fill("1")
            editor_page.locator("#constraint-z").press("Tab")
            draft = editor_page.evaluate("""() => ({
                kind: document.getElementById('constraint-kind').value,
                values: ['constraint-x', 'constraint-y', 'constraint-z'].map(
                    id => document.getElementById(id).value
                ),
                disabled: ['constraint-x', 'constraint-y', 'constraint-z'].map(
                    id => document.getElementById(id).disabled
                )
            })""")
            assert draft == {
                "kind": "fixed_line",
                "values": ["0", "0", "1"],
                "disabled": [False, False, False],
            }
            editor_page.click("#btn-apply-constraint")
            editor_page.wait_for_function("""() => {
                const line = window.__ASE_APP__.state.atoms.constraints.fixed_line?.['0'];
                return Array.isArray(line) && line.join(',') === '0,0,1';
            }""")

            baseline = editor_page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const camera = app.renderer.camera;
                const target = app.renderer.controls.target;
                const distance = Math.max(camera.position.distanceTo(target), 4);
                camera.position.copy(target).add(
                    new camera.position.constructor(0.38, -0.71, 0.59)
                        .normalize().multiplyScalar(distance)
                );
                camera.up.set(0.61, 0.45, 0.65).normalize();
                camera.lookAt(target);
                app.rotateCameraView('roll-cw', 31);
                app.completeCameraViewChange('arbitrary-screen-basis');
                return app.cameraSettingsSnapshot();
            }""")
            editor_page.evaluate("window.__ASE_APP__.rotateCameraView('up', 23)")
            editor_page.evaluate("window.__ASE_APP__.rotateCameraView('down', 23)")
            restored = editor_page.evaluate("window.__ASE_APP__.cameraSettingsSnapshot()")
            assert restored["position"] == pytest.approx(baseline["position"], abs=1e-7)
            assert restored["up"] == pytest.approx(baseline["up"], abs=1e-7)
            assert restored["target"] == pytest.approx(baseline["target"], abs=1e-7)
            browser.close()
    finally:
        editor.close()


def test_hookean_trajectory_uses_exact_rt_without_annotation():
    frames = []
    for distance in (3.0, 4.0, 5.0):
        atoms = Atoms(
            "H2",
            positions=[[0.0, 0.0, 0.0], [distance, 0.0, 0.0]],
            cell=[12.0, 8.0, 8.0],
            pbc=False,
        )
        atoms.set_constraint(Hookean(0, 1, rt=4.0, k=5.0))
        frames.append(atoms)

    port = find_free_port()
    editor = view(
        frames,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.hookeanGroup?.children?.length === 1"
            )

            def inspect_frame(index):
                return page.evaluate("""async index => {
                    await window.v_aseAI.apply({frame: index});
                    const group = window.__ASE_APP__.renderer.hookeanGroup.children[0];
                    const spring = group.children.find(child => child.userData.springLine);
                    let springSpan = [0, 0];
                    if (spring?.visible) {
                        spring.geometry.computeBoundingBox();
                        const box = spring.geometry.boundingBox;
                        springSpan = [box.max.x - box.min.x, box.max.z - box.min.z];
                    }
                    return {
                        state: group.userData.hookeanState,
                        distance: group.userData.hookeanDistance,
                        threshold: group.userData.hookeanThreshold,
                        extension: group.userData.hookeanExtension,
                        springVisible: Boolean(spring?.visible),
                        springSpan,
                        spriteCount: group.children.filter(child => child.isSprite).length
                    };
                }""", index)

            inactive = inspect_frame(0)
            threshold = inspect_frame(1)
            active = inspect_frame(2)
            assert inactive == {
                "state": "inactive",
                "distance": pytest.approx(3.0),
                "threshold": pytest.approx(4.0),
                "extension": pytest.approx(0.0),
                "springVisible": False,
                "springSpan": [0, 0],
                "spriteCount": 0,
            }
            assert threshold["state"] == "threshold"
            assert threshold["distance"] == pytest.approx(4.0)
            assert threshold["threshold"] == pytest.approx(4.0)
            assert threshold["extension"] == pytest.approx(0.0)
            assert threshold["spriteCount"] == 0
            assert active["state"] == "active"
            assert active["distance"] == pytest.approx(5.0)
            assert active["threshold"] == pytest.approx(4.0)
            assert active["extension"] == pytest.approx(1.0)
            assert active["springVisible"] is True
            assert active["springSpan"][0] > 0.1
            assert active["springSpan"][1] > 0.1
            assert active["spriteCount"] == 0
            browser.close()
    finally:
        editor.close()


def test_force_vectors_follow_cartesian_forces_repeat_with_supercell_and_clear():
    atoms = Atoms(
        "CO",
        positions=[[0.0, 0.0, 0.0], [1.4, 0.0, 0.0]],
        cell=[6.0, 6.0, 6.0],
        pbc=True,
    )
    atoms.set_array(
        "forces",
        np.asarray([[1.0, 0.0, 0.0], [0.0, 0.5, 0.0]], dtype=float),
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.v_aseAI && window.__ASE_APP__?.state?.atoms")
            result = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    display: {
                        showForceVectors: true,
                        forceVectorStyle: '3d',
                        forceVectorScale: 1,
                        forceVectorThickness: 0.08,
                        forceVectorColor: '#c43f5e',
                        supercell: [2, 1, 1]
                    }
                });
                const app = window.__ASE_APP__;
                const group = app.renderer.forceVectorGroup;
                const head = group.userData.head;
                const positions = [];
                for (let index = 0; index < head.count; index++) {
                    const offset = index * 16;
                    positions.push([
                        head.instanceMatrix.array[offset + 12],
                        head.instanceMatrix.array[offset + 13],
                        head.instanceMatrix.array[offset + 14]
                    ]);
                }
                return {
                    state: await window.v_aseAI.describe({includePositions: false}),
                    count: Number(app.renderer.domElement.dataset.forceVectorCount),
                    entries: group.userData.entries.map(entry => ({
                        atom: entry.index,
                        cellOffset: entry.cellOffset,
                        vector: entry.vector
                    })),
                    positions
                };
            }""")
            assert result["state"]["display"]["showForceVectors"] is True
            assert result["count"] == 4
            assert len(result["entries"]) == 4
            assert result["entries"][0]["vector"] == [1.0, 0.0, 0.0]
            assert result["positions"][0][0] > atoms.positions[0, 0]
            assert result["positions"][2][1] > atoms.positions[1, 1]
            assert {tuple(item["cellOffset"]) for item in result["entries"]} == {
                (0, 0, 0),
                (1, 0, 0),
            }

            cleared = page.evaluate("""async () => {
                await window.v_aseAI.apply({display: {showForceVectors: false}});
                const renderer = window.__ASE_APP__.renderer;
                renderer.updatePositions([[0.1, 0, 0], [1.4, 0, 0]]);
                return {
                    children: renderer.forceVectorGroup.children.length,
                    entries: renderer.forceVectorGroup.userData.entries || null,
                    count: Number(renderer.domElement.dataset.forceVectorCount)
                };
            }""")
            assert cleared == {"children": 0, "entries": None, "count": 0}
            browser.close()
    finally:
        editor.close()


def test_empty_workspace_opens_a_complete_trajectory_from_the_browser(tmp_path):
    first = molecule("H2O")
    first.set_cell([8.0, 8.0, 8.0])
    first.set_pbc(True)
    second = first.copy()
    second.positions += [0.4, 0.0, 0.0]
    source = tmp_path / "browser_movie.extxyz"
    write(source, [first, second], format="extxyz")
    replacement = Atoms(
        "OC",
        positions=[[0.0, 0.0, 0.0], [1.25, 0.0, 0.0]],
        cell=[9.0, 9.0, 9.0],
        pbc=True,
    )
    replacement_source = tmp_path / "replacement.extxyz"
    write(replacement_source, replacement, format="extxyz")

    port = find_free_port()
    editor = view(
        Atoms(),
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.natoms === 0")

            assert page.locator('[data-runtime-mode="edit"]').get_attribute('aria-pressed') == 'true'
            assert page.locator('#empty-workspace').is_visible()
            assert page.locator('#btn-empty-open').is_visible()
            assert page.locator('#btn-export-pickle').is_disabled()
            empty_workspace_styles = page.locator('#empty-workspace').evaluate(
                """element => {
                    const heading = element.querySelector('h1');
                    const supporting = element.querySelector(':scope > span');
                    const button = element.querySelector('#btn-empty-open');
                    const rect = button.getBoundingClientRect();
                    return {
                        heading: getComputedStyle(heading).color,
                        supporting: getComputedStyle(supporting).color,
                        buttonBackground: getComputedStyle(button).backgroundColor,
                        buttonColor: getComputedStyle(button).color,
                        buttonWidth: rect.width,
                        buttonHeight: rect.height,
                    };
                }"""
            )
            assert empty_workspace_styles == {
                "heading": "rgb(48, 50, 54)",
                "supporting": "rgb(102, 105, 109)",
                "buttonBackground": "rgb(49, 95, 190)",
                "buttonColor": "rgb(255, 255, 255)",
                "buttonWidth": pytest.approx(154, abs=0.1),
                "buttonHeight": pytest.approx(42, abs=0.1),
            }

            with page.expect_file_chooser() as chooser_info:
                page.click('#btn-empty-open')
            chooser_info.value.set_files(str(source))
            assert page.locator('#open-file-name').inner_text() == source.name
            assert page.locator('.open-file-modes').is_hidden()
            assert page.locator('#open-file-confirm').inner_text() == 'Open'
            assert page.locator('[name="open-file-mode"][value="replace"]').is_checked()
            assert page.locator('input[name="open-runtime-mode"][value="edit"]').is_checked()
            page.locator('input[name="open-runtime-mode"][value="view"]').check()
            page.click('#open-file-confirm')
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.natoms === 3")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 2")
            page.wait_for_function("document.getElementById('busy-overlay').classList.contains('hidden')")
            expect(page.locator('#modal-container')).to_be_hidden()
            assert page.locator('[data-runtime-mode="view"]').get_attribute('aria-pressed') == 'true'
            assert not page.locator('#empty-workspace').is_visible()
            assert not page.locator('#btn-export-pickle').is_disabled()
            assert page.locator('#frame-label').inner_text() == '1 / 2'

            inherited_before = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const current = app.designSettingsSnapshot();
                app.applyDesignSettings({
                    ...current,
                    antiAliasing: false,
                    sphereQuality: 'high',
                    moveIncrement: 0.15,
                    rotateIncrementDeg: 7.5,
                    display: {
                        ...current.display,
                        showBonds: true,
                        showGrid: false,
                        bondMode: 'pairwise',
                        atomRadiusScale: 1.35,
                        labelColors: {H: '#d9d9d9', O: '#2a6fdf'},
                        labelRadii: {H: 0.31, O: 0.77},
                        labelVisible: {H: false, O: true},
                        pairwiseBondCutoffs: {'H-H': 0.8, 'H-O': 1.4, 'O-O': 1.8},
                        supercell: [2, 1, 1],
                        projectionMode: 'orthographic',
                        viewportBackground: 'white',
                        atomDisplayMode: '2d',
                        viewRotationStepDeg: 22.5,
                        lightingMode: 'rendered',
                        sunIntensity: 4.25,
                        sunPosition: [12, -5, 15],
                        sunTarget: [1, 2, 3],
                        atomicScalePixelsPerAngstrom: 36
                    },
                    camera: {
                        projection: 'orthographic',
                        position: [9, -11, 7],
                        target: [1, 2, 0.5],
                        up: [0, 0, 1],
                        near: 0.01,
                        far: 5000,
                        ortho_scale: 10,
                        zoom: 1
                    }
                });
                return app.designSettingsSnapshot();
            }""")

            page.set_input_files('#structure-file', str(replacement_source))
            # Queued imports publish the next reader after the preceding load
            # finishes; hidden markup from that reader is not the next dialog.
            expect(page.locator('#modal-container')).to_be_visible()
            expect(page.locator('#open-file-name')).to_have_text(replacement_source.name)
            # Replacing an existing structure is an explicit choice; ordinary
            # Open now defaults to an independent tab.
            page.check('input[name="open-file-mode"][value="replace"]')
            page.locator('input[name="open-runtime-mode"][value="edit"]').check()
            page.click('#open-file-confirm')
            page.locator('#modal-discard-document').click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app?.state?.atoms?.metadata?.natoms === 2
                    && app.state.atoms.symbols.join(',') === 'O,C'
                    && app.state.vizOnly === false
                    && document.getElementById('busy-overlay').classList.contains('hidden');
            }""")
            inherited_after = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const snapshot = app.designSettingsSnapshot();
                return {
                    snapshot,
                    oColor: app.renderer.atomVisualColor(0).toLowerCase(),
                    cColor: app.renderer.atomVisualColor(1).toLowerCase()
                };
            }""")
            after = inherited_after["snapshot"]
            assert after["display"]["showBonds"] is True
            assert after["display"]["showGrid"] is False
            assert after["display"]["bondMode"] == "pairwise"
            assert after["display"]["atomRadiusScale"] == pytest.approx(1.35)
            assert after["display"]["supercell"] == [2, 1, 1]
            assert after["display"]["viewportBackground"] == "white"
            assert after["display"]["atomDisplayMode"] == "2d"
            assert after["display"]["viewRotationStepDeg"] == pytest.approx(22.5)
            assert after["display"]["lightingMode"] == "rendered"
            assert after["display"]["sunIntensity"] == pytest.approx(4.25)
            assert after["display"]["sunPosition"] == [12, -5, 15]
            assert after["display"]["sunTarget"] == [1, 2, 3]
            assert after["display"]["labelColors"] == {"O": "#2a6fdf"}
            assert after["display"]["labelRadii"]["O"] == pytest.approx(0.77)
            assert "H" not in after["display"]["labelRadii"]
            assert after["display"]["labelVisible"] == {"O": True, "C": True}
            assert after["display"]["pairwiseBondCutoffs"]["O-O"] == pytest.approx(1.8)
            assert "H-O" not in after["display"]["pairwiseBondCutoffs"]
            assert set(after["display"]["pairwiseBondCutoffs"]) == {"C-C", "C-O", "O-O"}
            assert inherited_after["oColor"] == "#2a6fdf"
            assert inherited_after["cColor"] != "#2a6fdf"
            assert after["antiAliasing"] is False
            assert after["sphereQuality"] == "high"
            assert after["moveIncrement"] == pytest.approx(0.15)
            assert after["rotateIncrementDeg"] == pytest.approx(7.5)
            assert after["camera"]["projection"] == inherited_before["camera"]["projection"]
            assert after["camera"]["position"] == pytest.approx(inherited_before["camera"]["position"])
            assert after["camera"]["target"] == pytest.approx(inherited_before["camera"]["target"])
            assert after["display"]["atomicScalePixelsPerAngstrom"] == pytest.approx(
                inherited_before["display"]["atomicScalePixelsPerAngstrom"], rel=1e-4
            )
            browser.close()
    finally:
        editor.close()


def test_open_file_can_append_frames_with_new_labels_to_the_current_movie(tmp_path):
    initial = Atoms("H", positions=[[0.25, 0.0, 0.0]], cell=[8, 8, 8], pbc=True)
    set_atom_labels(initial, ["H_host"])
    carbon = Atoms("C", positions=[[1.0, 0.0, 0.0]], cell=[9, 9, 9], pbc=True)
    oxygen = Atoms("OO", positions=[[0, 0, 0], [1.2, 0, 0]], cell=[9, 9, 9], pbc=True)
    set_atom_labels(carbon, ["C_bulk"])
    set_atom_labels(oxygen, ["O_ads", "O_bridge"])
    source = tmp_path / "append_movie.extxyz"
    write(source, [carbon, oxygen], format="extxyz")

    port = find_free_port()
    editor = view(
        initial,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
        document_name="host.xyz",
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error" else None,
            )
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.symbols?.[0] === 'H_host'")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const settings = app.designSettingsSnapshot();
                app.applyDesignSettings({
                    ...settings,
                    display: {
                        ...settings.display,
                        showBonds: true,
                        bondMode: 'pairwise',
                        atomRadiusScale: 1.25,
                        labelColors: {H_host: '#88aaff'},
                        pairwiseBondCutoffs: {'H_host-H_host': 0.7}
                    }
                });
            }""")

            page.set_input_files("#structure-file", str(source))
            page.check('input[name="open-file-mode"][value="append"]')
            assert page.locator("#open-file-confirm").inner_text() == "Add Frames"
            page.click("#open-file-confirm")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app?.state?.atoms?.metadata?.frame_count === 3
                    && document.getElementById('busy-overlay').classList.contains('hidden');
            }""")

            state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    labels: app.uniqueAtomLabels(),
                    pairs: [...document.querySelectorAll('.pairwise-bond-max')]
                        .map(input => input.dataset.pairKey),
                    frame: app.state.atoms.metadata.current_frame,
                    position: app.state.atoms.positions[0],
                    scale: app.state.display.atomRadiusScale,
                    title: app.workspaceDocumentTitle()
                };
            }""")
            assert state["labels"] == ["H_host", "C_bulk", "O_ads", "O_bridge"]
            assert set(state["pairs"]) == {
                "H_host-H_host",
                "C_bulk-H_host",
                "H_host-O_ads",
                "H_host-O_bridge",
                "C_bulk-C_bulk",
                "C_bulk-O_ads",
                "C_bulk-O_bridge",
                "O_ads-O_ads",
                "O_ads-O_bridge",
                "O_bridge-O_bridge",
            }
            assert state["frame"] == 0
            assert state["position"] == pytest.approx([0.25, 0.0, 0.0])
            assert state["scale"] == pytest.approx(1.25)
            assert state["title"] == "host.xyz"

            page.locator("#frame-slider").evaluate("""slider => {
                slider.value = '1';
                slider.dispatchEvent(new Event('input', {bubbles: true}));
            }""")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.symbols?.join(',') === 'C_bulk'")
            page.locator("#frame-slider").evaluate("""slider => {
                slider.value = '2';
                slider.dispatchEvent(new Event('input', {bubbles: true}));
            }""")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.symbols?.join(',') === 'O_ads,O_bridge'"
            )
            assert page.evaluate("window.__ASE_APP__.state.display.atomRadiusScale") == pytest.approx(1.25)
            assert not console_errors
            browser.close()
    finally:
        editor.close()


def test_alt_arrow_keys_step_only_the_selected_loaded_or_relaxation_timeline():
    frames = []
    for x in (0.0, 1.0, 2.0):
        frames.append(
            Atoms("H", positions=[[x, 0.0, 0.0]], cell=[8, 8, 8], pbc=True)
        )
    port = find_free_port()
    editor = view(
        frames,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 3")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.atoms.metadata.calculator = 'Repulsion';
                app.state.relaxTrajectory = {
                    frames: [
                        [[10, 0, 0]],
                        [[11, 0, 0]],
                        [[12, 0, 0]]
                    ],
                    frame: 0,
                    sourceFrame: 0,
                    active: true,
                    finished: true,
                    kind: 'relaxation',
                    label: ''
                };
                app.state.timelineSource = 'loaded';
                app.updateTrajectoryUI();
            }""")

            assert page.locator("#timeline-source-select option").all_text_contents() == [
                "Source frames",
                "Relaxation · Repulsion",
            ]
            assert page.locator("#timeline-source-select").input_value() == "loaded"
            assert page.locator("#secondary-trajectory-row").get_attribute("data-source") == "relax"
            assert "RELAX" in page.locator("#secondary-timeline-source-label").inner_text()

            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("window.__ASE_APP__.state.atoms.metadata.current_frame === 1")
            assert page.locator("#frame-label").inner_text() == "2 / 3"
            assert page.evaluate("window.__ASE_APP__.state.relaxTrajectory.frame") == 0

            page.select_option("#timeline-source-select", "relax")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.timelineSource === 'relax'
                    && app.state.atoms.positions[0][0] === 10;
            }""")
            assert page.locator("#secondary-trajectory-row").get_attribute("data-source") == "loaded"
            assert page.locator("#secondary-timeline-source-label").inner_text() == "SOURCE"

            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.relaxTrajectory.frame === 1
                    && app.state.atoms.positions[0][0] === 11;
            }""")
            assert page.evaluate("window.__ASE_APP__.state.atoms.metadata.current_frame") == 1

            page.locator("#movie-fps").focus()
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(100)
            assert page.evaluate("window.__ASE_APP__.state.relaxTrajectory.frame") == 1
            assert page.locator("#frame-label").inner_text() == "2 / 3"
            browser.close()
    finally:
        editor.close()


@pytest.mark.parametrize("unit", ["A", "file-native", "dimensionless (lj)"])
def test_trajectory_selection_persists_and_displacement_vectors_render(unit):
    first = Atoms(
        "H3",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]],
        cell=[10.0, 10.0, 10.0],
        pbc=True,
    )
    second = Atoms(
        "H3",
        positions=[[0.2, 0.0, 0.0], [1.4, 0.0, 0.0], [2.8, 0.0, 0.0]],
        cell=[10.0, 10.0, 10.0],
        pbc=True,
    )
    for atoms in (first, second):
        atoms.info["v_ase_position_unit"] = unit
    port = find_free_port()
    editor = view(
        [first, second],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 820})
            console_errors = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 2"
            )
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.applySelectionAction({references: [0, 1], origin: 'semantic', measurement: 'ordered'});
            }""")
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 2")
            assert f"1.0000 {unit}" in page.locator("#selected-measure").inner_text()

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.metadata.current_frame === 1
                    && app.selectionCount() === 2
                    && app.state.selected.has(0)
                    && app.state.selected.has(1);
            }""")
            assert f"1.2000 {unit}" in page.locator("#selected-measure").inner_text()

            _expand_inspector(page)
            open_editor_route(page, 'displacement')
            page.check("#chk-displacement")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.renderer.domElement.dataset.displacementCount === '3'
                    && document.getElementById('displacement-status').dataset.state === 'ready';
            }""")
            displacement = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const group = app.renderer.displacementGroup;
                return {
                    childCount: group.children.length,
                    vectorCount: group.userData.entries.length,
                    shaftCount: group.userData.shaft.count,
                    headCount: group.userData.head.count,
                    flat: group.userData.flat,
                    stats: document.getElementById('displacement-mapped').innerText,
                    selected: [...app.state.selected],
                    selectionOrder: [...app.state.selectionOrder]
                };
            }""")
            assert displacement == {
                "childCount": 2,
                "vectorCount": 3,
                "shaftCount": 3,
                "headCount": 3,
                "flat": False,
                "stats": "3 atoms (index)",
                "selected": [0, 1],
                "selectionOrder": ["atom:0", "atom:1"],
            }

            assert page.locator("#displacement-max").inner_text() == f"0.8000 {unit}"
            assert page.locator("#displacement-mean-rms").inner_text().endswith(f" {unit}")
            assert page.locator("#displacement-thickness-value").inner_text() == f"0.08 {unit}"
            units = page.evaluate("""async () => {
                const describe = profile => window.v_aseAI.describe({profile});
                const structure = await describe('structure');
                const analysis = await describe('analysis');
                return [structure.units.length, analysis.units.length, analysis.analysis.displacement.units];
            }""")
            assert units == (["angstrom", "angstrom", "A"] if unit == "A" else [unit] * 3)

            open_editor_route(page, 'appearance')
            _open_panel(page, "cell-replication")
            page.fill("#super-x", "2")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.displacementCount === '6'"
            )
            page.fill("#translate-x", "1.0")
            page.fill("#translate-y", "-0.5")
            page.fill("#translate-z", "0.25")
            page.click("#btn-apply-translation")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.visualTranslation === '1.000000,-0.500000,0.250000'"
            )
            repeated = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const entries = app.renderer.displacementGroup.userData.entries;
                const preview = app.renderer.supercellGroup.children.find(
                    child => child.userData?.supercellCellPreview
                );
                return {
                    vizOnly: app.state.vizOnly,
                    physicalPositions: app.state.atoms.positions.map(position => [...position]),
                    translation: [...app.state.display.translation],
                    supercell: [...app.state.display.supercell],
                    atomGroup: app.renderer.atomMeshes.position.toArray(),
                    vectorGroup: app.renderer.displacementGroup.position.toArray(),
                    previewPosition: preview?.position.toArray(),
                    starts: entries.map(entry => entry.start),
                    offsets: entries.map(entry => entry.cellOffset),
                    vectors: entries.map(entry => entry.vector),
                    saved: app.designSettingsSnapshot().display,
                    inputs: ['translate-x', 'translate-y', 'translate-z'].map(
                        id => Number(document.getElementById(id).value)
                    )
                };
            }""")
            assert repeated["vizOnly"] is True
            np.testing.assert_allclose(repeated["physicalPositions"], second.positions)
            assert repeated["translation"] == pytest.approx([1.0, -0.5, 0.25])
            assert repeated["supercell"] == [2, 1, 1]
            assert repeated["atomGroup"] == pytest.approx([1.0, -0.5, 0.25])
            assert repeated["vectorGroup"] == pytest.approx([1.0, -0.5, 0.25])
            assert repeated["previewPosition"] == pytest.approx([0.0, 0.0, 0.0])
            np.testing.assert_allclose(repeated["starts"], [
                [0.2, 0.0, 0.0],
                [10.2, 0.0, 0.0],
                [1.4, 0.0, 0.0],
                [11.4, 0.0, 0.0],
                [2.8, 0.0, 0.0],
                [12.8, 0.0, 0.0],
            ])
            assert repeated["offsets"] == [
                [0, 0, 0], [1, 0, 0],
                [0, 0, 0], [1, 0, 0],
                [0, 0, 0], [1, 0, 0],
            ]
            np.testing.assert_allclose(repeated["vectors"], [
                [0.2, 0.0, 0.0], [0.2, 0.0, 0.0],
                [0.4, 0.0, 0.0], [0.4, 0.0, 0.0],
                [0.8, 0.0, 0.0], [0.8, 0.0, 0.0],
            ])
            assert repeated["saved"]["translation"] == pytest.approx([1.0, -0.5, 0.25])
            assert repeated["saved"]["translationMode"] == "cartesian"
            assert repeated["saved"]["supercell"] == [2, 1, 1]
            assert repeated["inputs"] == [1.0, -0.5, 0.25]

            open_editor_route(page, 'displacement')
            page.locator('[data-panel="displacement"] [data-editor-route="scene-vectors"]').click()
            page.select_option("#displacement-style", "2d")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.displacementGroup.userData.flat === true"
            )
            assert not console_errors
            browser.close()
    finally:
        editor.close()


def test_view_mode_visual_label_and_appearance_follow_stable_trajectory_indices():
    first = Atoms(
        "H3",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    second = first.copy()
    second.positions += [0.2, 0.1, 0.0]
    set_atom_labels(first, ["H_host"] * 3)
    set_atom_labels(second, ["H_host"] * 3)
    port = find_free_port()
    editor = view(
        [first, second],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.metadata?.trajectory_identity_compatible === true"
            )
            _expand_inspector(page)
            _select_structure_section(page, "appearance")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.selected = new Set([1]);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.fill("#selected-atom-label", "H_probe")
            page.locator("#selected-atom-label").press("Tab")
            page.select_option("#selected-atom-material", "metal")
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.symbols[1] === 'H_probe'
                    && app.atomMaterialPreset(1) === 'metal';
            }""")
            page.locator('.label-color-input[data-atom-label="H_probe"]').fill("#2a78c4")
            expand_appearance_rows(page)
            page.locator('.label-radius-input[data-atom-label="H_probe"]').fill("1.25")
            page.locator('.label-radius-input[data-atom-label="H_probe"]').press("Tab")
            page.wait_for_function(
                "window.__ASE_APP__.state.display.labelRadii.H_probe === 1.25"
            )
            assert page.locator(
                '.chemical-type-select[data-atom-label="H_probe"]'
            ).is_disabled()

            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.metadata.current_frame === 1
                    && app.state.atoms.symbols[1] === 'H_probe';
            }""")
            state = page.evaluate("""() => ({
                labels: window.__ASE_APP__.state.atoms.symbols,
                elements: window.__ASE_APP__.state.atoms.chemical_symbols,
                radius: window.__ASE_APP__.state.display.labelRadii.H_probe,
                color: window.__ASE_APP__.state.display.labelColors.H_probe,
                material: window.__ASE_APP__.atomMaterialPreset(1),
            })""")
            assert state == {
                "labels": ["H_host", "H_probe", "H_host"],
                "elements": ["H", "H", "H"],
                "radius": 1.25,
                "color": "#2a78c4",
                "material": "metal",
            }
            browser.close()
    finally:
        editor.close()


def test_selected_label_appearance_is_field_scoped_and_follows_trajectory():
    first = Atoms(
        "C3",
        positions=[[0.0, 0.0, 0.0], [1.3, 0.0, 0.0], [2.6, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    second = first.copy()
    second.positions += [0.15, 0.2, 0.0]
    set_atom_labels(first, ["C_site"] * 3)
    set_atom_labels(second, ["C_site"] * 3)
    port = find_free_port()
    editor = view(
        [first, second],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        show_bonds=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 860})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            _expand_inspector(page)
            _select_structure_section(page, "appearance")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(1);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.select_option("#selected-atom-material", "metal")
            page.fill("#selected-atom-color", "#33aa77")
            page.fill("#selected-atom-opacity", "0.30")
            page.locator("#selected-atom-radius-scale").evaluate("""element => {
                element.value = '1.50';
                element.dispatchEvent(new Event('input', {bubbles: true}));
            }""")
            assert page.locator("#selected-atom-update-bonds").is_checked()
            page.locator('#selected-atom-label').press('Tab')
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.display.labelMaterials.C_2 === 'metal'
                    && app.state.display.labelColors.C_2 === '#33aa77'
                    && app.state.display.labelOpacities.C_2 === 0.3
                    && app.renderer.atomVisualRadius(1) / app.renderer.atomVisualRadius(0) === 1.5
                    && app.renderer.bondEndpointOverride(1)?.material === 'metal'
                    && app.renderer.bondEndpointOverride(1)?.opacity === 0.3;
            }""")
            state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const left = app.renderer.bondSegmentsForPair(0, 1);
                const right = app.renderer.bondSegmentsForPair(1, 2);
                return {
                    labelColors: app.state.display.labelColors,
                    labelMaterials: app.state.display.labelMaterials,
                    atomKeys: {
                        colors: Object.keys(app.state.display.atomColors),
                        opacities: Object.keys(app.state.display.atomOpacities),
                        radii: Object.keys(app.state.display.atomRadiusScales),
                    },
                    radiusRatio: app.renderer.atomVisualRadius(1) / app.renderer.atomVisualRadius(0),
                    color: app.renderer.atomMeshByIndex.get(1).material.color.getHexString(),
                    opacity: app.renderer.atomMeshByIndex.get(1).material.opacity,
                    metalness: app.renderer.atomMeshByIndex.get(1).material.metalness,
                    leftBond: left.map(segment => ({
                        material: segment.appearance.material,
                        opacity: segment.appearance.opacity,
                    })),
                    rightBond: right.map(segment => ({
                        material: segment.appearance.material,
                        opacity: segment.appearance.opacity,
                    })),
                };
            }""")
            assert state["labelColors"].get("C_site") != "#33aa77"
            assert state["labelMaterials"].get("C_site", "standard") == "standard"
            assert state["atomKeys"] == {
                "colors": [],
                "opacities": [],
                "radii": [],
            }
            assert state["radiusRatio"] == pytest.approx(1.5)
            assert state["color"] == "33aa77"
            assert state["opacity"] == pytest.approx(0.3)
            assert state["metalness"] == pytest.approx(0.9)
            assert state["leftBond"] == [
                {"material": "standard", "opacity": pytest.approx(1.0)},
                {"material": "metal", "opacity": pytest.approx(0.3)},
            ]
            assert state["rightBond"] == [
                {"material": "metal", "opacity": pytest.approx(0.3)},
                {"material": "standard", "opacity": pytest.approx(1.0)},
            ]

            page.fill("#selected-atom-opacity", "0.60")
            page.locator('#selected-atom-label').press('Tab')
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("""() => {
                const display = window.__ASE_APP__.state.display;
                return display.labelOpacities.C_2 === 0.6
                    && display.labelMaterials.C_2 === 'metal'
                    && display.labelColors.C_2 === '#33aa77'
                    && display.labelRadii.C_2 / display.labelRadii.C_site === 1.5
                    && display.labelBondStyles.C_2?.material === 'metal'
                    && display.labelBondStyles.C_2?.opacity === 0.6;
            }""")
            page.uncheck("#selected-atom-update-bonds")
            page.select_option("#selected-atom-material", "rubber")
            page.locator('#selected-atom-label').press('Tab')
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("""() => {
                const display = window.__ASE_APP__.state.display;
                return display.labelMaterials.C_2 === 'rubber'
                    && display.labelBondStyles.C_2?.material === 'metal';
            }""")

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("window.__ASE_APP__.state.atoms.metadata.current_frame === 1")
            persisted = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const snapshot = app.designSettingsSnapshot().display;
                return {
                    material: app.state.display.labelMaterials.C_2,
                    opacity: app.renderer.atomVisualOpacity(1),
                    radiusScale: app.state.display.labelRadii.C_2 / app.state.display.labelRadii.C_site,
                    color: app.renderer.atomVisualColor(1),
                    snapshotColor: snapshot.labelColors.C_2,
                    snapshotBondMaterial: snapshot.labelBondStyles.C_2.material,
                };
            }""")
            assert persisted == {
                "material": "rubber",
                "opacity": pytest.approx(0.6),
                "radiusScale": pytest.approx(1.5),
                "color": "#33aa77",
                "snapshotColor": "#33aa77",
                "snapshotBondMaterial": "metal",
            }
            browser.close()
    finally:
        editor.close()


def test_shift_box_and_shift_select_all_invert_existing_selection():
    atoms = Atoms(
        "H4",
        positions=[[-1.2, -1.0, 0.0], [1.2, -1.0, 0.0], [-1.2, 1.0, 0.0], [1.2, 1.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1200, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4")
            # Mesh creation precedes removal of the startup overlay. A raw mouse
            # drag must start on the ready canvas, not on the still-visible loader.
            page.locator("#busy-overlay").wait_for(state="hidden")
            bounds = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(0);
                app.addSelectionReference(1);
                app.updateSelectionVisuals();
                app.updateUI();
                const points = [0, 1, 2, 3].map(index => (
                    app.renderer.projectWorldToClient(app.renderer.atomMeshByIndex.get(index).position)
                ));
                return {
                    left: Math.min(...points.map(point => point.x)) - 28,
                    right: Math.max(...points.map(point => point.x)) + 28,
                    top: Math.min(...points.map(point => point.y)) - 28,
                    bottom: Math.max(...points.map(point => point.y)) + 28,
                };
            }""")
            page.keyboard.down("Shift")
            page.mouse.move(bounds["left"], bounds["top"])
            page.mouse.down()
            page.mouse.move(bounds["right"], bounds["bottom"], steps=6)
            page.mouse.up()
            page.keyboard.up("Shift")
            page.wait_for_function("""() => (
                [...window.__ASE_APP__.state.selected].sort((a, b) => a - b).join(',') === '2,3'
            )""")

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Control+a")
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 4")
            page.keyboard.press("Shift+a")
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 0")
            page.keyboard.press("Control+a")
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 4")
            browser.close()
    finally:
        editor.close()


def test_view_supercell_instances_style_hide_warn_and_delete_base_once():
    atoms = Atoms(
        "C2",
        positions=[[0.0, 0.0, 0.0], [1.3, 0.0, 0.0]],
        cell=[6.0, 6.0, 6.0],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        show_bonds=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")
            initial = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.setSupercellInputs([3, 1, 1]);
                app.state.display.supercell = [3, 1, 1];
                app.renderer.setDisplayOptions(app.state.display);
                const positions = [];
                const matrix = new app.renderer.camera.matrixWorld.constructor();
                const point = new app.renderer.camera.position.constructor();
                app.renderer.supercellGroup.children.forEach(mesh => {
                    if (!mesh.userData?.supercellInstanced) return;
                    for (let id = 0; id < mesh.count; id++) {
                        const reference = app.renderer.supercellAtomReference(mesh, id);
                        mesh.getMatrixAt(id, matrix);
                        point.setFromMatrixPosition(matrix);
                        positions.push([reference.key, ...point.toArray()]);
                    }
                });
                positions.sort((a, b) => a[0].localeCompare(b[0]));
                return positions;
            }""")
            assert len(initial) == 4

            page.evaluate("window.__ASE_APP__.switchRuntimeMode(false)")
            page.wait_for_function("window.__ASE_APP__.state.vizOnly === false")
            edit_positions = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const positions = [];
                const matrix = new app.renderer.camera.matrixWorld.constructor();
                const point = new app.renderer.camera.position.constructor();
                app.renderer.supercellGroup.children.forEach(mesh => {
                    if (!mesh.userData?.supercellInstanced) return;
                    for (let id = 0; id < mesh.count; id++) {
                        const reference = app.renderer.supercellAtomReference(mesh, id);
                        mesh.getMatrixAt(id, matrix);
                        point.setFromMatrixPosition(matrix);
                        positions.push([reference.key, ...point.toArray()]);
                    }
                });
                positions.sort((a, b) => a[0].localeCompare(b[0]));
                return {
                    positions,
                    supercell: app.state.display.supercell,
                    opaque: app.renderer.supercellGroup.children
                        .filter(mesh => mesh.userData?.supercellInstanced)
                        .every(mesh => !mesh.material.transparent && mesh.material.opacity === 1),
                };
            }""")
            assert [row[0] for row in edit_positions["positions"]] == [
                row[0] for row in initial
            ]
            np.testing.assert_allclose(
                [row[1:] for row in edit_positions["positions"]],
                [row[1:] for row in initial],
                atol=1e-8,
            )
            assert edit_positions["supercell"] == [3, 1, 1]
            assert edit_positions["opaque"] is True

            edit_box_selection = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const rect = {
                    left: 0,
                    right: window.innerWidth,
                    top: 0,
                    bottom: window.innerHeight,
                };
                const references = app.selection.boxSelect(
                    rect,
                    app.renderer.atomMeshes,
                    app.renderer.camera,
                    app.renderer.supercellGroup,
                    true
                );
                app.clearAtomSelection();
                references.forEach(reference => app.addSelectionReference(reference));
                app.updateSelectionVisuals();
                const replicaOutline = app.renderer.replicaSelectionOutlines.children[0];
                return {
                    references: references.size,
                    base: [...app.state.selected].sort((a, b) => a - b),
                    replicas: [...app.state.replicaSelected.keys()],
                    order: [...app.state.selectionOrder],
                    primaryOutlines: app.renderer.selectionOutlines.children.length,
                    equivalentOutlines: replicaOutline?.count || 0,
                    equivalentMuted: replicaOutline?.userData?.muted === true,
                    equivalentOpacity: replicaOutline?.material?.opacity ?? null,
                    equivalentReferences: (replicaOutline?.userData?.references || [])
                        .map(reference => reference.key)
                        .sort(),
                };
            }""")
            assert edit_box_selection["references"] > 2
            assert edit_box_selection["base"] == [0, 1]
            assert edit_box_selection["replicas"] == []
            assert edit_box_selection["order"] == ["atom:0", "atom:1"]
            assert edit_box_selection["primaryOutlines"] == 2
            assert edit_box_selection["equivalentOutlines"] == 4
            assert edit_box_selection["equivalentMuted"] is True
            assert edit_box_selection["equivalentOpacity"] == pytest.approx(0.36)
            assert edit_box_selection["equivalentReferences"] == [
                "replica:0:-1,0,0",
                "replica:0:1,0,0",
                "replica:1:-1,0,0",
                "replica:1:1,0,0",
            ]

            page.evaluate("window.__ASE_APP__.switchRuntimeMode(true)")
            page.wait_for_function("window.__ASE_APP__.state.vizOnly === true")
            _expand_inspector(page)
            _select_structure_section(page, "appearance")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference({
                    kind: 'replica', index: 0, cellOffset: [1, 0, 0],
                    key: 'replica:0:1,0,0'
                });
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            assert page.evaluate("""() => ({
                base: [...window.__ASE_APP__.state.selected],
                replicas: [...window.__ASE_APP__.state.replicaSelected.keys()]
            })""") == {"base": [], "replicas": ["replica:0:1,0,0"]}
            page.fill('#selected-atom-label', 'C')
            page.select_option('#selected-atom-material', 'metal')
            page.locator('#selected-atom-label').press('Tab')
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("window.__ASE_APP__.atomMaterialPreset(0) === 'metal'")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                const replicasMatch = app.renderer.supercellGroup.children
                    .filter(mesh => mesh.userData?.supercellInstanced)
                    .filter(mesh => mesh.userData.atomIndices.includes(0))
                    .every(mesh => mesh.material.metalness > 0.85);
                return replicasMatch
                    && app.renderer.atomMeshByIndex.get(0).material.metalness > 0.85;
            }""")

            before_hide = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                const added = app.addSelectionReference({
                    kind: 'replica', index: 0, cellOffset: [1, 0, 0],
                    key: 'replica:0:1,0,0'
                });
                return {
                    added,
                    vizOnly: app.state.vizOnly,
                    supercell: app.state.display.supercell,
                    entries: app.selectionEntries().map(reference => reference.key),
                };
            }""")
            assert before_hide == {
                "added": True,
                "vizOnly": True,
                "supercell": [3, 1, 1],
                "entries": ["replica:0:1,0,0"],
            }
            page.evaluate("window.__ASE_APP__.deleteSelection()")
            hidden = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const hiddenMatrices = [];
                const visibleMatrices = [];
                app.renderer.supercellGroup.children.forEach(mesh => {
                    if (!mesh.userData?.supercellBonds) return;
                    mesh.userData.bondInstances.forEach((instance, id) => {
                        if (instance.segment.i !== 0 && instance.segment.j !== 0) return;
                        const values = Array.from(mesh.instanceMatrix.array.slice(id * 16, id * 16 + 15));
                        if (JSON.stringify(instance.cellOffset) === '[1,0,0]') hiddenMatrices.push(values);
                        if (JSON.stringify(instance.cellOffset) === '[-1,0,0]') visibleMatrices.push(values);
                    });
                });
                return {
                    keys: app.state.display.hiddenAtomReferences,
                    baseVisible: app.renderer.atomReferenceVisible(0),
                    hiddenVisible: app.renderer.atomReferenceVisible(0, [1, 0, 0]),
                    otherReplicaVisible: app.renderer.atomReferenceVisible(0, [-1, 0, 0]),
                    hiddenBondsZero: hiddenMatrices.length > 0 && hiddenMatrices.every(
                        values => values.every(value => Math.abs(value) < 1e-12)
                    ),
                    visibleBondsRemain: visibleMatrices.some(
                        values => values.some(value => Math.abs(value) > 1e-8)
                    ),
                };
            }""")
            assert hidden == {
                "keys": ["replica:0:1,0,0"],
                "baseVisible": True,
                "hiddenVisible": False,
                "otherReplicaVisible": True,
                "hiddenBondsZero": True,
                "visibleBondsRemain": True,
            }

            page.evaluate("""() => {
                window.__hiddenAnalysisPromise = window.__ASE_APP__.confirmAnalysisWithHiddenAtoms();
            }""")
            page.wait_for_selector('#modal-container:not(.hidden)')
            assert "complete ase structure" in page.locator('#modal-content').inner_text().lower()
            page.click('#modal-hidden-analysis-continue')
            assert page.evaluate("window.__hiddenAnalysisPromise") is True

            page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference({
                    kind: 'replica', index: 0, cellOffset: [-1, 0, 0],
                    key: 'replica:0:-1,0,0'
                });
                await window.v_aseAI.apply({operation: {name: 'delete-selection'}});
                window.__hiddenAnalysisPromise = app.confirmAnalysisWithHiddenAtoms();
            }""")
            page.wait_for_selector('#modal-container:not(.hidden)')
            page.click('#modal-hidden-analysis-edit')
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.vizOnly === false
                    && app.state.atoms.positions.length === 1
                    && app.state.display.hiddenAtomReferences.length === 0;
            }""")
            assert page.evaluate("window.__hiddenAnalysisPromise") is True
            assert len(editor.get_atoms()) == 1
            browser.close()
    finally:
        editor.close()


def test_view_mode_incompatible_trajectory_relabels_current_frame_and_opens_modal():
    first = Atoms(
        "H3",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    second = Atoms(
        "H2He",
        positions=[[0.2, 0.0, 0.0], [1.2, 0.0, 0.0], [2.2, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    set_atom_labels(first, ["H_host"] * 3)
    set_atom_labels(second, ["H_host", "H_host", "He_guest"])
    port = find_free_port()
    editor = view(
        [first, second],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.metadata?.trajectory_identity_compatible === false"
            )
            _expand_inspector(page)
            _select_structure_section(page, "appearance")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.selected = new Set([0]);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.fill("#selected-atom-label", "H_anchor")
            page.locator('#selected-atom-label').press('Tab')
            page.get_by_role('button', name='Apply to this frame').click()
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            assert page.evaluate('window.__ASE_APP__.state.atoms.symbols[0]') == 'H_anchor'

            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Alt+ArrowRight")
            page.wait_for_function("window.__ASE_APP__.state.atoms.metadata.current_frame === 1")
            assert page.evaluate("window.__ASE_APP__.state.atoms.symbols") == [
                "H_host", "H_host", "He_guest"
            ]
            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Alt+ArrowLeft")
            page.wait_for_function(
                "window.__ASE_APP__.state.atoms.metadata.current_frame === 0"
            )
            assert page.evaluate("window.__ASE_APP__.state.atoms.symbols") == [
                "H_anchor", "H_host", "H_host"
            ]
            browser.close()
    finally:
        editor.close()


def test_coordinate_reset_preserves_visual_translation_and_display_supercell():
    atoms = Atoms(
        "H2",
        positions=[[0.0, 0.0, 0.0], [0.75, 0.0, 0.0]],
        cell=[6.0, 7.0, 8.0],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")

            _expand_inspector(page)
            open_editor_route(page, 'appearance')
            _open_panel(page, "cell-replication")
            page.fill("#super-x", "2")
            page.fill("#super-y", "2")
            page.fill("#translate-x", "0.4")
            page.fill("#translate-y", "-0.2")
            page.fill("#translate-z", "0.1")
            page.click("#btn-apply-translation")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.visualTranslation === '0.400000,-0.200000,0.100000'"
            )

            open_document_menu(page, 'Edit')
            page.click('[data-editor-menu-action="reset-coordinates"]')
            page.wait_for_selector("#modal-confirm-action")
            assert "displayed replication" in page.locator("#modal-content").inner_text()
            assert "visual translation" in page.locator("#modal-content").inner_text()
            page.click("#modal-confirm-action")
            page.wait_for_function(
                "document.getElementById('busy-overlay').classList.contains('hidden')"
            )
            preserved = page.evaluate("""() => ({
                positions: window.__ASE_APP__.state.atoms.positions,
                supercell: window.__ASE_APP__.state.display.supercell,
                translation: window.__ASE_APP__.state.display.translation,
                atomGroup: window.__ASE_APP__.renderer.atomMeshes.position.toArray(),
                inputs: ['translate-x', 'translate-y', 'translate-z'].map(
                    id => Number(document.getElementById(id).value)
                ),
                superInputs: ['super-x', 'super-y', 'super-z'].map(
                    id => Number(document.getElementById(id).value)
                )
            })""")
            np.testing.assert_allclose(preserved["positions"], atoms.positions)
            assert preserved["supercell"] == [2, 2, 1]
            assert preserved["translation"] == pytest.approx([0.4, -0.2, 0.1])
            assert preserved["atomGroup"] == pytest.approx([0.4, -0.2, 0.1])
            assert preserved["inputs"] == [0.4, -0.2, 0.1]
            assert preserved["superInputs"] == [2, 2, 1]

            open_document_menu(page, 'Edit')
            page.click('[data-editor-menu-action="reset-all"]')
            page.wait_for_selector("#modal-confirm-action")
            page.click("#modal-confirm-action")
            page.wait_for_function(
                "document.getElementById('busy-overlay').classList.contains('hidden')"
            )
            reset = page.evaluate("""() => ({
                supercell: window.__ASE_APP__.state.display.supercell,
                translation: window.__ASE_APP__.state.display.translation,
                translationMode: window.__ASE_APP__.state.display.translationMode,
                inputs: ['translate-x', 'translate-y', 'translate-z'].map(
                    id => Number(document.getElementById(id).value)
                )
            })""")
            assert reset == {
                "supercell": [1, 1, 1],
                "translation": [0, 0, 0],
                "translationMode": "cartesian",
                "inputs": [0, 0, 0],
            }
            browser.close()
    finally:
        editor.close()


def test_rotate_direction_commensurate_snap_and_panel_focus_workflow():
    lattice = 2.46
    atoms = Atoms(
        "C4",
        scaled_positions=[
            [0.0, 0.0, 0.25],
            [1 / 3, 2 / 3, 0.25],
            [0.0, 0.0, 0.75],
            [2 / 3, 1 / 3, 0.75],
        ],
        cell=[
            [lattice, 0.0, 0.0],
            [0.5 * lattice, 0.5 * 3 ** 0.5 * lattice, 0.0],
            [0.0, 0.0, 18.0],
        ],
        pbc=[True, True, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4")

            canvas = page.locator('#app-viewport canvas')
            canvas.focus()
            page.keyboard.press('Control+a')
            page.wait_for_function("window.__ASE_APP__.state.selected.size === 4")

            # Tab navigates the open panel. Escape first hands the keyboard
            # back to the canvas, where another Escape toggles the inspector.
            page.keyboard.press('Tab')
            page.wait_for_function("!document.body.classList.contains('inspector-collapsed')")
            open_editor_route(page, 'transform')
            page.fill('#rotate-increment', '5')
            page.keyboard.press('Tab')
            assert not page.locator('body').evaluate(
                "element => element.classList.contains('inspector-collapsed')"
            )
            page.keyboard.press('Escape')
            assert page.evaluate("document.activeElement?.tagName") == 'CANVAS'
            assert not page.locator('body').evaluate("e => e.classList.contains('inspector-collapsed')")
            page.keyboard.press('Escape')
            page.wait_for_function("document.body.classList.contains('inspector-collapsed')")
            assert page.evaluate("document.activeElement?.tagName") == 'CANVAS'
            assert page.evaluate("window.__ASE_APP__.state.selected.size") == 4
            page.keyboard.press('Escape')
            page.wait_for_function("!document.body.classList.contains('inspector-collapsed')")
            assert page.evaluate("window.__ASE_APP__.state.selected.size") == 4
            page.keyboard.press('Escape')
            page.wait_for_function("document.body.classList.contains('inspector-collapsed')")
            assert page.evaluate("document.activeElement?.tagName") == 'CANVAS'
            aligned_reference = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const savedPositions = app.state.originalPositions;
                const savedPivot = app.transform.pivot.clone();
                app.state.originalPositions = [
                    [-4, -1, 0], [-4, 1, 0], [4, -1, 0], [4, 1, 0]
                ];
                app.transform.pivot.set(0, 0, 0);
                const result = app.rotationReferenceForSelection(
                    [0, 1, 2, 3],
                    new app.transform.pivot.constructor(0, 0, 1)
                );
                app.state.originalPositions = savedPositions;
                app.transform.pivot.copy(savedPivot);
                return result.reference.toArray();
            }""")
            assert abs(aligned_reference[0]) == pytest.approx(1.0, abs=1e-7)
            assert aligned_reference[1] == pytest.approx(0.0, abs=1e-7)
            assert aligned_reference[2] == pytest.approx(0.0, abs=1e-7)
            page.keyboard.press('r')
            assert page.evaluate("window.__ASE_APP__.transform.mode") == 'ROTATE'
            rotation_guide = page.evaluate("""() => {
                const guide = window.__ASE_APP__.transform.rotationGuideGroup;
                return {
                    visible: guide.visible,
                    roles: guide.children
                        .filter(child => child.visible)
                        .map(child => child.userData.rotationGuideRole)
                        .sort(),
                    angle: window.__ASE_APP__.transform.rotationGuide?.angle
                };
            }""")
            assert rotation_guide["visible"] is True
            assert rotation_guide["roles"] == ["axis", "current", "start"]
            assert rotation_guide["angle"] == pytest.approx(0.0)
            page.keyboard.press('Escape')

            # From +Z, free R and R+Z must apply the same visible clockwise
            # motion for the same clockwise pointer path.
            rotation = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                document.getElementById('rotate-increment').value = '0';
                app.readTransformSettings();
                app.alignViewToAxis('Z');
                const run = (axis) => {
                    app.enterTransformMode('ROTATE');
                    if (axis) app.transform.setAxis(axis, app.renderer.camera);
                    const pivot = app.state.rotationScreenPivot;
                    app.updateRotationFromPointer(pivot.x + 100, pivot.y);
                    app.updateRotationFromPointer(pivot.x, pivot.y + 100);
                    app.applyTransformPreview();
                    const positions = app.currentPositionsFromScene();
                    const angle = app.transform.rotationAngle;
                    const guideAngle = app.transform.rotationGuide?.angle;
                    app.cancelTransform();
                    return { positions, angle, guideAngle };
                };
                return { free: run(null), locked: run('Z') };
            }""")
            assert rotation["free"]["angle"] == pytest.approx(-math.pi / 2, abs=1e-5)
            assert rotation["locked"]["angle"] == pytest.approx(-math.pi / 2, abs=1e-5)
            assert rotation["free"]["guideAngle"] == pytest.approx(math.pi / 2, abs=1e-5)
            assert rotation["locked"]["guideAngle"] == pytest.approx(-math.pi / 2, abs=1e-5)
            assert np.asarray(rotation["free"]["positions"]) == pytest.approx(
                np.asarray(rotation["locked"]["positions"]), abs=1e-5
            )

            # Enable the cell-boundary search through the actual panel, then
            # run R+Z and wait for the backend result and rendered guide.
            canvas.focus()
            page.keyboard.press('Tab')
            open_editor_route(page, 'build-match')
            page.evaluate("window.__ASE_APP__.aiSelectIndices([0, 1])")
            page.wait_for_function("window.__ASE_APP__.state.selected.size === 2")
            page.check('#chk-commensurate-guide')
            page.locator('details.commensurate-advanced').evaluate(
                "element => { element.open = true; }"
            )
            page.check('#chk-commensurate-snap')
            page.keyboard.press('Escape')
            page.keyboard.press('r')
            page.keyboard.press('z')
            page.wait_for_function("window.__ASE_APP__.state.commensurateCandidates.length >= 60")
            page.wait_for_function("window.__ASE_APP__.renderer.commensurateGuideGroup.children.length > 0")
            page.wait_for_function("""window.__ASE_APP__.renderer.commensurateGuideGroup.children
                .some(object => object.isSprite)""")
            labels = page.evaluate("""() => window.__ASE_APP__.renderer.commensurateGuideGroup.children
                .filter(object => object.isSprite)
                .map(object => object.material.map.image.getContext('2d') ? object.userData : null)
                .length""")
            assert labels > 0
            page.wait_for_function(
                "document.getElementById('commensurate-status')?.textContent.includes('strain')"
            )
            candidate_status = page.locator('#commensurate-status').inner_text()
            assert 'strain' in candidate_status
            assert 'N=' in candidate_status

            # The expanded coincidence family now has a closer solution to
            # 21.2 degrees. Request the index-seven example explicitly below.
            assert page.evaluate("""window.__ASE_APP__.nearestCommensurateCandidate(
                21.2 * Math.PI / 180).targetAngleDeg""") == pytest.approx(21.1317522, abs=1e-5)
            snapped = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.transform.buffer = '21.79';
                app.transform.rotationAngle = app.renderer.THREE
                    ? app.renderer.THREE.MathUtils.degToRad(21.79)
                    : 21.79 * Math.PI / 180;
                app.applyTransformPreview();
                return {
                    candidate: app.state.commensurateSnappedCandidate,
                    readout: app.state.transformReadout,
                    sprites: app.renderer.commensurateGuideGroup.children.filter(object => object.isSprite).length,
                    rotationGuideAngle: app.transform.rotationGuide?.angle,
                    rotationGuideRoles: app.transform.rotationGuideGroup.children
                        .filter(child => child.visible)
                        .map(child => child.userData.rotationGuideRole)
                        .sort(),
                    candidateRays: app.renderer.commensurateGuideGroup.children
                        .filter(object => object.userData?.commensurateCandidate).length,
                    baselineRays: app.renderer.commensurateGuideGroup.children
                        .filter(object => (
                            object.isLine && !object.userData?.commensurateCandidate
                        )).length
                };
            }""")
            assert snapped["candidate"]["targetAngleDeg"] == pytest.approx(21.7867893, abs=1e-5)
            assert "MATCH" in snapped["readout"]
            assert snapped["sprites"] > 0
            assert snapped["rotationGuideAngle"] == pytest.approx(
                math.radians(21.7867893), abs=1e-5
            )
            assert snapped["rotationGuideRoles"] == ["axis", "current", "start"]
            assert snapped["candidateRays"] > 0
            assert snapped["baselineRays"] == 0
            assert '21.79 deg' in page.locator('#cmd-val').inner_text()
            assert page.locator('#commensurate-candidates-readout').is_visible()
            assert page.locator('#commensurate-candidates-values .commensurate-candidate-chip').count() >= 3
            assert '21.79 deg' in page.locator(
                '#commensurate-candidates-values .commensurate-candidate-chip.active'
            ).inner_text()
            # The snapped model/readout is immediate; its common-cell vectors
            # are prepared asynchronously. Wait for that same angle's result.
            page.wait_for_function("""() => {
                const a=window.__ASE_APP__;
                return Math.abs(Number(a.state.commensurateProposal?.context.displayAngleDeg)-21.7867893)<1e-5
                    && document.getElementById('commensurate-status').textContent.startsWith('Snapped: 21.786789 deg');
            }""")
            assert page.locator('#commensurate-status').inner_text().startswith('Snapped: 21.786789 deg')

            unsnapped = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.commensurateSnap = false;
                app.transform.buffer = '21.2';
                app.transform.rotationAngle = 21.2 * Math.PI / 180;
                app.applyTransformPreview();
                return {
                    candidate: app.state.commensurateSnappedCandidate,
                    readout: app.state.transformReadout
                };
            }""")
            assert unsnapped["candidate"] is None
            assert unsnapped["readout"].startswith('21.20 deg')
            page.keyboard.press('Escape')

            # The toolbar icon follows the supplied matte-sphere / lit-sphere
            # visual states rather than the former flashlight glyph.
            assert page.locator('#btn-lighting-toggle .render-sphere-off').count() == 1
            assert page.locator('#btn-lighting-toggle .render-sphere-on').count() == 1
            palette = page.evaluate("""() => {
                const sample = document.createElement('div');
                sample.style.background = 'var(--field)';
                document.body.appendChild(sample);
                const result = {
                    field: getComputedStyle(sample).backgroundColor,
                    calculator: getComputedStyle(document.getElementById('calc-device')).backgroundColor,
                    offHighlight: getComputedStyle(document.querySelector('.render-stop-off-highlight')).stopColor,
                    onLight: getComputedStyle(document.querySelector('.render-stop-on-light')).stopColor,
                    onHighlight: getComputedStyle(document.querySelector('.render-stop-on-highlight')).stopColor
                };
                sample.remove();
                return result;
            }""")
            assert palette["calculator"] == palette["field"]
            assert palette["offHighlight"] == "rgb(195, 204, 200)"
            assert palette["onLight"] == "rgb(138, 229, 211)"
            assert palette["onHighlight"] == "rgb(255, 240, 196)"
            click_view_control(page, '#btn-lighting-toggle')
            page.select_option('#lighting-mode', 'studio-shadow')
            page.wait_for_function("document.getElementById('lighting-widget').dataset.mode === 'studio-shadow'")
            assert page.locator('.render-sphere-on').evaluate("element => getComputedStyle(element).display") == 'block'
            assert page.locator('.render-sphere-shadow').evaluate("element => getComputedStyle(element).display") == 'block'
            browser.close()
    finally:
        editor.close()


def test_commensurate_common_cell_preview_has_core_halo_boundary_bonds_and_can_be_applied():
    lattice = 2.46
    atoms = Atoms(
        "C4",
        scaled_positions=[
            [0.0, 0.0, 0.25],
            [1 / 3, 2 / 3, 0.25],
            [0.0, 0.0, 0.75],
            [2 / 3, 1 / 3, 0.75],
        ],
        cell=[
            [lattice, 0.0, 0.0],
            [0.5 * lattice, 0.5 * 3 ** 0.5 * lattice, 0.0],
            [0.0, 0.0, 18.0],
        ],
        pbc=[True, True, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4")

            _expand_inspector(page)
            open_editor_route(page, 'build-match')
            assert not page.is_checked('#chk-commensurate-guide')
            camera_before = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.camera.position.toArray(),
                target: window.__ASE_APP__.renderer.controls.target.toArray(),
                pixelsPerAngstrom: window.__ASE_APP__.renderer.currentPixelsPerAngstrom()
            })""")
            page.check('#chk-commensurate-guide')
            page.wait_for_function("window.__ASE_APP__.state.commensurateCandidates.length >= 60")
            page.wait_for_function("document.getElementById('commensurate-status').textContent.includes('Select the guest layer')")
            host_only = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const group = app.renderer.commensurateSupercellGroup.children;
                return {
                    atoms: Number(app.renderer.domElement.dataset.commensuratePreviewAtoms),
                    hostGrid: group.filter(child => child.userData?.commensurateHostPrimitiveGrid).length,
                    guestGrid: group.filter(child => child.userData?.commensurateGuestPrimitiveGrid).length,
                    hostVectors: group.filter(child => child.userData?.commensurateHostPrimitiveVector).length,
                    guestVectors: group.filter(child => child.userData?.commensurateGuestPrimitiveVector).length,
                    hostColor: group.find(child => child.userData?.commensurateHostPrimitiveGrid)
                        ?.material?.color?.getHexString(),
                    commonCell: group.filter(child => child.userData?.commensurateSuggestedCell).length,
                    status: document.getElementById('commensurate-status').textContent,
                    camera: {
                        position: app.renderer.camera.position.toArray(),
                        target: app.renderer.controls.target.toArray(),
                        pixelsPerAngstrom: app.renderer.currentPixelsPerAngstrom()
                    }
                };
            }""")
            assert host_only["atoms"] == 0
            assert host_only["hostGrid"] == 1
            assert host_only["guestGrid"] == 0
            assert host_only["hostVectors"] == 2
            assert host_only["guestVectors"] == 0
            assert host_only["hostColor"] == "161a1d"
            assert host_only["commonCell"] == 0
            assert "Select the guest layer" in host_only["status"]
            np.testing.assert_allclose(host_only["camera"]["position"], camera_before["position"])
            np.testing.assert_allclose(host_only["camera"]["target"], camera_before["target"])
            assert host_only["camera"]["pixelsPerAngstrom"] == pytest.approx(
                camera_before["pixelsPerAngstrom"], rel=1e-4
            )

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(0);
                app.addSelectionReference(1);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.wait_for_function("window.__ASE_APP__.state.commensurateProposal?.data?.preview")
            cells_only = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const group = app.renderer.commensurateSupercellGroup.children;
                return {
                    atoms: Number(app.renderer.domElement.dataset.commensuratePreviewAtoms),
                    hostGrid: group.filter(child => child.userData?.commensurateHostPrimitiveGrid).length,
                    guestGrid: group.filter(child => child.userData?.commensurateGuestPrimitiveGrid).length,
                    hostVectors: group.filter(child => child.userData?.commensurateHostPrimitiveVector).length,
                    guestVectors: group.filter(child => child.userData?.commensurateGuestPrimitiveVector).length,
                    guestColor: group.find(child => child.userData?.commensurateGuestPrimitiveGrid)
                        ?.material?.color?.getHexString(),
                    hostCell: group.filter(child => child.userData?.commensurateHostCell).length,
                    guestCell: group.filter(child => child.userData?.commensurateGuestCell).length,
                    commonCell: group.filter(child => child.userData?.commensurateSuggestedCell).length,
                    matchResolved: Boolean(app.state.commensurateProposal?.data?.match_resolved),
                    parentFixed: app.state.commensurateProposal?.data?.preview?.parent_lattices_fixed,
                    hostGridShape: app.state.commensurateProposal?.data?.preview?.host_grid_shape,
                    guestGridShape: app.state.commensurateProposal?.data?.preview?.guest_grid_shape,
                    hostGridOrigins: app.state.commensurateProposal?.data?.preview
                        ?.host_grid_lattice_origins,
                    guestOffset: app.state.commensurateProposal?.data?.preview?.guest_offset,
                    selectionOutlinesVisible: app.renderer.selectionOutlines.visible,
                    showAtomsChecked: document.getElementById('chk-commensurate-show-atoms')
                        ?.checked,
                    proposalVisible: !document.getElementById('commensurate-supercell-proposal')
                        ?.classList.contains('hidden'),
                    camera: {
                        position: app.renderer.camera.position.toArray(),
                        target: app.renderer.controls.target.toArray(),
                        pixelsPerAngstrom: app.renderer.currentPixelsPerAngstrom()
                    }
                };
            }""")
            assert cells_only["atoms"] == 0
            assert cells_only["hostGrid"] == 1
            assert cells_only["guestGrid"] == 1
            assert cells_only["hostVectors"] == 2
            assert cells_only["guestVectors"] == 2
            assert cells_only["guestColor"] == "f58220"
            assert cells_only["hostCell"] == 1
            assert cells_only["guestCell"] == 1
            assert cells_only["commonCell"] == 0
            assert cells_only["matchResolved"] is False
            assert cells_only["parentFixed"] is True
            assert cells_only["hostGridShape"] == cells_only["guestGridShape"]
            np.testing.assert_allclose(cells_only["guestOffset"][:2], [0.0, 0.0], atol=0.0)
            assert cells_only["selectionOutlinesVisible"] is False
            assert cells_only["showAtomsChecked"] is False
            assert cells_only["proposalVisible"] is False
            np.testing.assert_allclose(cells_only["camera"]["position"], camera_before["position"])
            np.testing.assert_allclose(cells_only["camera"]["target"], camera_before["target"])
            assert cells_only["camera"]["pixelsPerAngstrom"] == pytest.approx(
                camera_before["pixelsPerAngstrom"], rel=1e-4
            )
            page.locator('details.commensurate-advanced').evaluate(
                "element => { element.open = true; }"
            )
            page.check('#chk-commensurate-show-atoms')
            page.wait_for_function("""() =>
                Number(window.__ASE_APP__.renderer.domElement.dataset.commensuratePreviewAtoms) > 0
            """)
            unmatched_atoms = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    renderedAtoms: Number(
                        app.renderer.domElement.dataset.commensuratePreviewAtoms
                    ),
                    renderedBonds: Number(
                        app.renderer.domElement.dataset.commensuratePreviewBonds
                    ),
                    commonCell: app.renderer.commensurateSupercellGroup.children.filter(
                        child => child.userData?.commensurateSuggestedCell
                    ).length,
                    matchResolved: Boolean(
                        app.state.commensurateProposal?.data?.match_resolved
                    ),
                    showAtomsChecked: document.getElementById(
                        'chk-commensurate-show-atoms'
                    )?.checked,
                };
            }""")
            assert unmatched_atoms["renderedAtoms"] > 0
            assert unmatched_atoms["renderedBonds"] > 0
            assert unmatched_atoms["commonCell"] == 0
            assert unmatched_atoms["matchResolved"] is False
            assert unmatched_atoms["showAtomsChecked"] is True
            page.check('#chk-commensurate-snap')
            page.fill('#commensurate-max-area', '16')
            page.keyboard.press('Escape')

            canvas = page.locator('#app-viewport canvas')
            canvas.focus()
            page.keyboard.press('r')
            page.keyboard.press('z')
            page.wait_for_function("window.__ASE_APP__.state.commensurateCandidates.length >= 60")
            page.keyboard.type('21.79')
            page.wait_for_function("Math.abs(window.__ASE_APP__.state.commensurateSnappedCandidate?.targetAngleDeg - 21.78678931) < 1e-5")
            page.keyboard.press('Enter')
            page.evaluate("async () => await window.__ASE_APP__.pendingApply")
            page.wait_for_function("window.__ASE_APP__.state.commensurateProposal?.data?.preview?.core_atom_count === 28")

            preview = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const proposal = app.state.commensurateProposal.data;
                const atomMeshes = app.renderer.commensurateSupercellGroup.children
                    .filter(child => child.userData?.commensuratePreviewAtoms);
                const bounds = app.renderer.commensuratePreviewBounds(proposal.preview);
                const projected = app.renderer.boxCorners(bounds)
                    .map(point => point.project(app.renderer.camera));
                return {
                    baseAtomsVisible: app.renderer.atomMeshes.visible,
                    area: proposal.candidate.area_ratio,
                    notation: proposal.candidate.target_notation,
                    coreAtomCount: proposal.preview.core_atom_count,
                    previewAtomCount: proposal.preview.preview_atom_count,
                    padding: proposal.preview.padding_cells,
                    renderedAtoms: Number(app.renderer.domElement.dataset.commensuratePreviewAtoms),
                    renderedBonds: Number(app.renderer.domElement.dataset.commensuratePreviewBonds),
                    components: atomMeshes.map(child => child.userData.commensurateComponent).sort(),
                    coreRows: atomMeshes.reduce(
                        (sum, child) => sum + Number(child.userData.commensurateCoreRows || 0),
                        0
                    ),
                    haloRows: atomMeshes.reduce(
                        (sum, child) => sum + Number(child.userData.commensurateHaloRows || 0),
                        0
                    ),
                    opacities: atomMeshes.map(child => child.material.opacity),
                    suggestedCellEdges: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateSuggestedCell).length,
                    maxNdcX: Math.max(...projected.map(point => Math.abs(point.x))),
                    maxNdcY: Math.max(...projected.map(point => Math.abs(point.y))),
                    cameraSnapshot: Boolean(app.renderer.commensurateCameraSnapshot),
                    atomCountBeforeApply: app.state.atoms.positions.length,
                    showAtomsChecked: document.getElementById(
                        'chk-commensurate-show-atoms'
                    )?.checked,
                    parentFixed: proposal.preview.parent_lattices_fixed,
                    hostGridShape: proposal.preview.host_grid_shape,
                    guestGridShape: proposal.preview.guest_grid_shape,
                    hostGridOrigins: proposal.preview.host_grid_lattice_origins
                };
            }""")
            assert preview["baseAtomsVisible"] is False
            assert preview["area"] == 7
            assert "√7 × √7" in preview["notation"]
            assert preview["coreAtomCount"] == 28
            assert preview["previewAtomCount"] > preview["coreAtomCount"]
            assert preview["padding"] >= 2
            assert preview["renderedAtoms"] == preview["previewAtomCount"]
            assert preview["renderedBonds"] > 0
            assert preview["components"] == ["reference", "rotating"]
            assert preview["coreRows"] == preview["coreAtomCount"]
            assert preview["haloRows"] > 0
            assert all(opacity == pytest.approx(1.0) for opacity in preview["opacities"])
            assert preview["suggestedCellEdges"] == 1
            assert preview["parentFixed"] is True
            assert preview["hostGridShape"] == cells_only["hostGridShape"]
            assert preview["guestGridShape"] == cells_only["guestGridShape"]
            assert preview["hostGridOrigins"] == cells_only["hostGridOrigins"]
            assert preview["cameraSnapshot"] is True
            assert preview["atomCountBeforeApply"] == 4
            assert preview["showAtomsChecked"] is True

            assert page.evaluate("window.__ASE_APP__.editorRoute") == 'transform'
            open_editor_route(page, 'build-match')
            assert page.locator('#commensurate-supercell-proposal').is_visible()
            assert not page.locator('#btn-apply-commensurate-cell').is_disabled()
            page.click('#btn-apply-commensurate-cell')
            page.wait_for_function("window.__ASE_APP__.state.atoms.positions.length === 28")
            page.wait_for_function("window.__ASE_APP__.renderer.atomMeshByIndex.size === 28")
            applied = page.evaluate("""() => ({
                preview: window.__ASE_APP__.state.commensurateProposal,
                atomCount: window.__ASE_APP__.state.atoms.positions.length,
                cell: window.__ASE_APP__.state.atoms.cell,
                baseVisible: window.__ASE_APP__.renderer.atomMeshes.visible,
                supercell: window.__ASE_APP__.state.display.supercell,
                camera: {
                    position: window.__ASE_APP__.renderer.camera.position.toArray(),
                    target: window.__ASE_APP__.renderer.controls.target.toArray(),
                    pixelsPerAngstrom: window.__ASE_APP__.renderer.currentPixelsPerAngstrom()
                }
            })""")
            assert applied["preview"] is None
            assert applied["atomCount"] == 28
            assert applied["baseVisible"] is True
            assert applied["supercell"] == [1, 1, 1]
            np.testing.assert_allclose(applied["camera"]["position"], camera_before["position"])
            np.testing.assert_allclose(applied["camera"]["target"], camera_before["target"])
            assert applied["camera"]["pixelsPerAngstrom"] == pytest.approx(
                camera_before["pixelsPerAngstrom"], rel=1e-4
            )
            assert abs(np.linalg.det(np.asarray(applied["cell"]))) == pytest.approx(
                7 * abs(np.linalg.det(np.asarray(atoms.cell.array))),
                rel=1e-7,
            )
            browser.close()
    finally:
        editor.close()


def test_ai_can_rotate_to_preview_and_materialize_a_bounded_commensurate_cell():
    lattice = 2.46
    atoms = Atoms(
        "C4",
        scaled_positions=[
            [0.0, 0.0, 0.25],
            [1 / 3, 2 / 3, 0.25],
            [0.0, 0.0, 0.75],
            [2 / 3, 1 / 3, 0.75],
        ],
        cell=[
            [lattice, 0.0, 0.0],
            [0.5 * lattice, 0.5 * 3 ** 0.5 * lattice, 0.0],
            [0.0, 0.0, 18.0],
        ],
        pbc=[True, True, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.v_aseAI && window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4")

            proposal = page.evaluate("""async () => {
                const capabilities = await window.v_aseAI.capabilities();
                const state = await window.v_aseAI.apply({
                    operation: {
                        name: 'rotate-to-commensurate',
                        indices: [0, 1],
                        axis: 'Z',
                        angleDeg: 21.2,
                        pivot: 'com',
                        strainTolerance: 0.01,
                        maxIndex: 32,
                        maxAreaRatio: 16,
                        maxAngleDifferenceDeg: 2,
                        showAtoms: true,
                        applyConstraints: true
                    }
                });
                return {capabilities, state};
            }""")
            assert {
                "rotate-to-commensurate",
                "apply-commensurate-cell",
                "dismiss-commensurate-cell",
            }.issubset(proposal["capabilities"]["operations"])
            commensurate = proposal["state"]["analysis"]["commensurateProposal"]
            assert commensurate["candidate"]["area_ratio"] == 7
            assert "√7 × √7" in commensurate["candidate"]["target_notation"]
            assert commensurate["coreAtomCount"] == 28
            assert commensurate["previewAtomCount"] > 28
            assert commensurate["paddingCells"] >= 2
            assert commensurate["materializationSupported"] is True

            applied = page.evaluate("""async () => await window.v_aseAI.apply({
                operation: 'apply-commensurate-cell'
            })""")
            assert applied["atomCount"] == 28
            assert applied["analysis"]["commensurateProposal"] is None
            assert abs(np.linalg.det(np.asarray(applied["cell"]))) == pytest.approx(
                7 * abs(np.linalg.det(np.asarray(atoms.cell.array))),
                rel=1e-7,
            )
            browser.close()
    finally:
        editor.close()


def test_host_guest_commensurate_and_registry_map_complete_in_one_live_document(
    tmp_path,
    monkeypatch,
):
    lattice = 2.46
    host_cell = np.asarray([
        [lattice, 0.0, 0.0],
        [0.5 * lattice, 0.5 * 3 ** 0.5 * lattice, 0.0],
        [0.0, 0.0, 18.0],
    ])
    guest_cell = host_cell.copy()
    guest_cell[:2] *= 2.50 / 2.46
    host = Atoms(
        "C2",
        positions=[[0, 0, 0], [1.23, 0.71014083, 0]],
        cell=host_cell,
        pbc=[True, True, False],
    )
    guest = Atoms(
        "BN",
        positions=[[0, 0, 0], [1.25, 0.72168784, 0]],
        cell=guest_cell,
        pbc=[True, True, False],
    )
    set_atom_labels(guest, ["B_guest", "N_guest"])
    write(tmp_path / "hbn-guest.extxyz", guest)
    monkeypatch.chdir(tmp_path)

    port = find_free_port()
    editor = view(
        host,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.v_aseAI && window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2"
            )

            cells_only = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'load-commensurate-guest',
                        path: 'hbn-guest.extxyz',
                        strainTolerance: 0.02,
                        maxAreaRatio: 4,
                        angleDeg: 0,
                        showAtoms: false
                    }
                });
                const app = window.__ASE_APP__;
                const state = await window.v_aseAI.describe();
                return {
                    state,
                    proposal: app.state.commensurateProposal?.data,
                    hostCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateHostCell).length,
                    guestCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateGuestCell).length,
                    commonCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateSuggestedCell).length,
                    hostGrid: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateHostPrimitiveGrid).length,
                    guestGrid: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateGuestPrimitiveGrid).length,
                    hostVectors: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateHostPrimitiveVector).length,
                    guestVectors: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateGuestPrimitiveVector).length,
                    previewAtoms: Number(app.renderer.domElement.dataset.commensuratePreviewAtoms),
                    selectionOutlinesVisible: app.renderer.selectionOutlines.visible,
                    showAtomsChecked: document.getElementById('chk-commensurate-show-atoms')
                        ?.checked,
                    gap: Number(document.getElementById('commensurate-guest-gap').value),
                    modeControlType: document.getElementById('commensurate-mode').type,
                    plotReady: Boolean(document.querySelector('#commensurate-plot .plotly')),
                    plot: (() => {
                        const plot = document.querySelector('#commensurate-plot');
                        return {
                            type: plot?.data?.[0]?.type,
                            layers: (plot?.data || []).filter(
                                trace => trace.meta?.role === 'area-layer'
                            ).length,
                            roles: (plot?.data || [])
                                .map(trace => trace.meta?.role)
                                .filter(Boolean),
                            projection: plot?.layout?.scene?.camera?.projection?.type,
                            eye: plot?.layout?.scene?.camera?.eye,
                            aspect: plot?.layout?.scene?.aspectratio
                        };
                    })()
                };
            }""")
            assert cells_only["state"]["analysis"]["commensurate"]["mode"] == "host-guest"
            assert cells_only["state"]["analysis"]["commensurate"]["guest"]["natoms"] == 2
            assert cells_only["proposal"]["preview"]["include_atoms"] is False
            assert cells_only["proposal"]["candidate"]["host_area_ratio"] == 1
            assert cells_only["proposal"]["candidate"]["guest_area_ratio"] == 1
            assert cells_only["proposal"]["candidate"]["total_atom_count"] == 4
            assert cells_only["hostCells"] == 1
            assert cells_only["guestCells"] == 1
            assert cells_only["commonCells"] == 1
            assert cells_only["hostGrid"] == 1
            assert cells_only["guestGrid"] == 1
            assert cells_only["hostVectors"] == 2
            assert cells_only["guestVectors"] == 2
            assert cells_only["previewAtoms"] == 0
            assert cells_only["selectionOutlinesVisible"] is False
            assert cells_only["showAtomsChecked"] is False
            assert cells_only["gap"] == pytest.approx(3.0)
            np.testing.assert_allclose(
                cells_only["proposal"]["preview"]["guest_offset"][:2],
                [0.0, 0.0],
                atol=0.0,
            )
            assert cells_only["proposal"]["preview"]["guest_offset"][2] == pytest.approx(3.0)
            assert cells_only["modeControlType"] == "hidden"
            assert cells_only["plotReady"] is True
            assert cells_only["plot"]["type"] == "surface"
            assert "angle-area-floor" in cells_only["plot"]["roles"]
            assert "candidate-stems" not in cells_only["plot"]["roles"]
            assert "exact-symmetry-periods" in cells_only["plot"]["roles"]
            assert "commensurate-candidates" in cells_only["plot"]["roles"]
            assert "current-angle-plane" in cells_only["plot"]["roles"]
            assert cells_only["plot"]["projection"] == "perspective"
            assert cells_only["plot"]["eye"]["y"] < -1.0
            assert cells_only["plot"]["aspect"]["x"] > cells_only["plot"]["aspect"]["y"]
            assert cells_only["plot"]["aspect"]["x"] > cells_only["plot"]["aspect"]["z"]
            assert page.locator("#commensurate-plot-view").is_visible()
            assert page.locator("#btn-analysis-export").get_attribute("aria-label") == (
                "Save graph data as CSV"
            )

            page.select_option("#commensurate-plot-view", "stradi-2d")
            page.wait_for_function("""() => {
                const plot = document.querySelector('#commensurate-plot');
                return plot?.data?.[0]?.type === 'scatter';
            }""")
            paper_projection = page.evaluate("""() => {
                const plot = document.querySelector('#commensurate-plot');
                return {
                    x: plot.data[0].x[0],
                    y: plot.data[0].y[0],
                    view: document.getElementById('commensurate-plot-view').value,
                    xTitle: typeof plot.layout.xaxis?.title === 'string'
                        ? plot.layout.xaxis.title
                        : plot.layout.xaxis?.title?.text,
                    yTitle: typeof plot.layout.yaxis?.title === 'string'
                        ? plot.layout.yaxis.title
                        : plot.layout.yaxis?.title?.text
                };
            }""")
            assert paper_projection["view"] == "stradi-2d"
            assert paper_projection["xTitle"] == "mean |strain| / %"
            assert paper_projection["yTitle"] == "atoms in common cell"
            assert paper_projection["x"] >= 0
            assert paper_projection["y"] == 4
            assert page.locator("#commensurate-plot .xtitle").text_content() == "mean |strain| / %"
            assert page.locator("#commensurate-plot .ytitle").text_content() == "atoms in common cell"

            atom_preview = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'calculate-commensurate',
                        mode: 'host-guest',
                        strainTolerance: 0.02,
                        maxAreaRatio: 4,
                        angleDeg: 0,
                        gap: 4.25,
                        showAtoms: true
                    }
                });
                const app = window.__ASE_APP__;
                const csv = await window.v_aseAI.export({format: 'commensurate-csv'});
                const preview = app.state.commensurateProposal?.data?.preview;
                const pairs = app.renderer.commensuratePreviewBondPairs(preview);
                const components = preview?.components || [];
                return {
                    previewAtoms: Number(app.renderer.domElement.dataset.commensuratePreviewAtoms),
                    previewBonds: Number(app.renderer.domElement.dataset.commensuratePreviewBonds),
                    gap: Number(document.getElementById('commensurate-guest-gap').value),
                    guestOffset: app.state.commensurateProposal?.data?.preview?.guest_offset,
                    crossComponentBonds: pairs.filter(
                        ([first, second]) => components[first] !== components[second]
                    ).length,
                    hostBonds: pairs.filter(
                        ([first, second]) => components[first] === 'host'
                            && components[second] === 'host'
                    ).length,
                    guestBonds: pairs.filter(
                        ([first, second]) => components[first] === 'guest'
                            && components[second] === 'guest'
                    ).length,
                    csv: atob(csv.dataUrl.split(',')[1])
                };
            }""")
            # A matched preview contains exactly the atoms that Apply will keep.
            assert atom_preview["previewAtoms"] == 4
            open_editor_route(page, "build-match")
            preview_mode = page.locator("#commensurate-preview-mode")
            assert preview_mode.input_value() == "matched"
            preview_mode.select_option("original")
            page.wait_for_function("""() => {
                const data = window.__ASE_APP__.state.commensurateProposal?.data;
                return data?.preview?.preview_mode === 'original'
                    && data.materialization_supported === false
                    && Number(window.__ASE_APP__.renderer.domElement.dataset.commensuratePreviewAtoms) > 4;
            }""")
            preview_mode.select_option("matched")
            page.wait_for_function("""() => {
                const data = window.__ASE_APP__.state.commensurateProposal?.data;
                return data?.preview?.preview_mode === 'matched'
                    && data.materialization_supported === true
                    && Number(window.__ASE_APP__.renderer.domElement.dataset.commensuratePreviewAtoms) === 4;
            }""")
            assert atom_preview["previewBonds"] > 0
            assert atom_preview["gap"] == pytest.approx(4.25)
            assert atom_preview["guestOffset"][2] == pytest.approx(4.25)
            assert atom_preview["crossComponentBonds"] == 0
            assert atom_preview["hostBonds"] > 0
            assert atom_preview["guestBonds"] > 0
            assert "10.1016/j.cpc.2015.08.038" in atom_preview["csv"]
            assert "host_matrix" in atom_preview["csv"]
            assert "mean_absolute_strain" in atom_preview["csv"]
            assert "total_atom_count" in atom_preview["csv"]

            analyzed = page.evaluate("""async () => {
                await window.v_aseAI.apply({mode: 'edit'});
                await window.v_aseAI.apply({operation: 'apply-commensurate-cell'});
                await window.v_aseAI.apply({
                    operation: {
                        name: 'calculate-registry-map',
                        indices: [2, 3],
                        metric: 'short-contact',
                        gridX: 8,
                        gridY: 6
                    }
                });
                const state = await window.v_aseAI.describe();
                const csv = await window.v_aseAI.export({format: 'registry-csv'});
                const app = window.__ASE_APP__;
                return {
                    state,
                    csv: atob(csv.dataUrl.split(',')[1]),
                    plotReady: Boolean(document.querySelector('#registry-plot .plotly')),
                    activePlot: app.state.activeAnalysisPlot,
                    plotDomain: {
                        xRange: document.getElementById('registry-plot')?.layout?.xaxis?.range,
                        yRange: document.getElementById('registry-plot')?.layout?.yaxis?.range,
                        xConstraint: document.getElementById('registry-plot')?.layout?.xaxis?.constrain,
                        yConstraint: document.getElementById('registry-plot')?.layout?.yaxis?.constrain,
                        yScaleAnchor: document.getElementById('registry-plot')?.layout?.yaxis?.scaleanchor,
                        traceRoles: (document.getElementById('registry-plot')?.data || [])
                            .map(trace => trace.meta?.role)
                    },
                    exportLabel: document.getElementById('btn-analysis-export')?.getAttribute('aria-label')
                };
            }""")
            assert analyzed["state"]["atomCount"] == 4
            registry = analyzed["state"]["analysis"]["registryMap"]
            assert registry["grid"] == [8, 6]
            assert registry["selectedIndices"] == [2, 3]
            assert registry["periodicAxes"] == [0, 1]
            assert analyzed["plotReady"] is True
            assert page.locator("#registry-plot .xtitle").text_content() == "plane x / Å"
            assert page.locator("#registry-plot .ytitle").text_content() == "plane y / Å"
            assert page.locator("#registry-plot .cbtitle").text_content() == page.evaluate("window.__ASE_APP__.state.registryResult.metric_label")
            assert analyzed["activePlot"] == "registry"
            assert analyzed["plotDomain"]["xRange"][1] > analyzed["plotDomain"]["xRange"][0]
            assert analyzed["plotDomain"]["yRange"][1] > analyzed["plotDomain"]["yRange"][0]
            assert analyzed["plotDomain"]["xConstraint"] == "domain"
            assert analyzed["plotDomain"]["yConstraint"] == "domain"
            assert analyzed["plotDomain"]["yScaleAnchor"] == "x"
            assert {
                "registry-score",
                "host-reference-cell",
                "host-reference-basis",
                "registry-current",
                "registry-current-vector",
            }.issubset(set(analyzed["plotDomain"]["traceRoles"]))
            assert analyzed["exportLabel"] == "Save graph data as CSV"
            assert (
                "x_fractional,y_fractional,dx_angstrom,dy_angstrom,dz_angstrom,value"
                in analyzed["csv"]
            )

            registry_mode = page.evaluate("""async () => {
                const capabilities = await window.v_aseAI.capabilities();
                const app = window.__ASE_APP__;
                const before = app.state.atoms.positions.map(position => [...position]);
                const cellBefore = app.state.atoms.cell.map(vector => [...vector]);
                await window.v_aseAI.apply({
                    operation: {
                        name: 'start-registry-relaxation',
                        indices: [2, 3],
                        hkl: [0, 0, 1]
                    }
                });
                const constrained = app.constrainMoveToRegistryPlane(
                    app.renderer.controls.target.clone().set(0.4, -0.2, 1.7)
                ).toArray();
                await window.v_aseAI.apply({
                    operation: {
                        name: 'set-registry-translation',
                        coordinates: [0.25, -0.20]
                    }
                });
                const state = await window.v_aseAI.describe();
                const after = app.state.atoms.positions.map(position => [...position]);
                return {
                    operations: capabilities.operations,
                    relaxation: state.analysis.registryRelaxation,
                    selected: state.selection.map(item => item.index),
                    constrained,
                    cellBefore,
                    cellAfter: app.state.atoms.cell,
                    hostBefore: before.slice(0, 2),
                    hostAfter: after.slice(0, 2),
                    selectedDeltaBefore: before[3].map((value, axis) => value - before[2][axis]),
                    selectedDeltaAfter: after[3].map((value, axis) => value - after[2][axis])
                };
            }""")
            assert {
                "start-registry-relaxation",
                "set-registry-translation",
                "run-registry-relaxation",
                "stop-registry-relaxation",
                "finish-registry-relaxation",
                "cancel-registry-relaxation",
            }.issubset(registry_mode["operations"])
            assert registry_mode["relaxation"]["selected_indices"] == [2, 3]
            assert registry_mode["relaxation"]["hkl"] == [0, 0, 1]
            assert registry_mode["relaxation"]["translation_coordinates"] == pytest.approx(
                [0.25, -0.20]
            )
            assert registry_mode["selected"] == [2, 3]
            assert registry_mode["constrained"][2] == pytest.approx(0.0, abs=1e-12)
            np.testing.assert_allclose(registry_mode["cellAfter"], registry_mode["cellBefore"])
            np.testing.assert_allclose(registry_mode["hostAfter"], registry_mode["hostBefore"])
            np.testing.assert_allclose(
                registry_mode["selectedDeltaAfter"],
                registry_mode["selectedDeltaBefore"],
            )

            page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'run-registry-relaxation',
                        fmax: 1000,
                        steps: 2
                    }
                });
            }""")
            page.wait_for_function(
                "!window.__ASE_APP__.state.registryRelaxation?.is_relaxing",
                timeout=10_000,
            )
            timeline = page.evaluate("""() => ({
                kind: window.__ASE_APP__.state.relaxTrajectory.kind,
                active: window.__ASE_APP__.state.relaxTrajectory.active,
                frames: window.__ASE_APP__.state.relaxTrajectory.frames.length,
                mode: window.__ASE_APP__.state.registryRelaxation
            })""")
            assert timeline["kind"] == "registry"
            assert timeline["active"] is True
            assert timeline["frames"] >= 1
            assert timeline["mode"]["status"] in {"finished", "stopped", "converged"}

            closed_mode = page.evaluate("""async () => {
                await window.v_aseAI.apply({operation: 'finish-registry-relaxation'});
                return {
                    mode: window.__ASE_APP__.state.registryRelaxation,
                    timeline: window.__ASE_APP__.state.relaxTrajectory
                };
            }""")
            assert closed_mode["mode"] is None
            assert closed_mode["timeline"]["active"] is False
            assert closed_mode["timeline"]["kind"] is None
            browser.close()
    finally:
        editor.close()


def test_visual_com_origin_and_cartesian_rigid_translation_share_one_live_ui():
    atoms = Atoms(
        "HOCu",
        positions=[
            [1.0, 1.0, 1.0],
            [3.0, 2.0, 2.0],
            [7.0, 5.0, 4.0],
        ],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 840})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")

            centered = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(0);
                app.addSelectionReference(1);
                app.updateSelectionVisuals();
                const center = app.selectionCenterOfMass().toArray();
                app.centerSelectionAtOrigin();
                return {
                    masses: app.state.atoms.masses,
                    center,
                    translation: app.state.display.translation,
                    mode: app.state.display.translationMode,
                    buttonLabel: document.getElementById('btn-selection-to-origin')?.textContent.trim()
                };
            }""")
            expected_mass = atoms.get_masses()[:2]
            expected_center = np.average(atoms.positions[:2], axis=0, weights=expected_mass)
            np.testing.assert_allclose(centered["masses"], atoms.get_masses())
            np.testing.assert_allclose(centered["center"], expected_center, atol=1e-12)
            np.testing.assert_allclose(centered["translation"], -expected_center, atol=1e-12)
            assert centered["mode"] == "cartesian"
            assert centered["buttonLabel"] == "Selection COM to Origin"

            rigid = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const before = app.state.atoms.positions.map(position => [...position]);
                await window.v_aseAI.apply({
                    operation: {
                        name: 'start-registry-relaxation',
                        indices: [0, 1],
                        space: 'cartesian',
                        maxDisplacement: 2.5
                    }
                });
                const unconstrained = app.constrainMoveToRegistryPlane(
                    app.renderer.camera.position.clone().set(0.4, -0.3, 0.8)
                ).toArray();
                await window.v_aseAI.apply({
                    operation: {
                        name: 'set-registry-translation',
                        coordinates: [0.4, -0.3, 0.8]
                    }
                });
                const after = app.state.atoms.positions.map(position => [...position]);
                const mode = (await window.v_aseAI.describe()).analysis.registryRelaxation;
                await window.v_aseAI.apply({operation: 'cancel-registry-relaxation'});
                return {
                    before,
                    after,
                    mode,
                    unconstrained,
                    spaceControl: document.getElementById('registry-translation-space')?.value,
                    planeHidden: document.getElementById('registry-plane-controls')?.classList.contains('hidden'),
                    cartesianHidden: document.getElementById('registry-cartesian-controls')?.classList.contains('hidden')
                };
            }""")
            assert rigid["mode"]["translation_space"] == "cartesian"
            assert rigid["mode"]["degrees_of_freedom"] == 3
            assert rigid["mode"]["coordinate_basis"] == "cartesian-angstrom"
            assert rigid["mode"]["max_displacement_angstrom"] == pytest.approx(2.5)
            assert rigid["mode"]["translation_coordinates"] == pytest.approx([0.4, -0.3, 0.8])
            assert rigid["unconstrained"] == pytest.approx([0.4, -0.3, 0.8])
            np.testing.assert_allclose(rigid["after"][2], rigid["before"][2], atol=0.0)
            np.testing.assert_allclose(
                np.asarray(rigid["after"][1]) - np.asarray(rigid["after"][0]),
                np.asarray(rigid["before"][1]) - np.asarray(rigid["before"][0]),
                atol=1e-12,
            )
            np.testing.assert_allclose(
                np.asarray(rigid["after"][:2]) - np.asarray(rigid["before"][:2]),
                np.tile([0.4, -0.3, 0.8], (2, 1)),
                atol=1e-12,
            )
            assert rigid["spaceControl"] == "cartesian"
            assert rigid["planeHidden"] is True
            assert rigid["cartesianHidden"] is False
            browser.close()
    finally:
        editor.close()


def test_view_mode_loads_a_guest_with_an_editable_three_angstrom_gap(
    tmp_path,
    monkeypatch,
):
    lattice = 2.46
    cell = np.asarray([
        [lattice, 0.0, 0.0],
        [0.5 * lattice, 0.5 * 3 ** 0.5 * lattice, 0.0],
        [0.0, 0.0, 18.0],
    ])
    host = Atoms(
        "C2",
        positions=[[0, 0, 1.0], [1.23, 0.71014083, 1.0]],
        cell=cell,
        pbc=[True, True, False],
    )
    guest = Atoms(
        "BN",
        positions=[[0, 0, -0.4], [1.23, 0.71014083, 0.6]],
        cell=cell,
        pbc=[True, True, False],
    )
    write(tmp_path / "guest.extxyz", guest)
    monkeypatch.chdir(tmp_path)

    port = find_free_port()
    editor = view(
        host,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.v_aseAI && window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2"
            )
            _expand_inspector(page)
            open_editor_route(page, 'build-match')
            assert page.locator('details[data-panel="transform"]').is_visible()
            assert page.locator('#chk-commensurate-guide').is_visible()
            assert not page.locator('#btn-rotate-selection-exact').is_visible()

            result = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'load-commensurate-guest',
                        path: 'guest.extxyz',
                        strainTolerance: 0.01,
                        maxAreaRatio: 4,
                        angleDeg: 0,
                        showAtoms: false
                    }
                });
                const app = window.__ASE_APP__;
                const initial = {
                    gap: Number(document.getElementById('commensurate-guest-gap').value),
                    offset: app.state.commensurateProposal.data.preview.guest_offset,
                    vizOnly: app.state.vizOnly,
                    angleVisible: Boolean(document.getElementById('commensurate-guest-angle')?.offsetParent)
                };
                const gap = document.getElementById('commensurate-guest-gap');
                gap.value = '4.5';
                gap.dispatchEvent(new Event('input', {bubbles: true}));
                return initial;
            }""")
            page.wait_for_function("""() => {
                const offset = window.__ASE_APP__.state.commensurateProposal?.data?.preview?.guest_offset;
                return Array.isArray(offset) && Math.abs(Number(offset[2]) - 5.9) < 1e-8;
            }""")
            updated = page.evaluate("""() => ({
                gap: Number(document.getElementById('commensurate-guest-gap').value),
                offset: window.__ASE_APP__.state.commensurateProposal.data.preview.guest_offset,
                errorToasts: [...document.querySelectorAll('.toast.error')]
                    .map(node => node.textContent)
            })""")
            assert result["vizOnly"] is True
            assert result["gap"] == pytest.approx(3.0)
            # host max z=1.0, guest min z=-0.4: offset z=1.0-(-0.4)+gap
            assert result["offset"][2] == pytest.approx(4.4)
            assert result["angleVisible"] is True
            assert updated["gap"] == pytest.approx(4.5)
            assert updated["offset"][2] == pytest.approx(5.9)
            assert updated["errorToasts"] == []
            browser.close()
    finally:
        editor.close()


def test_repository_host_guest_fixture_matches_in_the_live_browser(monkeypatch):
    fixture = Path(__file__).resolve().parents[1] / "examples" / "commensurate_host_guest"
    expected = json.loads((fixture / "expected.json").read_text())
    reference = expected["expected_smallest_match"]
    host = read(fixture / expected["host_file"])
    monkeypatch.chdir(fixture)

    port = find_free_port()
    editor = view(
        host,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.v_aseAI && window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2"
            )

            lowest_strain = page.evaluate("""async () => {
                await window.v_aseAI.apply({
                    operation: {
                        name: 'load-commensurate-guest',
                        path: 'cu111_guest.extxyz',
                        strainTolerance: 0.01,
                        maxAreaRatio: 64,
                        showAtoms: false
                    }
                });
                const app = window.__ASE_APP__;
                return app.state.commensurateProposal.data.candidate;
            }""")
            # With up to 64 primitive cells, a larger match costs less strain.
            open_editor_route(page, 'build-match')
            assert page.locator('#commensurate-ranking').input_value() == 'strain'
            assert lowest_strain['max_principal_strain'] < reference['maximum_principal_strain']
            assert lowest_strain['total_atom_count'] > reference['total_atom_count']
            page.select_option('#commensurate-ranking', 'atoms')
            page.wait_for_function("""count => window.__ASE_APP__.state.commensurateProposal
                ?.data?.candidate?.total_atom_count === count""", arg=reference["total_atom_count"])
            result = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const proposal = app.state.commensurateProposal?.data;
                document.getElementById('commensurate-plot-view').value = 'stradi-2d';
                document.getElementById('commensurate-plot-view').dispatchEvent(
                    new Event('change', {bubbles: true})
                );
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                const plot = document.querySelector('#commensurate-plot');
                return {
                    candidate: proposal?.candidate,
                    guestAtoms: (await window.v_aseAI.describe()).analysis.commensurate.guest.natoms,
                    plotType: plot?.data?.[0]?.type,
                    plotX: plot?.data?.[0]?.x || [],
                    plotY: plot?.data?.[0]?.y || [],
                    hostCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateHostCell).length,
                    guestCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateGuestCell).length,
                    commonCells: app.renderer.commensurateSupercellGroup.children
                        .filter(child => child.userData?.commensurateSuggestedCell).length
                };
            }""")
            candidate = result["candidate"]
            assert result["guestAtoms"] == 1
            page.locator('#btn-analysis-float').click()
            page.locator('#analysis-floating #commensurate-plot').wait_for()
            assert page.locator('#analysis-floating #commensurate-plot-view').input_value() == 'stradi-2d'
            page.locator('#btn-analysis-dock').click()
            page.locator('#analysis-drawer #commensurate-plot').wait_for()
            assert page.locator('#analysis-drawer #commensurate-plot-view').input_value() == 'stradi-2d'
            assert abs(candidate["angle_deg"]) == pytest.approx(
                reference["absolute_angle_deg"], abs=1e-8
            )
            assert candidate["host_matrix"] == reference["host_matrix"]
            assert candidate["guest_matrix"] == reference["guest_matrix"]
            assert candidate["max_principal_strain"] == pytest.approx(
                reference["maximum_principal_strain"], abs=1e-12
            )
            assert candidate["mean_absolute_strain"] == pytest.approx(
                reference["mean_absolute_strain"], abs=1e-12
            )
            assert candidate["total_atom_count"] == reference["total_atom_count"]
            assert result["plotType"] == "scatter"
            matching_plot_rows = [
                x
                for x, y in zip(result["plotX"], result["plotY"])
                if int(y) == reference["total_atom_count"]
            ]
            assert any(
                float(value) == pytest.approx(
                    reference["mean_absolute_strain"] * 100.0,
                    abs=1e-8,
                )
                for value in matching_plot_rows
            )
            assert result["hostCells"] == 1
            assert result["guestCells"] == 1
            assert result["commonCells"] == 1
            browser.close()
    finally:
        editor.close()


def test_export_preview_is_screen_fixed_and_matches_the_png_render():
    atoms = molecule("H2O")
    atoms.set_cell([12.0, 10.0, 8.0])
    atoms.center()
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            _expand_inspector(page)
            open_editor_route(page, 'export')
            page.fill('#image-width', '1600')
            page.fill('#image-height', '800')
            page.click('#btn-preview-image')
            page.wait_for_function("window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.[0] === 1600")

            initial = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const frame = document.getElementById('export-preview-frame').getBoundingClientRect();
                const inspector = document.getElementById('inspector').getBoundingClientRect();
                const topBar = document.getElementById('top-bar').getBoundingClientRect();
                const commandBar = document.getElementById('command-bar').getBoundingClientRect();
                const preview = app.renderer.lastExportPreview;
                const direct = app.renderer.exportCameraSetup(1600, 800, app.imagePreviewOptions());
                return {
                    pressed: document.getElementById('btn-preview-image').getAttribute('aria-pressed'),
                    hidden: document.getElementById('export-preview-frame').classList.contains('hidden'),
                    frame: [frame.left, frame.top, frame.width, frame.height],
                    safeBounds: [topBar.bottom, inspector.left, commandBar.top],
                    frameAspect: frame.width / frame.height,
                    output: preview.outputSize,
                    render: preview.renderSize,
                    offset: preview.offset,
                    content: [
                        preview.contentRect.left,
                        preview.contentRect.bottom,
                        preview.contentRect.width,
                        preview.contentRect.height
                    ],
                    previewProjection: preview.cameraProjection,
                    directProjection: direct.camera.projectionMatrix.elements.slice(),
                    previewCount: app.renderer.previewRenderCount
                };
            }""")
            assert initial["pressed"] == "true"
            assert initial["hidden"] is False
            assert initial["frameAspect"] == pytest.approx(2.0, abs=0.004)
            assert initial["output"] == [1600, 800]
            assert initial["frame"][1] >= initial["safeBounds"][0]
            # Entering camera view centers inside the work area beside the inspector.
            assert initial["frame"][0] + initial["frame"][2] < initial["safeBounds"][1]
            assert initial["frame"][1] + initial["frame"][3] <= initial["safeBounds"][2]
            assert initial["previewProjection"] == pytest.approx(initial["directProjection"])
            assert initial["render"] == [1600, 800]
            assert initial["offset"] == [0, 0]
            assert initial["content"][2:] == pytest.approx(initial["frame"][2:], abs=1.0)

            page.fill('#image-width', '800')
            page.fill('#image-height', '1600')
            page.wait_for_function("window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.[1] === 1600")
            portrait = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const frame = document.getElementById('export-preview-frame').getBoundingClientRect();
                const preview = app.renderer.lastExportPreview;
                return {
                    aspect: frame.width / frame.height,
                    render: preview.renderSize,
                    offset: preview.offset,
                    content: [preview.contentRect.width, preview.contentRect.height],
                    frame: [frame.width, frame.height]
                };
            }""")
            assert portrait["aspect"] == pytest.approx(0.5, abs=0.004)
            assert portrait["render"] == [800, 1600]
            assert portrait["offset"] == [0, 0]
            assert portrait["content"] == pytest.approx(portrait["frame"], abs=1.0)

            # A square output changes the cloned camera gate instead of
            # letterboxing the live viewport inside the preview frame.
            page.fill('#image-width', '1920')
            page.fill('#image-height', '1920')
            page.wait_for_function(
                "window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.join(',') === '1920,1920'"
            )
            square = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const preview = app.renderer.lastExportPreview;
                const setup = app.renderer.exportCameraSetup(1920, 1920, app.imagePreviewOptions());
                const camera = setup.camera;
                return {
                    render: preview.renderSize,
                    offset: preview.offset,
                    cameraAspect: camera.isPerspectiveCamera
                        ? camera.aspect
                        : Math.abs((camera.right - camera.left) / (camera.top - camera.bottom)),
                    content: [preview.contentRect.width, preview.contentRect.height],
                    frame: [preview.frameRect.width, preview.frameRect.height]
                };
            }""")
            assert square["render"] == [1920, 1920]
            assert square["offset"] == [0, 0]
            assert square["cameraAspect"] == pytest.approx(1.0)
            assert square["content"] == pytest.approx(square["frame"], abs=1.0)

            page.fill('#image-width', '1600')
            page.fill('#image-height', '800')
            page.wait_for_function("window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.[0] === 1600")

            # Zoom affects the export camera and atoms inside the frame, but
            # the preview rectangle itself stays fixed in screen coordinates.
            page.click('#btn-camera-lock-viewport')
            zoomed = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const camera = app.renderer.camera;
                camera.zoom *= 0.62;
                camera.updateProjectionMatrix();
                app.completeCameraViewChange('test-render-area-follow');
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                const frame = document.getElementById('export-preview-frame').getBoundingClientRect();
                return {
                    frame: [frame.left, frame.top, frame.width, frame.height],
                    projection: app.renderer.lastExportPreview.cameraProjection,
                    previewCount: app.renderer.previewRenderCount
                };
            }""")
            assert zoomed["frame"] == pytest.approx(initial["frame"], abs=0.01)
            assert zoomed["projection"] != pytest.approx(initial["previewProjection"])
            assert zoomed["previewCount"] > initial["previewCount"]

            open_editor_route(page, 'view')
            page.fill('#atomic-scale', '40')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 40) < 0.02")
            scale_40 = page.evaluate("""() => ({
                zoom: window.__ASE_APP__.renderer.camera.zoom,
                scale: window.__ASE_APP__.renderer.currentPixelsPerAngstrom()
            })""")
            page.fill('#atomic-scale', '80')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 80) < 0.02")
            scale_80 = page.evaluate("""() => ({
                zoom: window.__ASE_APP__.renderer.camera.zoom,
                scale: window.__ASE_APP__.renderer.currentPixelsPerAngstrom(),
                input: Number(document.getElementById('atomic-scale').value),
                span: document.getElementById('atomic-scale-span').textContent
            })""")
            assert scale_40["scale"] == pytest.approx(40, abs=0.02)
            assert scale_80["scale"] == pytest.approx(80, abs=0.02)
            assert scale_80["zoom"] == pytest.approx(scale_40["zoom"] * 2, rel=2e-3)
            assert scale_80["input"] == pytest.approx(80, abs=0.02)
            assert "Viewport span:" in scale_80["span"]

            page.locator('#atomic-scale').press('Tab')
            wheel_sync = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.renderer.controls.doZoom(-120);
                return {
                    scale: app.renderer.currentPixelsPerAngstrom(),
                    input: Number(document.getElementById('atomic-scale').value)
                };
            }""")
            assert wheel_sync["scale"] > 80
            assert wheel_sync["input"] == pytest.approx(wheel_sync["scale"], rel=2e-3)
            page.fill('#atomic-scale', '80')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 80) < 0.02")

            persisted = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const snapshot = app.designSettingsSnapshot();
                app.renderer.setPixelsPerAngstrom(35);
                app.applyDesignSettings(snapshot);
                return {
                    scale: app.renderer.currentPixelsPerAngstrom(),
                    saved: snapshot.display.atomicScalePixelsPerAngstrom,
                    framing: snapshot.display.imageFramingMode,
                    hasLegacyScale: Object.hasOwn(snapshot.display, 'imagePixelsPerAngstrom')
                };
            }""")
            assert persisted["scale"] == pytest.approx(80, abs=0.02)
            assert persisted["saved"] == pytest.approx(80, abs=0.02)
            assert persisted["framing"] == "viewport"
            assert persisted["hasLegacyScale"] is False

            page.select_option('#projection-mode', 'perspective')
            page.wait_for_function("window.__ASE_APP__.renderer.camera.isPerspectiveCamera")
            page.fill('#atomic-scale', '50')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 50) < 0.02")
            perspective_50 = page.evaluate(
                "window.__ASE_APP__.renderer.camera.position.distanceTo(window.__ASE_APP__.renderer.controls.target)"
            )
            page.fill('#atomic-scale', '100')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 100) < 0.02")
            perspective_100 = page.evaluate(
                "window.__ASE_APP__.renderer.camera.position.distanceTo(window.__ASE_APP__.renderer.controls.target)"
            )
            assert perspective_100 == pytest.approx(perspective_50 * 0.5, rel=2e-3)
            page.select_option('#projection-mode', 'orthographic')
            page.wait_for_function("window.__ASE_APP__.renderer.camera.isOrthographicCamera")
            page.fill('#atomic-scale', '80')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 80) < 0.02")
            open_editor_route(page, 'export')

            physical = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const profile = app.currentImageExportProfile();
                app.setImageExportProfile({
                    ...profile,
                    options: {
                        ...profile.options,
                        scaleMode: 'physical',
                        pixelsPerAngstrom: 80
                    }
                });
                app.renderer.renderNow();
                const setup = app.renderer.exportCameraSetup(1600, 800, app.imagePreviewOptions());
                const camera = setup.camera;
                const result = {
                    mode: app.renderer.lastExportPreview.scaleMode,
                    pixelsPerAngstrom: app.renderer.lastExportPreview.pixelsPerAngstrom,
                    span: [
                        (camera.right - camera.left) / camera.zoom,
                        (camera.top - camera.bottom) / camera.zoom
                    ],
                    projection: app.renderer.lastExportPreview.cameraProjection,
                    directProjection: camera.projectionMatrix.elements.slice()
                };
                app.setImageExportProfile({
                    ...profile,
                    options: { ...profile.options, scaleMode: 'viewport' }
                });
                app.renderer.renderNow();
                return result;
            }""")
            assert physical["mode"] == "physical"
            assert physical["pixelsPerAngstrom"] == pytest.approx(80)
            assert physical["span"] == pytest.approx([20.0, 10.0])
            assert physical["projection"] == pytest.approx(physical["directProjection"])

            # The canvas remains the editor, while its guide projects the
            # identical output camera. Overlay/lighting choices affect export only.
            alignment = page.evaluate("""() => {
                const a=window.__ASE_APP__,r=a.renderer;
                a.syncImageExportPreview();r.renderNow();
                const view=r.exportCameraSetup(1600,800,a.imagePreviewOptions());
                const rect=r.lastExportPreview.frameRect;
                const box=r.domElement.getBoundingClientRect();
                return [...r.atomMeshByIndex.values()].map(mesh=>{
                    const normal=r.projectWorldToClient(mesh.position);
                    const out=mesh.position.clone().project(view.camera);
                    return [normal.x-box.left-(rect.left+(out.x+1)*rect.width/2),
                        normal.y-box.top-(rect.top+(1-out.y)*rect.height/2)];
                });
            }""")
            for delta in alignment:
                assert delta == pytest.approx([0, 0], abs=0.01)

            # The preview uses the existing demand renderer and must not create
            # a hidden animation loop while the scene is idle.
            idle_start = page.evaluate("window.__ASE_APP__.renderer.previewRenderCount")
            time.sleep(0.3)
            idle_end = page.evaluate("window.__ASE_APP__.renderer.previewRenderCount")
            assert idle_end == idle_start

            page.click('#btn-preview-image')
            page.wait_for_function("window.__ASE_APP__.renderer.domElement.dataset.exportPreview === 'false'")
            assert page.locator('#export-preview-frame').is_hidden()
            browser.close()
    finally:
        editor.close()


def test_render_area_keeps_an_independent_camera_and_maps_selection_to_its_gate():
    atoms = Atoms(
        "C3",
        positions=[[-3.0, -1.0, 0.0], [0.0, 2.0, 0.0], [3.0, -1.0, 0.0]],
        cell=[12.0, 12.0, 8.0],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            _expand_inspector(page)
            open_editor_route(page, 'export')
            page.fill('#image-width', '1200')
            page.fill('#image-height', '700')
            page.click('#btn-preview-image')
            page.wait_for_function("window.__ASE_APP__.state.exportPreviewEnabled === true")

            configured = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const target = renderer.controls.target.clone();
                const distance = Math.max(renderer.camera.position.distanceTo(target), 8);
                renderer.camera.position.copy(target).add(
                    new renderer.camera.position.constructor(0, 0, distance)
                );
                renderer.camera.up.set(0, 1, 0);
                renderer.camera.lookAt(target);
                app.completeCameraViewChange('render-area-test-top');
                app.state.exportPreviewFollowViewport = false;
                app.captureRenderAreaCamera({syncPreview: true});
                app.syncRenderAreaControls();
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                const saved = structuredClone(app.state.exportPreviewCamera);

                renderer.camera.position.copy(target).add(
                    new renderer.camera.position.constructor(distance, 0, 0)
                );
                renderer.camera.up.set(0, 0, 1);
                renderer.camera.lookAt(target);
                app.completeCameraViewChange('render-area-test-side');
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));

                const canvas = renderer.domElement.getBoundingClientRect();
                const frame = renderer.lastExportPreview.frameRect;
                const world = renderer.atomMeshByIndex.get(0).position.clone();
                const projected = world.project(renderer.exportPreviewCamera);
                return {
                    saved,
                    current: app.currentCameraForExport(),
                    preview: structuredClone(app.state.exportPreviewCamera),
                    pointer: [
                        canvas.left + frame.left + (projected.x + 1) * 0.5 * frame.width,
                        canvas.top + frame.top + (1 - projected.y) * 0.5 * frame.height,
                    ],
                    frame: [
                        canvas.left + frame.left,
                        canvas.top + frame.top,
                        frame.width,
                        frame.height,
                    ],
                    context: renderer.interactionProjectionContext(
                        canvas.left + frame.left + frame.width * 0.5,
                        canvas.top + frame.top + frame.height * 0.5
                    ).kind,
                };
            }""")
            assert configured["context"] == "viewport"
            assert page.locator("#export-preview-frame").is_hidden()
            assert configured["preview"] == configured["saved"]
            assert configured["current"]["position"] != pytest.approx(
                configured["saved"]["position"], abs=1e-8
            )
            left, top, width, height = configured["frame"]
            pointer_x, pointer_y = configured["pointer"]
            assert left <= pointer_x <= left + width
            assert top <= pointer_y <= top + height

            expect(page.locator('#btn-render-area-from-view')).to_have_attribute('aria-pressed', 'false')
            click_view_control(page, '#btn-render-area-from-view')
            expect(page.locator('#btn-render-area-from-view')).to_have_attribute('aria-pressed', 'true')
            page.locator('#camera-rotation-toggle').click()
            page.evaluate("window.__ASE_APP__.setInspectorCollapsed(true)")
            page.wait_for_function("() => !document.body.getAnimations().some(a=>a.playState==='running' || a.pending)")
            page.evaluate('window.__ASE_APP__.renderer.onResize()')
            point = page.evaluate("""() => {const r=window.__ASE_APP__.renderer;
                const p=r.projectWorldToClient(r.atomMeshByIndex.get(0).position);return [p.x,p.y];}""")
            pointer_x, pointer_y = point
            page.mouse.click(pointer_x, pointer_y)
            page.wait_for_function("JSON.stringify([...window.__ASE_APP__.state.selected]) === '[0]'")

            before_move = page.evaluate("structuredClone(window.__ASE_APP__.state.exportPreviewCamera)")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.setRenderAreaSelected(true);
                app.renderer.domElement.focus();
            }""")
            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('1')
            page.keyboard.press('Enter')
            page.wait_for_function("window.__ASE_APP__.transform.mode === 'IDLE'")
            after_move = page.evaluate("""() => ({
                camera: window.__ASE_APP__.state.exportPreviewCamera,
                follow: window.__ASE_APP__.state.exportPreviewFollowViewport,
                selected: window.__ASE_APP__.state.renderAreaSelected,
            })""")
            assert after_move["follow"] is False
            assert after_move["selected"] is True
            assert after_move["camera"]["position"] == pytest.approx(
                [before_move["position"][0] + 1, *before_move["position"][1:]],
                abs=1e-7,
            )
            assert after_move["camera"]["target"] == pytest.approx(
                [before_move["target"][0] + 1, *before_move["target"][1:]],
                abs=1e-7,
            )
            ai_render_area = page.evaluate("""async () => {
                const result = await window.v_aseAI.apply({
                    renderArea: {
                        enabled: true,
                        followViewport: false,
                        fromCurrentView: true,
                    },
                });
                const capabilities = await window.v_aseAI.capabilities();
                const focused = await window.v_aseAI.describe({profile: 'render'});
                const rendered = await window.v_aseAI.render({
                    width: 96,
                    height: 64,
                    cameraSource: 'render-area',
                    options: {includeGrid: false}
                });
                return {
                    renderArea: result.renderArea,
                    state: capabilities.state,
                    apply: capabilities.apply,
                    focused,
                    rendered: {
                        source: rendered.effectiveRender.source,
                        camera: rendered.camera,
                        width: rendered.width,
                        height: rendered.height
                    }
                };
            }""")
            assert ai_render_area["renderArea"]["enabled"] is True
            assert ai_render_area["renderArea"]["followViewport"] is False
            assert len(ai_render_area["renderArea"]["camera"]["position"]) == 3
            assert "render-area" in ai_render_area["state"]
            assert "renderArea" in ai_render_area["apply"]
            assert ai_render_area["focused"]["profile"] == "render"
            assert ai_render_area["focused"]["effectiveRender"]["source"] == "render-area"
            assert ai_render_area["rendered"]["source"] == "render-area"
            assert ai_render_area["rendered"]["camera"] == ai_render_area["renderArea"]["camera"]
            assert [ai_render_area["rendered"]["width"], ai_render_area["rendered"]["height"]] == [96, 64]
            browser.close()
    finally:
        editor.close()


def test_narrow_editor_menus_and_drawers_remain_accessible_without_overlap():
    port = find_free_port()
    editor = view(
        molecule("H2O"),
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 720, "height": 760})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            layout = page.evaluate("""() => {
                const bounds = selector => {
                    const rect = document.querySelector(selector).getBoundingClientRect();
                    return [rect.left, rect.top, rect.right, rect.bottom];
                };
                return {top:bounds('#top-bar'),logo:bounds('#top-bar .logo'),
                    menu:bounds('#editor-menu-bar'),mode:bounds('#runtime-mode-switch'),
                    render:bounds('#editor-render'),tools:bounds('#viewport-tools')};
            }""")
            assert layout['logo'][2] <= layout['menu'][0] + 1
            assert layout['menu'][2] <= layout['mode'][0] + 1
            assert layout['mode'][2] <= layout['render'][0] + 1
            assert layout['render'][2] <= layout['top'][2] + 1
            assert layout['tools'][1] >= layout['top'][3]
            open_document_menu(page)
            assert page.locator('[data-editor-menu-action="save-as"]').is_visible()
            page.keyboard.press('Escape')
            page.click('#editor-search-toggle')
            assert page.locator('#editor-navigator [data-editor-route="appearance"]').is_visible()
            assert page.locator('#inspector').is_visible()
            open_editor_route(page, 'appearance')
            assert not page.locator('body').evaluate("node => node.classList.contains('editor-search-open')")
            assert page.locator('[data-panel="appearance"]').is_visible()
            browser.close()
    finally:
        editor.close()


def test_playback_keeps_sun_transform_and_visual_settings_interactive():
    frames = [
        Atoms("H2", positions=[[0, 0, 0], [1.0 + offset, 0, 0]], cell=[8, 8, 8], pbc=True)
        for offset in (0.0, 0.15, 0.30)
    ]
    port = find_free_port()
    editor = view(
        frames,
        notebook=True,
        block=False,
        port=port,
        viz_only=False,
        close_on_disconnect=False,
    )
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 3")
            repeat = page.locator('#btn-playback-loop')
            assert repeat.get_attribute('aria-pressed') == 'false'
            repeat.click()
            assert repeat.get_attribute('aria-pressed') == 'true'
            original = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                app.state.display.lightingMode = 'studio';
                app.state.display.sunGizmo = true;
                app.renderer.setLightingOptions(app.state.display);
                app.setSunSelected('source');
                document.getElementById('movie-fps').value = '20';
                await app.startPlayback();
                return {
                    position: [...app.state.display.sunPosition],
                    target: [...app.state.display.sunTarget],
                };
            }""")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return Boolean(app.state.trajectoryTimer)
                    && Number(app.state.atoms.metadata.current_frame) !== 0;
            }""")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.setSunSelected('source');
                app.renderer.domElement.focus();
            }""")
            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('1')
            page.wait_for_timeout(180)
            assert page.evaluate("""() => ({
                playing: Boolean(window.__ASE_APP__.state.trajectoryTimer),
                subject: window.__ASE_APP__.state.transformSubject,
                mode: window.__ASE_APP__.transform.mode,
            })""") == {"playing": True, "subject": "sun", "mode": "MOVE"}
            page.keyboard.press('Enter')
            page.wait_for_function("window.__ASE_APP__.transform.mode === 'IDLE'")

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.labelColors.H = '#2a78c4';
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_timeout(180)
            changed = page.evaluate("""() => ({
                playing: Boolean(window.__ASE_APP__.state.trajectoryTimer),
                position: window.__ASE_APP__.state.display.sunPosition,
                target: window.__ASE_APP__.state.display.sunTarget,
                color: window.__ASE_APP__.renderer.atomVisualColor(0),
                frame: window.__ASE_APP__.state.atoms.metadata.current_frame,
            })""")
            assert changed["playing"] is True
            assert changed["position"] == pytest.approx(
                [original["position"][0] + 1, *original["position"][1:]], abs=1e-7
            )
            assert changed["target"] == pytest.approx(
                [original["target"][0] + 1, *original["target"][1:]], abs=1e-7
            )
            assert changed["color"].lower() == "#2a78c4"
            assert changed["frame"] in {0, 1, 2}
            page.evaluate("window.__ASE_APP__.stopPlayback()")
            page.wait_for_function("!window.__ASE_APP__.state.trajectoryTimer")
            browser.close()
    finally:
        editor.close()


def test_image_export_modal_is_the_authoritative_retina_preview(tmp_path):
    atoms = molecule("C6H6")
    atoms.set_cell([12.0, 12.0, 8.0])
    atoms.center()
    atoms.set_pbc(True)
    atoms = atoms.repeat((2, 2, 1))
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        show_bonds=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=2,
                accept_downloads=True,
            )
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 48")
            export_preflight = page.evaluate("""async () => {
                const app = window.__ASE_APP__;
                const originalChoose = app.chooseSaveDestination.bind(app);
                const originalSave = app.savePreparedBlob.bind(app);
                const order = [];
                let actionCount = 0;
                app.chooseSaveDestination = async () => {
                    order.push('choose');
                    return null;
                };
                const cancelled = await app.saveBlobFromAction(async () => {
                    actionCount += 1;
                    order.push('generate');
                    return new Blob(['cancelled']);
                }, 'cancelled.txt', 'text/plain');

                app.chooseSaveDestination = async () => {
                    order.push('choose-success');
                    return { handle: null, browserDownload: true };
                };
                app.savePreparedBlob = async (_blob, _name, _type, destination) => {
                    order.push(destination?.browserDownload ? 'save-success' : 'save-missing');
                    return true;
                };
                const saved = await app.saveBlobFromAction(async () => {
                    actionCount += 1;
                    order.push('generate-success');
                    return new Blob(['saved']);
                }, 'saved.txt', 'text/plain');
                app.chooseSaveDestination = originalChoose;
                app.savePreparedBlob = originalSave;
                return { cancelled, saved, actionCount, order };
            }""")
            assert export_preflight == {
                "cancelled": False,
                "saved": True,
                "actionCount": 1,
                "order": [
                    "choose",
                    "choose-success",
                    "generate-success",
                    "save-success",
                ],
            }
            _expand_inspector(page)
            open_editor_route(page, 'export')
            page.fill('#image-width', '1280')
            page.fill('#image-height', '720')
            page.uncheck('#renderer-include-cell')
            page.wait_for_function(
                "window.__ASE_APP__.state.imageExportProfile?.options?.includeCell === false"
            )
            page.click('#btn-preview-image')
            page.wait_for_function(
                "window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.join(',') === '1280,720'"
            )

            open_editor_route(page, 'render-image')
            page.click('#btn-export-image')
            assert page.locator('#export-image-format').input_value() == 'png'
            assert set(page.locator('#export-image-format option').evaluate_all(
                "options => options.map(option => option.value)"
            )) == {'png', 'jpg', 'pdf', 'webp'}
            page.select_option('#export-image-format', 'jpg')
            assert page.locator('#export-transparent').is_disabled()
            assert page.locator('#export-transparent').is_checked() is False
            page.select_option('#export-image-format', 'pdf')
            assert page.locator('#export-transparent').is_disabled()
            page.select_option('#export-image-format', 'png')
            assert not page.locator('#export-transparent').is_disabled()
            assert page.locator('#export-cell').is_checked() is False
            page.fill('#export-width', '640')
            page.fill('#export-height', '640')
            page.uncheck('#export-grid')
            page.uncheck('#export-axes')
            page.select_option('#export-sphere-quality', 'medium')
            page.fill('#export-smoothness-scale', '1.30')
            page.select_option('#export-render-mode', 'studio-shadow')
            page.fill('#export-sun-intensity', '3.75')
            page.fill('#export-sun-position-0', '11.5')
            page.fill('#export-sun-position-1', '-7.25')
            page.fill('#export-sun-position-2', '16.0')
            page.fill('#export-sun-target-0', '1.25')
            page.fill('#export-sun-target-1', '0.50')
            page.fill('#export-sun-target-2', '-0.75')
            page.wait_for_function(
                "window.__ASE_APP__.renderer.exportPreview?.width === 640 && "
                "window.__ASE_APP__.renderer.exportPreview?.height === 640 && "
                "window.__ASE_APP__.renderer.exportPreview?.options?.renderMode === 'studio-shadow'"
            )

            live = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const cellVisibleBefore = app.renderer.cellGroup.visible;
                const sceneState = app.renderer.beginExportScene(app.state.exportPreviewProfile.options);
                const cellVisibleDuring = app.renderer.cellGroup.visible;
                sceneState.restore();
                app.renderer.renderNow();
                return {
                    panelSize: [
                        Number(document.getElementById('image-width').value),
                        Number(document.getElementById('image-height').value)
                    ],
                    frameSize: [
                        Number(document.getElementById('export-preview-frame').dataset.outputWidth),
                        Number(document.getElementById('export-preview-frame').dataset.outputHeight)
                    ],
                    profile: app.state.exportPreviewProfile,
                    preview: app.renderer.exportPreview,
                    previewProjection: app.renderer.lastExportPreview.cameraProjection,
                    directProjection: app.renderer.exportCameraSetup(
                        640,
                        640,
                        app.state.exportPreviewProfile.options
                    ).camera.projectionMatrix.elements.slice(),
                    cellVisibility: [
                        cellVisibleBefore,
                        cellVisibleDuring,
                        app.renderer.cellGroup.visible
                    ]
                };
            }""")
            assert live["panelSize"] == [1280, 720]
            assert live["frameSize"] == [640, 640]
            assert live["profile"]["width"] == 640
            assert live["profile"]["height"] == 640
            assert live["profile"]["options"] == live["preview"]["options"]
            assert live["profile"]["options"]["includeGrid"] is False
            assert live["profile"]["options"]["includeAxes"] is False
            assert live["profile"]["options"]["includeCell"] is False
            # Renderer visibility controls and Objects share one display flag.
            assert live["cellVisibility"] == [False, False, False]
            assert live["profile"]["options"]["sphereQuality"] == "medium"
            assert live["profile"]["options"]["sphereQualityScale"] == pytest.approx(1.3)
            assert live["profile"]["options"]["renderModeSelection"] == "studio-shadow"
            assert live["profile"]["options"]["sunIntensity"] == pytest.approx(3.75)
            assert live["profile"]["options"]["sunPosition"] == pytest.approx([11.5, -7.25, 16.0])
            assert live["profile"]["options"]["sunTarget"] == pytest.approx([1.25, 0.5, -0.75])
            assert live["previewProjection"] == pytest.approx(live["directProjection"])

            page.evaluate("""() => {
                window.__imageExportProgress = [];
                const progress = document.getElementById('busy-progress');
                new MutationObserver(() => {
                    const value = Number(progress.getAttribute('aria-valuenow'));
                    if (Number.isFinite(value)) {
                        window.__imageExportProgress.push({
                            value,
                            eta: document.getElementById('busy-progress-eta')?.textContent || '',
                            message: document.getElementById('busy-message')?.textContent || ''
                        });
                    }
                }).observe(progress, {
                    attributes: true,
                    attributeFilter: ['aria-valuenow']
                });
            }""")
            with page.expect_download(timeout=60_000) as download_info:
                page.click('#modal-export-image')
            download = download_info.value
            output = tmp_path / download.suggested_filename
            download.save_as(output)
            page.wait_for_function(
                "document.getElementById('modal-container').classList.contains('hidden') && "
                "window.__ASE_APP__.renderer.lastExportPreview?.outputSize?.join(',') === '640,640'"
            )
            image_progress = page.evaluate("window.__imageExportProgress")
            progress_values = [entry["value"] for entry in image_progress]
            assert progress_values
            assert progress_values == sorted(progress_values)
            assert progress_values[-1] == 100
            assert progress_values.count(100) == 1
            assert any(
                entry["eta"] and entry["eta"] != "Complete"
                for entry in image_progress
                if entry["value"] < 100
            )

            exported = Image.open(output).convert('RGBA')
            assert exported.size == (640, 640)
            result = page.locator('#image-export-result')
            result.wait_for()
            page.wait_for_function("document.getElementById('image-export-thumbnail').naturalWidth === 640")
            assert result.locator('#image-export-filename').inner_text() == download.suggested_filename
            with page.expect_download() as copy_info:
                result.get_by_role('button', name='Save a copy').click()
            copy_path = tmp_path / 'copy.png'
            copy_info.value.save_as(copy_path)
            assert copy_path.read_bytes() == output.read_bytes()
            result.get_by_role('button', name='Dismiss image result').click()
            assert result.is_hidden()
            contract = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.renderer.renderNow();
                return {
                    profile: app.state.imageExportProfile,
                    preview: app.renderer.lastExportPreview,
                    capture: app.renderer.lastExportCapture
                };
            }""")
            assert contract["capture"]["outputSize"] == [640, 640]
            assert contract["capture"]["options"] == contract["profile"]["options"]
            assert contract["preview"]["options"] == contract["profile"]["options"]
            assert contract["capture"]["cameraProjection"] == pytest.approx(
                contract["preview"]["cameraProjection"]
            )
            assert contract["capture"]["cameraPosition"] == pytest.approx(
                contract["preview"]["cameraPosition"]
            )
            assert contract["capture"]["cameraQuaternion"] == pytest.approx(
                contract["preview"]["cameraQuaternion"]
            )

            # A guide does not change viewport lighting. Compare the actual
            # download with a direct output capture using the committed profile.
            preview_url = page.evaluate("""() => {
                const a=window.__ASE_APP__;
                return a.renderer.exportPNG(640,640,a.currentImageExportProfile().options);
            }""")
            preview_bytes = base64.b64decode(preview_url.split(',', 1)[1])
            preview = Image.open(io.BytesIO(preview_bytes)).convert('RGBA')
            preview_pixels = np.asarray(preview, dtype=np.int16)
            export_pixels = np.asarray(exported, dtype=np.int16)
            absolute_difference = np.abs(preview_pixels - export_pixels)
            assert absolute_difference.mean() < 3.0
            assert np.quantile(absolute_difference, 0.99) < 24

            page.click('#btn-export-image')
            page.fill('#export-width', '768')
            page.fill('#export-height', '432')
            page.check('#export-transparent')
            page.select_option('#export-render-mode', 'modeling')
            page.wait_for_function(
                "window.__ASE_APP__.renderer.exportPreview?.width === 768 && "
                "window.__ASE_APP__.renderer.exportPreview?.height === 432 && "
                "window.__ASE_APP__.renderer.exportPreview?.options?.transparentBackground === true"
            )
            with page.expect_download(timeout=60_000) as transparent_download_info:
                page.click('#modal-export-image')
            transparent_download = transparent_download_info.value
            transparent_output = tmp_path / f"transparent-{transparent_download.suggested_filename}"
            transparent_download.save_as(transparent_output)
            transparent_image = Image.open(transparent_output).convert('RGBA')
            assert transparent_image.size == (768, 432)
            transparent_pixels = np.asarray(transparent_image)
            assert transparent_pixels[0, 0, 3] == 0
            transparent_contract = page.evaluate("""() => ({
                profile: window.__ASE_APP__.state.imageExportProfile,
                preview: window.__ASE_APP__.renderer.lastExportPreview,
                capture: window.__ASE_APP__.renderer.lastExportCapture
            })""")
            assert transparent_contract["profile"]["options"]["transparentBackground"] is True
            assert transparent_contract["capture"]["options"] == transparent_contract["profile"]["options"]
            assert transparent_contract["preview"]["options"] == transparent_contract["profile"]["options"]
            assert transparent_contract["capture"]["cameraProjection"] == pytest.approx(
                transparent_contract["preview"]["cameraProjection"]
            )

            context.close()
            browser.close()
    finally:
        editor.close()


def test_export_video_modal_keeps_actions_visible_in_a_short_viewport():
    first = molecule("H2O")
    second = first.copy()
    second.positions[:, 0] += 0.2
    port = find_free_port()
    editor = view(
        [first, second],
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1040, "height": 620})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 2"
            )
            page.evaluate("window.__ASE_APP__.showExportVideoModal()")
            page.wait_for_function(
                "!document.getElementById('modal-container').classList.contains('hidden')"
            )
            layout = page.evaluate("""() => {
                const modal = document.querySelector('#modal-container .modal');
                const content = document.getElementById('modal-content');
                const actions = modal.querySelector('.modal-actions');
                const cancel = document.getElementById('modal-close');
                const submit = document.getElementById('modal-export-video');
                const modalRect = modal.getBoundingClientRect();
                const actionsRect = actions.getBoundingClientRect();
                const visible = element => {
                    const rect = element.getBoundingClientRect();
                    const style = getComputedStyle(element);
                    return style.visibility !== 'hidden'
                        && style.display !== 'none'
                        && rect.width > 0
                        && rect.height > 0
                        && rect.top >= 0
                        && rect.bottom <= window.innerHeight;
                };
                return {
                    modalTop: modalRect.top,
                    modalBottom: modalRect.bottom,
                    viewportHeight: window.innerHeight,
                    contentScrollable: content.scrollHeight > content.clientHeight,
                    actionsBottom: actionsRect.bottom,
                    cancelVisible: visible(cancel),
                    submitVisible: visible(submit)
                };
            }""")
            assert layout["modalTop"] >= 0
            assert layout["modalBottom"] <= layout["viewportHeight"]
            assert layout["contentScrollable"] is True
            assert layout["actionsBottom"] <= layout["viewportHeight"]
            assert layout["cancelVisible"] is True
            assert layout["submitVisible"] is True
            browser.close()
    finally:
        editor.close()


def test_trajectory_video_export_downloads_preview_matched_mov(tmp_path):
    first = molecule("H2O")
    first.set_cell([10.0, 10.0, 10.0])
    first.center()
    frames = [first]
    for shift in (0.35, 0.70):
        frame = first.copy()
        frame.positions[1:, 0] += shift
        frames.append(frame)

    port = find_free_port()
    editor = view(
        frames,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800}, accept_downloads=True)
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 3")
            page.evaluate("""() => {
                const toggle = document.getElementById('chk-displacement');
                toggle.checked = true;
                toggle.dispatchEvent(new Event('change', { bubbles: true }));
            }""")
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                window.__videoCaptureRecords = [];
                window.__videoProgress = [];
                const originalCapture = app.renderer.renderExportCaptureFrame.bind(app.renderer);
                app.renderer.renderExportCaptureFrame = capture => {
                    window.__videoCaptureRecords.push({
                        frame: app.state.atoms.metadata.current_frame,
                        count: Number(app.renderer.domElement.dataset.displacementCount || 0),
                        visible: app.renderer.displacementGroup.visible
                    });
                    return originalCapture(capture);
                };
                const progress = document.getElementById('busy-progress');
                const recordProgress = () => {
                    window.__videoProgress.push({
                        value: Number(progress.getAttribute('aria-valuenow') || 0),
                        eta: document.getElementById('busy-progress-eta')?.textContent || ''
                    });
                };
                new MutationObserver(recordProgress).observe(progress, {
                    attributes: true,
                    attributeFilter: ['aria-valuenow']
                });
            }""")

            options = {
                "width": 320,
                "height": 256,
                "fps": 6,
                "format": "mov",
                "interpolationMultiplier": 2,
                "interpolationMic": True,
                "transparentBackground": False,
                "backgroundColor": "#ffffff",
                "includeGrid": False,
                "includeAxes": False,
                "scaleMode": "viewport",
                "pixelsPerAngstrom": 70,
                "sphereQuality": "medium",
                "sphereQualityScale": 1,
                "renderMode": "modeling",
                "sunIntensity": 2.2,
                "sunPosition": [8, -10, 14],
                "sunTarget": [0, 0, 0],
            }
            with page.expect_download(timeout=60_000) as download_info:
                page.evaluate("options => window.__ASE_APP__.exportTrajectoryVideo(options)", options)
            download = download_info.value
            output = tmp_path / download.suggested_filename
            download.save_as(output)

            assert output.suffix == ".mov"
            assert output.stat().st_size > 1000
            state = page.evaluate("""() => ({
                frame: window.__ASE_APP__.state.atoms.metadata.current_frame,
                captureActive: window.__ASE_APP__.renderer.exportCaptureActive,
                canvasWidth: window.__ASE_APP__.renderer.domElement.width,
                canvasHeight: window.__ASE_APP__.renderer.domElement.height
            })""")
            assert state["frame"] == 0
            assert state["captureActive"] is False
            assert state["canvasWidth"] > 320
            assert state["canvasHeight"] > 240

            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            probe = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", str(output)],
                check=False,
                capture_output=True,
                text=True,
            )
            assert "h264" in probe.stderr.lower()
            assert "320x256" in probe.stderr

            decoded = imageio_ffmpeg.read_frames(str(output), pix_fmt="rgb24")
            metadata = next(decoded)
            decoded_frames = list(decoded)
            assert metadata["size"] == (320, 256)
            assert len(decoded_frames) == 5
            assert len({hashlib.sha1(frame).hexdigest() for frame in decoded_frames}) == 5
            export_contract = page.evaluate("""() => ({
                captures: window.__videoCaptureRecords,
                progress: window.__videoProgress
            })""")
            assert len(export_contract["captures"]) == 5
            assert any(
                capture["frame"] > 0
                and capture["count"] > 0
                and capture["visible"]
                for capture in export_contract["captures"]
            )
            progress_values = [
                entry["value"] for entry in export_contract["progress"]
            ]
            assert progress_values
            assert progress_values == sorted(progress_values)
            assert progress_values[-1] == 100
            assert progress_values.count(100) == 1
            assert any(
                "remaining" in entry["eta"].lower()
                for entry in export_contract["progress"]
            )

            first_frame = tmp_path / "video-first-frame.png"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(output), "-frames:v", "1", str(first_frame),
                ],
                check=True,
                capture_output=True,
            )
            from PIL import Image

            with Image.open(first_frame).convert("RGB") as image:
                assert image.size == (320, 256)
                corner = image.getpixel((2, 2))
            assert min(corner) >= 245
            browser.close()
    finally:
        editor.close()


def test_trajectory_video_export_preserves_all_72_frames_at_30_fps(tmp_path):
    frames = []
    for index in range(72):
        angle = 2 * math.pi * index / 72
        frames.append(Atoms(
            "LiH",
            positions=[
                [4.0, 4.0, 4.0],
                [4.0 + 2.2 * math.cos(angle), 4.0 + 2.2 * math.sin(angle), 4.0],
            ],
            cell=[8.0, 8.0, 8.0],
            pbc=True,
        ))

    port = find_free_port()
    editor = view(
        frames,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 960, "height": 700}, accept_downloads=True)
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.state?.atoms?.metadata?.frame_count === 72"
            )
            options = {
                "width": 320,
                "height": 256,
                "fps": 30,
                "format": "mov",
                "interpolationMultiplier": 1,
                "interpolationMic": True,
                "transparentBackground": False,
                "backgroundColor": "#ffffff",
                "includeGrid": False,
                "includeAxes": False,
                "includeCell": False,
                "scaleMode": "viewport",
                "pixelsPerAngstrom": 70,
                "sphereQuality": "medium",
                "sphereQualityScale": 1,
                "renderMode": "modeling",
                "sunIntensity": 2.2,
                "sunPosition": [8, -10, 14],
                "sunTarget": [0, 0, 0],
            }
            with page.expect_download(timeout=120_000) as download_info:
                page.evaluate(
                    "options => window.__ASE_APP__.exportTrajectoryVideo(options)",
                    options,
                )
            download = download_info.value
            output = tmp_path / download.suggested_filename
            download.save_as(output)

            import imageio_ffmpeg

            decoded = imageio_ffmpeg.read_frames(str(output), pix_fmt="rgb24")
            metadata = next(decoded)
            decoded_frames = list(decoded)
            assert metadata["size"] == (320, 256)
            assert metadata["fps"] == pytest.approx(30.0, abs=0.05)
            assert len(decoded_frames) == 72
            assert metadata["duration"] == pytest.approx(72 / 30, abs=0.05)
            assert len({
                hashlib.sha1(frame).hexdigest()
                for frame in decoded_frames
            }) >= 68
            browser.close()
    finally:
        editor.close()


def test_sidebar_sun_renderer_export_and_periodic_bond_contract():
    atoms = Atoms(
        "OO",
        positions=[[0.35, 0.0, 0.0], [9.65, 0.0, 0.0]],
        cell=[10.0, 10.0, 10.0],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")

            initial = page.evaluate("""() => ({
                periodic: window.__ASE_APP__.state.display.showPeriodicBonds,
                bonds: window.__ASE_APP__.renderer.bondPairs.length,
                lighting: window.__ASE_APP__.renderer.lightingOptions.lightingMode,
                shadows: window.__ASE_APP__.renderer.renderer.shadowMap.enabled
            })""")
            assert initial == {
                "periodic": False,
                "bonds": 0,
                "lighting": "modeling",
                "shadows": False,
            }

            assert not page.locator('body').evaluate("element => element.classList.contains('inspector-collapsed')")
            assert page.locator('#inspector').evaluate("element => element.getBoundingClientRect().width") == pytest.approx(320)
            page.click('#editor-inspector-toggle')
            assert page.locator('#editor-inspector-toggle').get_attribute('aria-expanded') == 'false'
            assert page.locator('#editor-inspector-toggle').get_attribute('aria-label') == 'Show inspector'
            assert page.locator('#editor-inspector-toggle svg').evaluate_all('es=>es.filter(e=>e.checkVisibility()).length') == 1
            page.wait_for_function("document.getElementById('inspector').getBoundingClientRect().left >= innerWidth - 1")
            assert page.locator('#inspector-pane').evaluate("element => element.inert")

            page.locator('#app-viewport canvas').focus()
            page.keyboard.press('Tab')
            page.wait_for_function("!document.body.classList.contains('inspector-collapsed')")
            page.wait_for_function("document.getElementById('inspector').getBoundingClientRect().right <= innerWidth + 1")
            assert page.locator('#editor-inspector-toggle').get_attribute('aria-expanded') == 'true'
            assert page.locator('#editor-inspector-toggle').get_attribute('aria-label') == 'Hide inspector'
            header_geometry = page.evaluate("""() => {
                const button=document.getElementById('editor-inspector-toggle').getBoundingClientRect();
                const header=document.getElementById('top-bar').getBoundingClientRect();
                return {top:button.top,bottom:button.bottom,headerTop:header.top,headerBottom:header.bottom};
            }""")
            assert header_geometry['headerTop'] <= header_geometry['top'] < header_geometry['bottom'] <= header_geometry['headerBottom']

            open_editor_route(page, 'view')
            assert page.locator('[data-panel="view"]').is_visible()
            assert not page.locator('[data-panel="structure-info"]').is_visible()
            assert not page.locator('[data-panel="appearance"]').is_visible()
            assert not page.locator('[data-panel="bonding"]').is_visible()
            open_editor_route(page, 'appearance')
            assert page.locator('[data-panel="appearance"]').is_visible()
            open_editor_route(page, 'bonding')
            assert page.locator('[data-panel="bonding"]').is_visible()
            open_editor_route(page, 'displacement')
            assert page.locator('[data-panel="displacement"]').is_visible()
            open_document_menu(page, 'File')
            page.click('[data-editor-menu-route="project"]')
            assert page.locator('[data-panel="project"]').is_visible()
            assert not page.locator('[data-panel="settings"]').is_visible()
            assert 'complete editable structure' in page.locator('[data-panel="project"] .panel-note').inner_text()
            open_document_menu(page, 'Preferences')
            page.locator('#editor-menu-bar details[open] [data-editor-menu-route="settings"]').click()
            assert page.locator('[data-panel="settings"]').is_visible()
            assert 'coordinates' in page.locator('[data-panel="settings"] .panel-note').inner_text()
            open_editor_route(page, 'view')
            page.locator('#app-viewport canvas').focus()
            page.keyboard.press('Escape')
            page.wait_for_function("document.body.classList.contains('inspector-collapsed')")
            page.wait_for_function("document.getElementById('inspector').getBoundingClientRect().left >= innerWidth - 1")
            page.keyboard.press('Tab')
            page.wait_for_function("!document.body.classList.contains('inspector-collapsed')")

            open_editor_route(page, 'bonding')
            _open_panel(page, 'bonding')
            page.check('#chk-periodic-bonds')
            page.wait_for_function("window.__ASE_APP__.renderer.bondPairs.length === 1")
            assert page.locator('#app-viewport canvas').get_attribute('data-periodic-bonds') == 'true'

            if page.locator('#camera-rotation-toggle').get_attribute('aria-expanded') != 'true':
                page.locator('#camera-rotation-toggle').click()
            lighting_icon = page.locator('#btn-lighting-toggle .render-light-icon')
            assert lighting_icon.is_visible()
            icon_box = lighting_icon.bounding_box()
            assert icon_box is not None
            assert icon_box['width'] == pytest.approx(24, abs=1)
            assert icon_box['height'] == pytest.approx(22, abs=1)
            open_editor_route(page, 'scientific-tools')
            if page.locator('#camera-rotation-toggle').get_attribute('aria-expanded') != 'true':
                page.locator('#camera-rotation-toggle').click()
            viewport_tools = page.evaluate("""() => {
                const trigger = document.getElementById('btn-lighting-toggle').getBoundingClientRect();
                const cameraTools = document.getElementById('camera-more-content').getBoundingClientRect();
                const calculator = document.getElementById('calc-controls').getBoundingClientRect();
                const scientificPanel = document.querySelector(
                    '[data-panel="scientific-tools"]'
                ).getBoundingClientRect();
                return {
                    triggerLeft: trigger.left,
                    contained: trigger.left >= cameraTools.left && trigger.right <= cameraTools.right,
                    verticallyContained: trigger.top >= cameraTools.top && trigger.bottom <= cameraTools.bottom,
                    calculatorInTopBar: calculator.top < document.getElementById(
                        'top-bar'
                    ).getBoundingClientRect().bottom,
                    calculatorInsideRelaxation:
                        calculator.top >= scientificPanel.top
                        && calculator.bottom <= scientificPanel.bottom
                };
            }""")
            assert viewport_tools['contained'] is True
            assert viewport_tools['verticallyContained'] is True
            assert viewport_tools['calculatorInTopBar'] is False
            assert viewport_tools['calculatorInsideRelaxation'] is True
            click_view_control(page, '#btn-lighting-toggle')
            page.locator('#lighting-card').evaluate("""async card => {
                await Promise.all(card.getAnimations().map(animation => animation.finished));
            }""")
            lighting_panel_geometry = page.evaluate("""() => {
                const trigger = document.getElementById('btn-lighting-toggle').getBoundingClientRect();
                const card = document.getElementById('lighting-card').getBoundingClientRect();
                const toolbar = document.getElementById('viewport-camera-tools').getBoundingClientRect();
                return {
                    triggerRight: trigger.right,
                    cardRight: card.right,
                    cardTop: card.top,
                    toolbarBottom: toolbar.bottom
                };
            }""")
            assert lighting_panel_geometry['cardRight'] <= lighting_panel_geometry['triggerRight'] + 1.5
            assert lighting_panel_geometry['cardTop'] >= lighting_panel_geometry['toolbarBottom'] + 4
            page.select_option('#lighting-mode', 'studio-shadow')
            page.check('#chk-sun-gizmo')
            page.fill('#sun-position-x', '3')
            page.fill('#sun-position-y', '-3')
            page.fill('#sun-position-z', '4')
            page.wait_for_function("window.__ASE_APP__.renderer.sunGizmoGroup.visible")
            shadow_state = page.evaluate("""() => ({
                mode: window.__ASE_APP__.renderer.lightingOptions.lightingMode,
                shadowMap: window.__ASE_APP__.renderer.renderer.shadowMap.enabled,
                sunShadow: window.__ASE_APP__.renderer.studioSunLight.castShadow,
                modelingLights: window.__ASE_APP__.renderer.modelingLightGroup.visible,
                studioLights: window.__ASE_APP__.renderer.studioLightGroup.visible
            })""")
            assert shadow_state == {
                "mode": "studio-shadow",
                "shadowMap": True,
                "sunShadow": True,
                "modelingLights": False,
                "studioLights": True,
            }
            page.click('#btn-lighting-close')

            handle = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const point = app.renderer.sunGizmoGroup.userData.positionHandle.position.clone();
                point.project(app.renderer.camera);
                const rect = app.renderer.domElement.getBoundingClientRect();
                return {
                    x: rect.left + (point.x + 1) * rect.width / 2,
                    y: rect.top + (-point.y + 1) * rect.height / 2
                };
            }""")
            before_drag = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice()
            })""")
            page.mouse.move(handle["x"], handle["y"])
            page.mouse.down()
            page.mouse.move(handle["x"] + 44, handle["y"] - 28, steps=6)
            page.mouse.up()
            after_direct_drag = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice(),
                selected: window.__ASE_APP__.state.sunSelected,
                rendererSelected: window.__ASE_APP__.renderer.sunGizmoSelected
            })""")
            assert after_direct_drag["position"] == pytest.approx(before_drag["position"])
            assert after_direct_drag["target"] == pytest.approx(before_drag["target"])
            assert after_direct_drag["selected"] == "source"
            assert after_direct_drag["rendererSelected"] == "source"

            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('2')
            page.keyboard.press('Enter')
            after_move = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice(),
                mode: window.__ASE_APP__.transform.mode
            })""")
            assert after_move["position"] == pytest.approx([
                before_drag["position"][0] + 2,
                before_drag["position"][1],
                before_drag["position"][2],
            ])
            assert after_move["target"] == pytest.approx([
                before_drag["target"][0] + 2,
                before_drag["target"][1],
                before_drag["target"][2],
            ])
            assert after_move["mode"] == 'IDLE'

            direction_before_rotate = [
                after_move["target"][axis] - after_move["position"][axis]
                for axis in range(3)
            ]
            page.keyboard.press('r')
            page.keyboard.press('z')
            page.keyboard.type('90')
            page.keyboard.press('Enter')
            after_rotate = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice()
            })""")
            direction_after_rotate = [
                after_rotate["target"][axis] - after_rotate["position"][axis]
                for axis in range(3)
            ]
            assert after_rotate["position"] == pytest.approx(after_move["position"])
            assert direction_after_rotate == pytest.approx([
                -direction_before_rotate[1],
                direction_before_rotate[0],
                direction_before_rotate[2],
            ])

            page.keyboard.press('r')
            page.keyboard.press('z')
            mouse_rotation = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const before = app.renderer.lightingOptions.sunTarget.map(
                    (value, axis) => value - app.renderer.lightingOptions.sunPosition[axis]
                );
                const pivot = app.state.rotationScreenPivot;
                app.updateRotationFromPointer(pivot.x + 90, pivot.y);
                app.updateRotationFromPointer(pivot.x, pivot.y + 90);
                app.applyTransformPreview();
                const after = app.renderer.lightingOptions.sunTarget.map(
                    (value, axis) => value - app.renderer.lightingOptions.sunPosition[axis]
                );
                return {
                    before,
                    after,
                    pointerAngle: app.transform.rotationAngle,
                    sunAngle: app.sunTransformRotation().angle,
                };
            }""")
            assert mouse_rotation["pointerAngle"] == pytest.approx(-1.57079632679, abs=1e-5)
            assert mouse_rotation["sunAngle"] == pytest.approx(1.57079632679, abs=1e-5)
            assert mouse_rotation["after"] == pytest.approx([
                -mouse_rotation["before"][1],
                mouse_rotation["before"][0],
                mouse_rotation["before"][2],
            ])
            page.keyboard.press('Escape')

            page.evaluate("window.__ASE_APP__.setSunSelected('target')")
            target_selection = page.evaluate("""() => ({
                selected: window.__ASE_APP__.state.sunSelected,
                rendererSelected: window.__ASE_APP__.renderer.sunGizmoSelected
            })""")
            assert target_selection == {"selected": "target", "rendererSelected": "target"}

            page.keyboard.press('g')
            page.keyboard.press('y')
            page.keyboard.type('3')
            page.keyboard.press('Enter')
            after_target_move = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice()
            })""")
            assert after_target_move["position"] == pytest.approx(after_rotate["position"])
            assert after_target_move["target"] == pytest.approx([
                after_rotate["target"][0],
                after_rotate["target"][1] + 3,
                after_rotate["target"][2],
            ])

            direction_before_target_rotate = [
                after_target_move["target"][axis] - after_target_move["position"][axis]
                for axis in range(3)
            ]
            page.keyboard.press('r')
            target_rotate_pivot = page.evaluate("window.__ASE_APP__.transform.pivot.toArray()")
            assert target_rotate_pivot == pytest.approx(after_target_move["position"])
            page.keyboard.press('z')
            page.keyboard.type('90')
            page.keyboard.press('Enter')
            after_target_rotate = page.evaluate("""() => ({
                position: window.__ASE_APP__.renderer.lightingOptions.sunPosition.slice(),
                target: window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice()
            })""")
            direction_after_target_rotate = [
                after_target_rotate["target"][axis] - after_target_rotate["position"][axis]
                for axis in range(3)
            ]
            assert after_target_rotate["position"] == pytest.approx(after_target_move["position"])
            assert direction_after_target_rotate == pytest.approx([
                -direction_before_target_rotate[1],
                direction_before_target_rotate[0],
                direction_before_target_rotate[2],
            ])

            page.keyboard.press('g')
            page.keyboard.press('z')
            page.keyboard.type('2')
            page.keyboard.press('Escape')
            after_cancel = page.evaluate("window.__ASE_APP__.renderer.lightingOptions.sunTarget.slice()")
            assert after_cancel == pytest.approx(after_target_rotate["target"])

            directional_shadow = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const originalPositions = window.__ASE_APP__.state.atoms.positions.map(position => position.slice());
                const shiftedPositions = originalPositions.map(([x, y, z]) => [x + 120, y - 80, z + 45]);
                renderer.updatePositions(shiftedPositions);
                renderer.fitSunShadowCamera();
                const bounds = renderer.lightingStructureBounds();
                const center = bounds.getCenter(renderer.studioSunTarget.position.clone());
                const semanticDirection = renderer.studioSunTarget.position.clone()
                    .fromArray(renderer.lightingOptions.sunTarget)
                    .sub(renderer.studioSunLight.position.clone().fromArray(renderer.lightingOptions.sunPosition))
                    .normalize();
                const effectiveDirection = renderer.studioSunTarget.position.clone()
                    .sub(renderer.studioSunLight.position).normalize();
                const camera = renderer.studioSunLight.shadow.camera;
                camera.updateMatrixWorld(true);
                const inside = renderer.boxCorners(bounds).every(corner => {
                    const point = corner.clone().applyMatrix4(camera.matrixWorldInverse);
                    return point.x >= camera.left && point.x <= camera.right &&
                        point.y >= camera.bottom && point.y <= camera.top &&
                        -point.z >= camera.near && -point.z <= camera.far;
                });
                const result = {
                    directional: renderer.studioSunLight.isDirectionalLight,
                    center: center.toArray(),
                    effectiveTarget: renderer.studioSunTarget.position.toArray(),
                    semanticDirection: semanticDirection.toArray(),
                    effectiveDirection: effectiveDirection.toArray(),
                    inside
                };
                renderer.updatePositions(originalPositions);
                return result;
            }""")
            assert directional_shadow["directional"] is True
            assert max(abs(value) for value in directional_shadow["center"]) > 40
            assert directional_shadow["effectiveTarget"] == pytest.approx(directional_shadow["center"])
            assert directional_shadow["effectiveDirection"] == pytest.approx(
                directional_shadow["semanticDirection"]
            )
            assert directional_shadow["inside"] is True
            lighting_export = page.evaluate("window.__ASE_APP__.currentLightingForExport()")
            assert lighting_export["mode"] == "studio-shadow"
            assert lighting_export["intensity"] == pytest.approx(2.2)
            assert lighting_export["position"] == pytest.approx(after_target_rotate["position"])
            assert lighting_export["target"] == pytest.approx(after_target_rotate["target"])
            assert lighting_export["color"] == pytest.approx([1.0, 0.960784, 0.87451])

            export_contract = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const liveCamera = renderer.camera;
                const before = {
                    position: liveCamera.position.toArray(),
                    projection: liveCamera.projectionMatrix.elements.slice()
                };
                const viewport = renderer.exportCameraSetup(640, 640, { scaleMode: 'viewport' });
                const physical = renderer.exportCameraSetup(1000, 500, {
                    scaleMode: 'physical',
                    pixelsPerAngstrom: 100
                });
                const originalGeometry = renderer.atomMeshes.children[0].geometry;
                const dataUrl = renderer.exportPNG(640, 360, {
                    renderMode: 'studio-shadow',
                    sunIntensity: 2.6,
                    sunPosition: [4, -5, 7],
                    sunTarget: [0, 0, 0],
                    includeGrid: false,
                    includeAxes: false,
                    scaleMode: 'viewport',
                    sphereQuality: 'ultra',
                    sphereQualityScale: 1.5
                });
                return {
                    prefix: dataUrl.slice(0, 22),
                    dataUrl,
                    cloned: viewport.camera !== liveCamera,
                    viewportAspect: viewport.camera.isPerspectiveCamera
                        ? viewport.camera.aspect
                        : Math.abs(
                            (viewport.camera.right - viewport.camera.left) /
                            (viewport.camera.top - viewport.camera.bottom)
                        ),
                    viewportRender: [viewport.renderWidth, viewport.renderHeight],
                    viewportOffset: [viewport.offsetX, viewport.offsetY],
                    physicalSpan: [
                        (physical.camera.right - physical.camera.left) / physical.camera.zoom,
                        (physical.camera.top - physical.camera.bottom) / physical.camera.zoom
                    ],
                    geometryRestored: renderer.atomMeshes.children[0].geometry === originalGeometry,
                    after: {
                        position: liveCamera.position.toArray(),
                        projection: liveCamera.projectionMatrix.elements.slice()
                    },
                    before
                };
            }""")
            assert export_contract["prefix"] == "data:image/png;base64,"
            assert export_contract["cloned"] is True
            assert export_contract["viewportAspect"] == pytest.approx(1.0)
            assert export_contract["viewportRender"] == [640, 640]
            assert export_contract["viewportOffset"] == [0, 0]
            assert export_contract["physicalSpan"] == pytest.approx([10.0, 5.0])
            assert export_contract["geometryRestored"] is True
            assert export_contract["after"]["position"] == pytest.approx(
                export_contract["before"]["position"]
            )
            assert export_contract["after"]["projection"] == pytest.approx(
                export_contract["before"]["projection"]
            )
            exported_size = page.evaluate("""async dataUrl => {
                const image = new Image();
                const loaded = new Promise((resolve, reject) => {
                    image.onload = resolve;
                    image.onerror = reject;
                });
                image.src = dataUrl;
                await loaded;
                return [image.naturalWidth, image.naturalHeight];
            }""", export_contract["dataUrl"])
            assert exported_size == [640, 360]

            open_editor_route(page, 'view')
            page.fill('#atomic-scale', '80')
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.currentPixelsPerAngstrom() - 80) < 0.02")
            open_editor_route(page, 'export')
            open_editor_route(page, 'render-image')
            page.click('#btn-export-image')
            assert page.locator('#export-framing-mode').is_visible()
            assert page.locator('#export-pixels-per-angstrom').is_visible()
            page.select_option('#export-framing-mode', 'physical')
            page.click('#export-copy-viewport-scale')
            page.fill('#export-width', '1600')
            page.fill('#export-height', '800')
            assert 'Output scale 80.00 px/Å' in page.locator('#export-scale-note').inner_text()
            assert '20.00 Å × 10.00 Å' in page.locator('#export-scale-note').inner_text()
            page.select_option('#export-sphere-quality', 'auto')
            page.fill('#export-smoothness-scale', '1.5')
            assert '48 sphere segments' in page.locator('#export-smoothness-note').inner_text()
            page.click('#modal-close')

            click_view_control(page, '#btn-lighting-toggle')
            page.select_option('#lighting-mode', 'modeling')
            page.wait_for_function("!window.__ASE_APP__.renderer.renderer.shadowMap.enabled")
            page.wait_for_timeout(100)
            start = page.evaluate("window.__ASE_APP__.renderer.renderCount")
            time.sleep(0.35)
            end = page.evaluate("window.__ASE_APP__.renderer.renderCount")
            assert end == start

            page.click('#btn-lighting-close')
            page.click('#editor-inspector-toggle')
            page.wait_for_function("document.body.classList.contains('inspector-collapsed')")
            page.set_viewport_size({"width": 390, "height": 844})
            # Narrow screens place the complete workbench below the viewport.
            # Its desktop collapse handle is intentionally absent.
            page.wait_for_function("document.getElementById('inspector').getBoundingClientRect().width === innerWidth")
            assert not page.locator('#editor-inspector-toggle').is_visible()
            mobile = page.evaluate("""() => {
                const panel = document.getElementById('inspector').getBoundingClientRect();
                const viewport = document.getElementById('app-viewport').getBoundingClientRect();
                const light = document.getElementById('btn-lighting-toggle').getBoundingClientRect();
                return {panelTop: panel.top, viewportBottom: viewport.bottom,
                    lightLeft: light.left, lightRight: light.right, width: innerWidth};
            }""")
            assert mobile['panelTop'] >= mobile['viewportBottom'] - 1
            assert 0 <= mobile['lightLeft'] < mobile['lightRight'] <= mobile['width']
            click_view_control(page, '#btn-lighting-toggle')
            assert page.locator('#lighting-mode').is_visible()
            page.click('#btn-lighting-close')

            browser.close()
    finally:
        editor.close()


def test_grid_button_and_ordered_distance_angle_torsion_measurements():
    positions = np.array([
        [-3.0, -1.0, 0.0],
        [-1.0, -1.0, 0.0],
        [0.5, 0.5, 0.0],
        [2.5, 0.5, 1.2],
        [4.5, 3.5, 0.0],
    ])
    atoms = Atoms("H5", positions=positions, cell=[14.0, 12.0, 10.0], pbc=False)
    set_atom_labels(atoms, ["H", "H", "H_alt", "H_alt", "H_alt"])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 5")

            grid_state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const button = document.getElementById('btn-grid-toggle');
                const rect = button.getBoundingClientRect();
                return {
                    state: app.state.display.showGrid,
                    visible: app.renderer.gridGroup.visible,
                    checked: document.getElementById('chk-grid').checked,
                    pressed: button.getAttribute('aria-pressed'),
                    buttonVisible: rect.width > 0 && rect.height > 0 &&
                        rect.left >= 0 && rect.right <= window.innerWidth
                };
            }""")
            assert grid_state == {
                "state": True,
                "visible": True,
                "checked": True,
                "pressed": "true",
                "buttonVisible": True,
            }
            click_view_control(page, '#btn-grid-toggle')
            page.wait_for_function("window.__ASE_APP__.renderer.gridGroup.visible === false")
            assert page.evaluate("""() => ({
                state: window.__ASE_APP__.state.display.showGrid,
                checked: document.getElementById('chk-grid').checked,
                pressed: document.getElementById('btn-grid-toggle').getAttribute('aria-pressed'),
                label: document.getElementById('btn-grid-toggle').getAttribute('aria-label')
            })""") == {
                "state": False,
                "checked": False,
                "pressed": "false",
                "label": "Show viewport grid",
            }
            click_view_control(page, '#btn-grid-toggle')
            page.wait_for_function("window.__ASE_APP__.renderer.gridGroup.visible === true")

            points = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const target = renderer.controls.target;
                target.set(0.5, 0.5, 0);
                renderer.camera.position.set(0.5, 0.5, 22);
                renderer.camera.up.set(0, 1, 0);
                renderer.camera.lookAt(target);
                renderer.camera.updateMatrixWorld(true);
                app.completeCameraViewChange('ordered-measurement-test');
                const rect = renderer.domElement.getBoundingClientRect();
                return app.state.atoms.positions.map((values, index) => {
                    const position = renderer.getAtomPosition(index).clone().project(renderer.camera);
                    return {
                        x: rect.left + (position.x + 1) * rect.width / 2,
                        y: rect.top + (1 - position.y) * rect.height / 2
                    };
                });
            }""")

            def click_atom(index, additive=False):
                point = page.evaluate("""index => {
                    const renderer = window.__ASE_APP__.renderer;
                    return renderer.projectWorldToClient(
                        renderer.atomMeshByIndex.get(index).position
                    );
                }""", index)
                if additive:
                    page.keyboard.down("Shift")
                page.mouse.click(point["x"], point["y"])
                if additive:
                    page.keyboard.up("Shift")
                page.wait_for_function(
                    f"window.__ASE_APP__.selectionCount() === {index + 1}", timeout=5000
                )

            def measurement_state():
                return page.evaluate("""() => {
                    const overlay = document.getElementById('measurement-overlay');
                    const badges = [...overlay.querySelectorAll('.measure-atom-badge')];
                    const boxes = badges.map(badge => {
                        const rect = badge.getBoundingClientRect();
                        return {left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom};
                    });
                    const overlaps = boxes.some((a, index) => boxes.slice(index + 1).some(b =>
                        Math.min(a.right, b.right) > Math.max(a.left, b.left) &&
                        Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top)
                    ));
                    return {
                        order: [...window.__ASE_APP__.state.selectionOrder],
                        kind: overlay.dataset.measureKind,
                        hidden: overlay.classList.contains('hidden'),
                        labels: badges.map(badge => badge.textContent),
                        references: badges.map(badge => badge.dataset.reference),
                        connectors: overlay.querySelectorAll('.measure-connector').length,
                        torsionAxes: overlay.querySelectorAll('.measure-torsion-axis').length,
                        angleArcs: overlay.querySelectorAll('.measure-angle-arc').length,
                        values: [...overlay.querySelectorAll('.measure-value-badge text')]
                            .map(value => value.textContent),
                        detail: document.getElementById('selected-measure').innerText,
                        summary: document.getElementById('selection-measure-value').innerText,
                        overlaps
                    };
                }""")

            click_atom(0)
            page.wait_for_function("""() => (
                document.getElementById('selected-measure').innerText.includes(
                    '[ASE] atomic_number = 1'
                )
            )""")
            one = measurement_state()
            assert one["order"] == ["atom:0"]
            assert one["kind"] == "none"
            assert one["labels"] == []
            assert one["references"] == []
            assert one["connectors"] == 0
            assert one["detail"].startswith("Element: H")
            assert "Element: H" in one["detail"]
            assert "Label: H" in one["detail"]
            assert "Position (Cartesian): (-3.000000, -1.000000, 0.000000) A" in one["detail"]
            assert "[ASE] atomic_number = 1" in one["detail"]
            assert "[ASE] mass = " in one["detail"]
            assert "[ASE] tag = 0" in one["detail"]
            assert "Element: H" in one["summary"] and "Label: H" in one["summary"]
            assert "[ASE] atomic_number = 1" in one["summary"]

            click_atom(1, additive=True)
            two = measurement_state()
            assert two["order"] == ["atom:0", "atom:1"]
            assert two["kind"] == "distance"
            assert two["labels"] == ["a1", "a2"]
            assert two["connectors"] == 1
            assert "Direct: d(a1-a2) = 2.0000 A" in two["detail"]
            assert "MIC: d(a1-a2) = 2.0000 A" in two["detail"]
            assert two["summary"] == (
                "Distance a1-a2 | Direct 2.0000 A | MIC 2.0000 A"
            )
            assert two["values"] == ["Direct 2.000 | MIC 2.000 A"]
            assert two["overlaps"] is False

            click_atom(2, additive=True)
            three = measurement_state()
            assert three["order"] == ["atom:0", "atom:1", "atom:2"]
            assert three["kind"] == "angle"
            assert three["labels"] == ["a1", "a2", "a3"]
            assert three["connectors"] == 2
            assert three["angleArcs"] == 1
            assert three["torsionAxes"] == 0
            assert "Direct: d(a1-a2) = 2.0000 A" in three["detail"]
            assert "MIC:" not in three["detail"]
            assert "angle(a1-a2-a3) = 135.00 deg" in three["detail"]
            assert three["summary"] == (
                "Angle a1-a2-a3 | Direct 135.00 deg"
            )
            assert three["values"] == ["Direct 135.0 deg"]
            assert three["overlaps"] is False

            click_atom(3, additive=True)
            four = measurement_state()
            first = positions[1] - positions[0]
            middle = positions[2] - positions[1]
            last = positions[3] - positions[2]
            first_normal = np.cross(first, middle)
            second_normal = np.cross(middle, last)
            first_normal /= np.linalg.norm(first_normal)
            second_normal /= np.linalg.norm(second_normal)
            expected_torsion = math.degrees(math.atan2(
                np.dot(
                    np.cross(first_normal, second_normal),
                    middle / np.linalg.norm(middle),
                ),
                np.dot(first_normal, second_normal),
            ))
            ase_torsion = atoms.get_dihedral(0, 1, 2, 3, mic=False)
            ase_signed_torsion = (
                ase_torsion - 360.0 if ase_torsion > 180.0 else ase_torsion
            )
            assert expected_torsion == pytest.approx(ase_signed_torsion, abs=1e-8)
            browser_torsion = page.evaluate(
                "() => window.__ASE_APP__.selectionTorsion(...window.__ASE_APP__.selectionEntries())"
            )
            assert browser_torsion == pytest.approx(expected_torsion, abs=1e-8)
            assert four["order"] == ["atom:0", "atom:1", "atom:2", "atom:3"]
            assert four["kind"] == "torsion"
            assert four["labels"] == ["a1", "a2", "a3", "a4"]
            assert four["connectors"] == 3
            assert four["torsionAxes"] == 1
            assert four["angleArcs"] == 0
            assert "torsion(a1-a2-a3-a4)" in four["detail"]
            assert "MIC:" not in four["detail"]
            assert four["summary"].startswith("Torsion a1-a2-a3-a4")
            assert four["summary"] == (
                f"Torsion a1-a2-a3-a4 | Direct {expected_torsion:.2f} deg"
            )
            assert four["values"] == [f"Direct {expected_torsion:.1f} deg"]
            assert four["overlaps"] is False

            click_atom(4, additive=True)
            five = measurement_state()
            assert five["kind"] == "none"
            assert five["hidden"] is True
            assert five["labels"] == []
            assert five["connectors"] == 0
            assert five["detail"] == "5 atoms selected | H: 2, H_alt: 3"
            assert five["summary"] == "5 atoms selected | H: 2, H_alt: 3"

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Alt+a")
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 0")
            page.wait_for_function("""() => {
                const camera = window.__ASE_APP__.renderer.camera;
                const signature = [...camera.position.toArray(), ...camera.quaternion.toArray(), camera.zoom]
                    .map(value => value.toFixed(4)).join(',');
                const now = performance.now();
                if (window.__measureCameraSignature !== signature) {
                    window.__measureCameraSignature = signature;
                    window.__measureCameraStableSince = now;
                    return false;
                }
                return now - window.__measureCameraStableSince > 120;
            }""")
            box_points = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return [0, 1, 2].map(index => renderer.projectWorldToClient(
                    renderer.atomMeshByIndex.get(index).position
                ));
            }""")
            left = min(point["x"] for point in box_points) - 10
            right = max(point["x"] for point in box_points) + 10
            top = min(point["y"] for point in box_points) - 10
            bottom = max(point["y"] for point in box_points) + 10
            page.mouse.move(left, top)
            page.mouse.down()
            page.mouse.move(right, bottom, steps=8)
            page.mouse.up()
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 3", timeout=5000)
            boxed = measurement_state()
            assert boxed["order"] == ["atom:0", "atom:1", "atom:2"]
            assert boxed["kind"] == "none"
            assert boxed["labels"] == []
            assert boxed["references"] == []
            assert boxed["connectors"] == 0
            assert boxed["angleArcs"] == 0
            assert boxed["summary"] == "3 atoms selected | H: 2, H_alt: 1"
            assert boxed["detail"] == boxed["summary"]
            assert boxed["overlaps"] is False
            browser.close()
    finally:
        editor.close()


def test_live_view_axes_and_unit_cell_toggles_control_viewport_guides():
    atoms = Atoms(
        "Si2",
        positions=[[1.0, 1.0, 1.0], [3.0, 3.0, 3.0]],
        cell=[6.0, 7.0, 8.0],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
        show_axes=True,
        show_cell=True,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1360, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.cellGroup?.children?.length > 0"
            )
            _expand_inspector(page)
            open_editor_route(page, 'view')

            assert page.locator("#chk-axes").is_checked()
            open_editor_route(page, 'cell-replication')
            assert page.locator("#chk-cell").is_checked()
            assert page.evaluate("""() => ({
                axes: window.__ASE_APP__.renderer.axesHelper.visible,
                cell: window.__ASE_APP__.renderer.cellGroup.visible
            })""") == {"axes": True, "cell": True}

            page.uncheck("#chk-cell")
            open_editor_route(page, 'view')
            page.uncheck("#chk-axes")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.display.showAxes === false
                    && app.state.display.showCell === false
                    && app.renderer.axesHelper.visible === false
                    && app.renderer.cellGroup.visible === false;
            }""")

            page.check("#chk-axes")
            open_editor_route(page, 'cell-replication')
            page.check("#chk-cell")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.display.showAxes === true
                    && app.state.display.showCell === true
                    && app.renderer.axesHelper.visible === true
                    && app.renderer.cellGroup.visible === true;
            }""")
            browser.close()
    finally:
        editor.close()


def test_periodic_measurement_reports_direct_and_mic_values():
    atoms = Atoms(
        "HH",
        positions=[[0.5, 0.0, 0.0], [9.5, 0.0, 0.0]],
        cell=[10.0, 8.0, 8.0],
        pbc=[True, False, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2"
            )
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.applySelectionAction({references: [0, 1], origin: 'semantic', measurement: 'ordered'});
            }""")
            page.wait_for_function(
                "document.getElementById('selected-measure').innerText.includes('Direct:')"
            )
            measured = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    direct: app.selectionDistance(0, 1, {mic: false}),
                    mic: app.selectionDistance(0, 1, {mic: true}),
                    detail: document.getElementById('selected-measure').innerText,
                    summary: document.getElementById('selection-measure-value').innerText,
                    overlayValues: [...document.querySelectorAll(
                        '.measure-value-badge text'
                    )].map(value => value.textContent),
                    background: `#${app.renderer.scene.background.getHexString()}`,
                    backgroundMode: app.state.display.viewportBackground,
                };
            }""")
            assert measured["direct"] == pytest.approx(9.0)
            assert measured["mic"] == pytest.approx(1.0)
            assert "Direct: d(a1-a2) = 9.0000 A" in measured["detail"]
            assert "MIC: d(a1-a2) = 1.0000 A" in measured["detail"]
            assert measured["summary"] == (
                "Distance a1-a2 | Direct 9.0000 A | MIC 1.0000 A"
            )
            assert measured["overlayValues"] == [
                "Direct 9.000 | MIC 1.000 A"
            ]
            assert measured["background"] == "#ffffff"
            assert measured["backgroundMode"] == "white"
            browser.close()
    finally:
        editor.close()


def test_auto_bond_defaults_keep_metal_pairs_clean_and_metal_ligands_visible():
    atoms = Atoms(
        "Cu2O",
        positions=[
            [0.0, 0.0, 0.0],
            [2.8, 0.0, 0.0],
            [0.0, 2.47, 0.0],
        ],
        cell=[12.0, 12.0, 12.0],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3"
            )
            page.wait_for_function(
                "JSON.stringify(window.__ASE_APP__.renderer.bondPairs) === '[[0,2]]'"
            )
            defaults = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return {
                    cuCu: renderer.bondCutoffForPair(0, 1),
                    cuO: renderer.bondCutoffForPair(0, 2),
                    pairs: renderer.bondPairs
                };
            }""")
            assert defaults["cuCu"] == pytest.approx(0.0)
            assert defaults["cuO"] == pytest.approx(2.48)
            assert defaults["pairs"] == [[0, 2]]

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.bondMode = 'pairwise';
                app.state.display.pairwiseBondCutoffs = {'Cu-Cu': 3.0};
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_function(
                "JSON.stringify(window.__ASE_APP__.renderer.bondPairs) === '[[0,1]]'"
            )
            browser.close()
    finally:
        editor.close()


def test_cell_local_bonds_clip_at_the_displayed_supercell_boundary():
    atoms = Atoms(
        "CCCC",
        scaled_positions=[
            [0.95, 0.20, 0.25],
            [0.05, 0.20, 0.25],
            [0.70, 0.95, 0.75],
            [0.70, 0.05, 0.75],
        ],
        cell=[[4.0, 0.0, 0.0], [1.2, 3.6, 0.0], [0.0, 0.0, 8.0]],
        pbc=[True, True, False],
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 4")

            # The two nearest C-C images lie across +a and +b. A single
            # displayed cell correctly clips both at its outer boundary.
            page.wait_for_function("window.__ASE_APP__.renderer.bondPairs.length === 0")
            assert page.locator('#app-viewport canvas').get_attribute(
                'data-supercell-bridge-bond-count'
            ) == '0'

            _expand_inspector(page)
            open_editor_route(page, 'cell-replication')
            page.fill('#super-x', '2')
            page.keyboard.press('Tab')
            page.wait_for_function("window.__ASE_APP__.state.display.supercell[0] === 2")
            page.wait_for_function(
                "document.querySelector('#app-viewport canvas').dataset.supercellBridgeBondCount === '1'"
            )
            doubled = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const meshes = renderer.supercellGroup.children.filter(
                    child => child.userData.supercellBonds
                );
                return {
                    basePairs: renderer.bondPairs.length,
                    records: renderer.supercellBridgeBondRecords.map(record => ({
                        i: record.i,
                        j: record.j,
                        imageOffset: record.imageOffset
                    })),
                    bridgeSegments: meshes.reduce((sum, mesh) => sum +
                        mesh.userData.bondInstances.filter(instance => instance.bridge).length, 0),
                    totalSegments: meshes.reduce((sum, mesh) => sum + mesh.count, 0)
                };
            }""")
            assert doubled == {
                "basePairs": 0,
                "records": [{"i": 0, "j": 1, "imageOffset": [1, 0, 0]}],
                "bridgeSegments": 2,
                "totalSegments": 2,
            }

            # Three cells contain two internal boundaries. There is no third
            # bond through the outer edge of the displayed supercell.
            page.fill('#super-x', '3')
            page.keyboard.press('Tab')
            page.wait_for_function(
                "document.querySelector('#app-viewport canvas').dataset.supercellBridgeBondCount === '2'"
            )
            tripled = page.evaluate("""() => {
                const meshes = window.__ASE_APP__.renderer.supercellGroup.children.filter(
                    child => child.userData.supercellBonds
                );
                return {
                    bridgeSegments: meshes.reduce((sum, mesh) => sum +
                        mesh.userData.bondInstances.filter(instance => instance.bridge).length, 0),
                    totalSegments: meshes.reduce((sum, mesh) => sum + mesh.count, 0)
                };
            }""")
            assert tripled == {"bridgeSegments": 4, "totalSegments": 4}

            # A 2x2x1 display contains two internal a-boundary bonds (one per
            # b row) and two internal b-boundary bonds (one per a column).
            page.fill('#super-x', '2')
            page.fill('#super-y', '2')
            page.keyboard.press('Tab')
            page.wait_for_function(
                "document.querySelector('#app-viewport canvas').dataset.supercellBridgeBondCount === '4'"
            )
            doubled_xy = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const meshes = renderer.supercellGroup.children.filter(
                    child => child.userData.supercellBonds
                );
                return {
                    records: renderer.supercellBridgeBondRecords.map(record => ({
                        i: record.i,
                        j: record.j,
                        imageOffset: record.imageOffset
                    })),
                    bridgeSegments: meshes.reduce((sum, mesh) => sum +
                        mesh.userData.bondInstances.filter(instance => instance.bridge).length, 0),
                    totalSegments: meshes.reduce((sum, mesh) => sum + mesh.count, 0)
                };
            }""")
            assert doubled_xy == {
                "records": [
                    {"i": 0, "j": 1, "imageOffset": [1, 0, 0]},
                    {"i": 2, "j": 3, "imageOffset": [0, 1, 0]},
                ],
                "bridgeSegments": 8,
                "totalSegments": 8,
            }
            browser.close()
    finally:
        editor.close()


def test_interactive_bonds_reinfer_live_and_cutoffs_survive_structure_updates():
    atoms = Atoms(
        "CC",
        positions=[[0.0, 0.0, 0.0], [0.7, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=False,
    )
    set_atom_labels(atoms, ["C_left", "C_right"])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")
            page.wait_for_function("window.__ASE_APP__.renderer.bondPairs.length === 1")

            _expand_inspector(page)
            open_editor_route(page, 'appearance')
            _open_panel(page, 'bonding')
            page.select_option('#bond-mode', 'pairwise')
            cutoff = page.locator('.pairwise-bond-max[data-pair-key="C_left-C_right"]')
            assert cutoff.count() == 1
            cutoff.fill('0.90')
            page.wait_for_function(
                "Math.abs(window.__ASE_APP__.state.display.pairwiseBondCutoffs['C_left-C_right'] - 0.9) < 1e-9"
            )
            cutoff.fill('0')
            page.wait_for_function(
                "window.__ASE_APP__.state.display.pairwiseBondCutoffs['C_left-C_right'] === 0 && "
                "window.__ASE_APP__.renderer.bondPairs.length === 0"
            )
            cutoff.fill('0.90')
            page.wait_for_function("window.__ASE_APP__.renderer.bondPairs.length === 1")
            assert page.locator('.pairwise-bond-min').count() == 0
            initial_width = page.evaluate(
                "window.__ASE_APP__.state.display.pairwiseLabelColumnWidth"
            )
            resizer = page.locator("#pairwise-label-column-resizer")
            resizer_box = resizer.bounding_box()
            assert resizer_box is not None
            page.mouse.move(
                resizer_box["x"] + resizer_box["width"] / 2,
                resizer_box["y"] + resizer_box["height"] / 2,
            )
            page.mouse.down()
            page.mouse.move(
                resizer_box["x"] + resizer_box["width"] / 2 + 48,
                resizer_box["y"] + resizer_box["height"] / 2,
            )
            page.mouse.up()
            page.wait_for_function(
                "before => window.__ASE_APP__.state.display.pairwiseLabelColumnWidth > before + 35",
                arg=initial_width,
            )
            resized = page.evaluate("""() => ({
                state: window.__ASE_APP__.state.display.pairwiseLabelColumnWidth,
                snapshot: window.__ASE_APP__.designSettingsSnapshot().display.pairwiseLabelColumnWidth,
                css: getComputedStyle(document.getElementById('pairwise-bond-panel'))
                    .getPropertyValue('--pair-label-width').trim()
            })""")
            assert resized["state"] == resized["snapshot"]
            assert resized["css"] == f'{resized["state"]}px'

            page.evaluate("""() => {
                document.activeElement?.blur();
                const app = window.__ASE_APP__;
                app.state.selected.clear();
                app.state.selected.add(1);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")

            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('1.0')
            page.wait_for_function(
                "window.__ASE_APP__.transform.mode === 'MOVE' && "
                "window.__ASE_APP__.renderer.bondPairs.length === 0"
            )

            page.keyboard.press('Enter')
            page.wait_for_function("window.__ASE_APP__.transform.mode === 'IDLE'")
            page.evaluate("async () => { await window.__ASE_APP__.pendingApply; }")
            persisted = page.evaluate("""() => ({
                mode: window.__ASE_APP__.state.display.bondMode,
                cutoff: window.__ASE_APP__.state.display.pairwiseBondCutoffs['C_left-C_right'],
                input: Number(document.querySelector('.pairwise-bond-max[data-pair-key="C_left-C_right"]').value),
                bonds: window.__ASE_APP__.renderer.bondPairs.length
            })""")
            assert persisted == {
                "mode": "pairwise",
                "cutoff": 0.9,
                "input": 0.9,
                "bonds": 0,
            }

            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('-1.0')
            page.wait_for_function(
                "window.__ASE_APP__.transform.mode === 'MOVE' && "
                "window.__ASE_APP__.renderer.bondPairs.length === 1"
            )
            page.keyboard.press('Escape')
            page.wait_for_function(
                "window.__ASE_APP__.transform.mode === 'IDLE' && "
                "window.__ASE_APP__.renderer.bondPairs.length === 0"
            )

            relabeled = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.pairwiseBondCutoffs['C_left-C_right'] = 1.23;
                app.state.display.pairwiseBondRanges['C_left-C_right'] = {
                    enabled: true,
                    min: 0,
                    max: 1.23
                };
                app.renameAtomLabelForVisualization('C_left', 'C_custom', [0], 'C', {preserveAppearance: true});
                return {
                    labels: [...app.state.atoms.symbols],
                    order: [...app.state.labelOrder],
                    cutoff: app.state.display.pairwiseBondCutoffs['C_custom-C_right'],
                    rendererCutoff: app.renderer.bondCutoffForPair(0, 1),
                    input: Number(document.querySelector('.pairwise-bond-max[data-pair-key="C_custom-C_right"]')?.value),
                };
            }""")
            assert relabeled == {
                "labels": ["C_custom", "C_right"],
                "order": ["C_custom", "C_right"],
                "cutoff": 1.23,
                "rendererCutoff": 1.23,
                "input": 1.23,
            }
            browser.close()
    finally:
        editor.close()


def test_large_scene_neighbor_cache_keeps_live_bond_topology_exact():
    positions = [[0.0, 0.0, 0.0], [1.1, 0.0, 0.0]]
    positions.extend(
        [10.0 + (index % 20) * 3.0, 10.0 + (index // 20) * 3.0, 0.0]
        for index in range(398)
    )
    atoms = Atoms(
        "H400",
        positions=positions,
        cell=[80.0, 80.0, 10.0],
        pbc=False,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 400"
            )
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.bondMode = 'pairwise';
                app.state.display.pairwiseBondCutoffs = {'H-H': 1.0};
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.bondPairs.length === 0 && "
                "window.__ASE_APP__.renderer.bondNeighborCache !== null"
            )
            initial_cache = page.evaluate("""() => {
                const cache = window.__ASE_APP__.renderer.bondNeighborCache;
                return {
                    referenceX: cache.referencePositions[3],
                    hasPair: cache.candidatePairs.some(
                        (value, offset) => offset % 2 === 0
                            && value === 0
                            && cache.candidatePairs[offset + 1] === 1
                    )
                };
            }""")
            assert initial_cache["referenceX"] == pytest.approx(1.1, abs=1e-5)
            assert initial_cache["hasPair"] is True

            within_skin = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const positions = renderer.currentPositions();
                positions[1] = [0.95, 0, 0];
                renderer.updatePositions(positions);
                return {
                    bonds: renderer.bondPairs,
                    referenceX: renderer.bondNeighborCache.referencePositions[3]
                };
            }""")
            assert within_skin["bonds"] == [[0, 1]]
            assert within_skin["referenceX"] == pytest.approx(1.1, abs=1e-5)

            beyond_skin = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const positions = renderer.currentPositions();
                positions[1] = [1.6, 0, 0];
                renderer.updatePositions(positions);
                return {
                    bonds: renderer.bondPairs,
                    referenceX: renderer.bondNeighborCache.referencePositions[3]
                };
            }""")
            assert beyond_skin["bonds"] == []
            assert beyond_skin["referenceX"] == pytest.approx(1.6, abs=1e-5)
            browser.close()
    finally:
        editor.close()


def test_15000_atom_view_keeps_material_presets_instanced_and_renders_under_five_seconds():
    shape = (25, 25, 24)
    positions = np.indices(shape).reshape(3, -1).T.astype(float) * 1.8
    atoms = Atoms(
        numbers=np.full(len(positions), 6, dtype=int),
        positions=positions,
        cell=np.asarray(shape, dtype=float) * 1.8,
        pbc=True,
    )
    set_atom_labels(atoms, ["C_bulk"] * len(atoms))
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            started = time.perf_counter()
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 15000",
                timeout=15_000,
            )
            first_render_seconds = time.perf_counter() - started
            print(f"V_ASE_15000_ATOM_FIRST_RENDER_SECONDS={first_render_seconds:.3f}")
            initial = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return {
                    groups: renderer.atomMeshes.children.length,
                    instances: renderer.atomMeshes.children.reduce(
                        (total, mesh) => total + (mesh.isInstancedMesh ? mesh.count : 1),
                        0
                    ),
                    pixelRatio: renderer.renderer.getPixelRatio(),
                };
            }""")
            assert first_render_seconds < 5.0
            assert initial["groups"] == 1
            assert initial["instances"] == 15_000
            assert initial["pixelRatio"] <= 1

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.labelMaterials.C_bulk = 'metal';
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_function("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return renderer.atomMeshes.children.length === 1
                    && renderer.atomMeshes.children[0].count === 15000
                    && Math.abs(renderer.atomMeshes.children[0].material.metalness - 0.90) < 1e-6;
            }""")
            metal_state = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const material = renderer.atomMeshes.children[0].material;
                return {
                    groups: renderer.atomMeshes.children.length,
                    metalness: material.metalness,
                    roughness: material.roughness,
                    envMapIntensity: material.envMapIntensity,
                    environmentName: material.envMap?.name || '',
                    environmentShared: material.envMap === renderer.metalEnvironmentMap
                };
            }""")
            assert metal_state == {
                "groups": 1,
                "metalness": pytest.approx(0.90),
                "roughness": pytest.approx(0.18),
                "envMapIntensity": pytest.approx(2.15),
                "environmentName": "v_ase_metal_studio_environment",
                "environmentShared": True,
            }
            browser.close()
    finally:
        editor.close()


def test_label_opacity_updates_instanced_atoms_supercell_2d_and_visual_history():
    positions = [
        [float(index % 20), float((index // 20) % 13), 0.0]
        for index in range(260)
    ]
    atoms = Atoms("C260", positions=positions, cell=[24.0, 17.0, 8.0], pbc=True)
    set_atom_labels(atoms, ["C_faded"] * 130 + ["C_opaque"] * 130)
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 260"
            )
            _expand_inspector(page)
            _select_structure_section(page, "appearance")
            page.evaluate("window.__ASE_APP__.resetHistoryTimeline()")
            # Expanded properties fit the panel; compact summaries keep their
            # alignment and row height at every inspector width.
            for width in (352, 520, 760):
                page.evaluate("width => window.__ASE_APP__.setInspectorWidth(width)", width)
                metrics = page.locator("#appearance-table").evaluate(
                    "element => ({ client: element.clientWidth, scroll: element.scrollWidth })"
                )
                assert metrics["scroll"] <= metrics["client"] + 1
                assert page.locator("#appearance-table-body .appearance-row > summary").first.bounding_box()["height"] <= 42
                for selector in ('.atom-label-input', '.chemical-type-select', '.label-opacity-input'):
                    assert page.locator(f'{selector}[data-atom-label="C_faded"]').is_visible()

            opacity = page.locator(
                '.label-opacity-input[data-atom-label="C_faded"]'
            )
            opacity.click()
            opacity.press("Meta+a")
            opacity.type("0.35", delay=90)
            opacity.press("Tab")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.display.labelOpacities.C_faded === 0.35
                    && app.renderer.atomMeshes.children.length === 2;
            }""")
            page.wait_for_function("window.__ASE_APP__.undoTimeline.length >= 1")

            state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const groups = app.renderer.atomMeshes.children.map(mesh => ({
                    opacity: mesh.material.opacity,
                    transparent: mesh.material.transparent,
                    depthWrite: mesh.material.depthWrite
                }));
                return {
                    groups,
                    snapshot: app.designSettingsSnapshot().display.labelOpacities
                };
            }""")
            by_opacity = {
                round(group["opacity"], 2): group for group in state["groups"]
            }
            assert by_opacity[0.35]["transparent"] is True
            assert by_opacity[0.35]["depthWrite"] is False
            assert by_opacity[1.0]["transparent"] is False
            assert state["snapshot"]["C_faded"] == pytest.approx(0.35)
            assert state["snapshot"]["C_opaque"] == pytest.approx(1.0)

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.supercell = [2, 1, 1];
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_function("""() => (
                window.__ASE_APP__.renderer.supercellGroup.children
                    .filter(mesh => mesh.userData.supercellInstanced).length === 2
            )""")
            replica_opacities = page.evaluate("""() => (
                window.__ASE_APP__.renderer.supercellGroup.children
                    .filter(mesh => mesh.userData.supercellInstanced)
                    .map(mesh => mesh.material.opacity)
                    .sort((a, b) => a - b)
            )""")
            assert replica_opacities == pytest.approx([0.35, 1.0])

            page.evaluate("""() => {
                const select = document.querySelector('#atom-display-mode');
                select.value = '2d';
                select.dispatchEvent(new Event('change', { bubbles: true }));
            }""")
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.renderer.atomDisplayMode() === '2d'
                    && app.renderer.atomMeshes.children.some(
                        mesh => Math.abs(mesh.material.opacity - 0.35) < 1e-6
                    );
            }""")

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Control+z")
            page.wait_for_function("""() => (
                window.__ASE_APP__.state.display.atomDisplayMode === '3d'
            )""")
            page.keyboard.press("Control+z")
            page.wait_for_function("""() => (
                window.__ASE_APP__.state.display.labelOpacities.C_faded === 1
            )""")
            browser.close()
    finally:
        editor.close()


def test_metal_material_has_visible_studio_reflections(tmp_path):
    atoms = Atoms("Cu", positions=[[0.0, 0.0, 0.0]])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 960, "height": 720})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function(
                "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1"
            )
            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                Object.assign(app.state.display, {
                    showGrid: false,
                    showAxes: false,
                    showCell: false,
                    atomRadiusScale: 1.4,
                    labelMaterials: {Cu: 'standard'}
                });
                app.renderer.setDisplayOptions(app.state.display);
                app.renderer.fitCameraToStructure();
            }""")
            page.wait_for_timeout(150)
            standard_path = tmp_path / "standard-cu.png"
            page.locator("#app-viewport canvas").screenshot(path=str(standard_path))

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.display.labelMaterials.Cu = 'metal';
                app.renderer.setDisplayOptions(app.state.display);
            }""")
            page.wait_for_function("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const material = renderer.atomMeshByIndex.get(0)?.material;
                return material?.metalness > 0.85
                    && material?.envMap?.name === 'v_ase_metal_studio_environment';
            }""")
            page.wait_for_timeout(150)
            metal_path = tmp_path / "metal-cu.png"
            page.locator("#app-viewport canvas").screenshot(path=str(metal_path))

            def surface_luminance(path):
                pixels = np.asarray(Image.open(path).convert("RGB"), dtype=float)
                height, width, _ = pixels.shape
                pixels = pixels[
                    int(height * 0.24):int(height * 0.72),
                    int(width * 0.28):int(width * 0.72),
                ]
                mask = np.min(pixels, axis=2) < 220
                values = (
                    0.2126 * pixels[:, :, 0]
                    + 0.7152 * pixels[:, :, 1]
                    + 0.0722 * pixels[:, :, 2]
                )[mask]
                assert values.size > 3_000
                return {
                    "p05": float(np.percentile(values, 5)),
                    "p50": float(np.percentile(values, 50)),
                    "p95": float(np.percentile(values, 95)),
                    "spread": float(np.percentile(values, 95) - np.percentile(values, 5)),
                }

            standard = surface_luminance(standard_path)
            metal = surface_luminance(metal_path)
            print(
                "V_ASE_METAL_VISUAL_QA "
                f"standard={standard} metal={metal} "
                f"standard_path={standard_path} metal_path={metal_path}"
            )
            assert metal["spread"] > standard["spread"] * 1.10
            assert metal["p05"] < standard["p05"] - 20
            browser.close()
    finally:
        editor.close()


def test_bond_style_thickness_and_color_modes_render_and_persist():
    atoms = Atoms(
        "HO",
        positions=[[0.0, 0.0, 0.0], [2.4, 0.0, 0.0]],
        cell=[[8.0, 0.0, 0.0], [1.2, 8.0, 0.0], [0.3, 0.5, 8.0]],
        pbc=True,
    )
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")

            _expand_inspector(page)
            open_editor_route(page, 'appearance')
            _open_panel(page, 'bonding')
            page.select_option('#bond-mode', 'manual')
            page.fill('#bond-pairs', '0-1')
            page.wait_for_function("window.__ASE_APP__.renderer.bondPairs.length === 1")

            default_bond = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const meshes = renderer.bondGroup.children;
                return {
                    styles: meshes.map(mesh => mesh.geometry.type),
                    segments: meshes.reduce((sum, mesh) => sum + mesh.userData.bondSegments.length, 0),
                    colors: meshes.map(mesh => `#${mesh.material.color.getHexString()}`).sort(),
                    expected: [renderer.atomVisualColor(0), renderer.atomVisualColor(1)]
                        .map(color => color.toLowerCase()).sort()
                };
            }""")
            assert default_bond["styles"] == ["CylinderGeometry", "CylinderGeometry"]
            assert default_bond["segments"] == 2
            assert default_bond["colors"] == default_bond["expected"]

            page.select_option('#bond-style', 'flat')
            page.select_option('#bond-color-mode', 'custom')
            page.fill('#bond-thickness', '0.24')
            page.fill('#bond-custom-color', '#18a7d8')
            page.locator('#bond-pairs').click()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                const mesh = app.renderer.bondGroup.children[0];
                return app.state.display.bondStyle === 'flat'
                    && app.state.display.bondColorMode === 'custom'
                    && Math.abs(app.state.display.bondThickness - 0.24) < 1e-9
                    && app.state.display.bondCustomColor === '#18a7d8'
                    && mesh.geometry.type === 'PlaneGeometry'
                    && mesh.userData.bondSegments.length === 1
                    && mesh.userData.bondColor === '#18a7d8'
                    && mesh.material.color.getHexString() === '18a7d8';
            }""")
            flat_state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const mesh = app.renderer.bondGroup.children[0];
                const matrix = Array.from(mesh.instanceMatrix.array.slice(0, 16));
                return {
                    thickness: Math.hypot(matrix[0], matrix[1], matrix[2]),
                    output: document.getElementById('bond-thickness-value').innerText,
                    customVisible: !document.getElementById('bond-custom-color-row').classList.contains('hidden'),
                    color: `#${mesh.material.color.getHexString()}`,
                    matrix
                };
            }""")
            assert flat_state["thickness"] == pytest.approx(0.24, abs=1e-5)
            assert flat_state["output"] == "0.24 A"
            assert flat_state["customVisible"] is True
            assert flat_state["color"] == "#18a7d8"

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.renderer.controls.rotate(42, -27);
                app.renderer.renderNow();
            }""")
            rotated_matrix = page.evaluate(
                "Array.from(window.__ASE_APP__.renderer.bondGroup.children[0].instanceMatrix.array.slice(0, 16))"
            )
            assert rotated_matrix != flat_state["matrix"]

            page.select_option('#bond-color-mode', 'split')
            page.wait_for_function("""() => {
                const meshes = window.__ASE_APP__.renderer.bondGroup.children;
                return meshes.length === 2
                    && meshes.reduce((sum, mesh) => sum + mesh.userData.bondSegments.length, 0) === 2;
            }""")
            split_colors = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return {
                    actual: renderer.bondGroup.children
                        .map(mesh => `#${mesh.material.color.getHexString()}`).sort(),
                    expected: [renderer.atomVisualColor(0), renderer.atomVisualColor(1)]
                        .map(color => color.toLowerCase()).sort()
                };
            }""")
            assert split_colors["actual"] == split_colors["expected"]

            open_editor_route(page, 'cell-replication')
            page.fill('#super-x', '2')
            page.keyboard.press('Tab')
            page.wait_for_function("window.__ASE_APP__.state.display.supercell[0] === 2")
            page.fill('#super-y', '2')
            page.keyboard.press('Enter')
            page.wait_for_function("window.__ASE_APP__.state.display.supercell[1] === 2")
            page.fill('#super-z', '2')
            page.keyboard.press('Tab')
            page.wait_for_function("window.__ASE_APP__.state.display.supercell[2] === 2")
            assert page.evaluate("window.__ASE_APP__.state.display.supercell") == [2, 2, 2]
            repeated = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const children = renderer.supercellGroup.children;
                const atoms = children.filter(child => child.userData.supercellInstanced);
                const bonds = children.filter(child => child.userData.supercellBonds);
                return {
                    atomInstances: atoms.reduce((sum, mesh) => sum + mesh.count, 0),
                    bondInstances: bonds.reduce((sum, mesh) => sum + mesh.count, 0),
                    atomMeshes: atoms.length,
                    bondMeshes: bonds.length,
                    atomTransparent: atoms.some(mesh => mesh.material.transparent),
                    atomOpacity: atoms.map(mesh => mesh.material.opacity),
                    selectableChildren: window.__ASE_APP__.renderer.atomMeshes.children.length,
                    exactBaseMaterials: atoms.every(mesh => mesh.userData.atomIndices.every(index =>
                        mesh.material === renderer.atomMeshByIndex.get(index).material
                    )),
                };
            }""")
            assert repeated["atomInstances"] == 14
            assert repeated["bondInstances"] == 14
            assert repeated["atomMeshes"] >= 1
            assert repeated["bondMeshes"] == 2
            assert repeated["atomTransparent"] is False
            assert all(opacity == pytest.approx(1.0) for opacity in repeated["atomOpacity"])
            assert repeated["exactBaseMaterials"] is True
            assert repeated["selectableChildren"] == 2
            repeated_hover = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const Vector3 = renderer.camera.position.constructor;
                const target = new Vector3(8, 0, 0);
                renderer.camera.position.set(13, -20, 7);
                renderer.camera.up.set(0, 0, 1);
                renderer.controls.target.copy(target);
                renderer.camera.lookAt(target);
                renderer.camera.updateMatrixWorld(true);
                renderer.scene.updateMatrixWorld(true);
                const screen = renderer.projectWorldToClient(target);
                const pointer = {clientX: screen.x, clientY: screen.y};
                return {
                    hover: app.selection.pickHover(pointer, renderer.atomMeshes, renderer.supercellGroup),
                    selectable: app.selection.pick(
                        pointer,
                        renderer.atomMeshes,
                        renderer.supercellGroup,
                        true
                    ),
                    clientX: pointer.clientX,
                    clientY: pointer.clientY,
                };
            }""")
            assert repeated_hover["hover"] == {
                "kind": "replica",
                "index": 0,
                "cellOffset": [1, 0, 0],
                "key": "replica:0:1,0,0",
            }
            assert repeated_hover["selectable"] == repeated_hover["hover"]
            selected_base = page.evaluate("""reference => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.addSelectionReference(reference);
                return {
                    base: [...app.state.selected],
                    replicas: [...app.state.replicaSelected.keys()],
                    order: [...app.state.selectionOrder]
                };
            }""", repeated_hover["selectable"])
            assert selected_base == {
                "base": [0],
                "replicas": [],
                "order": ["atom:0"],
            }
            page.mouse.move(repeated_hover["clientX"], repeated_hover["clientY"])
            page.wait_for_function("window.__ASE_APP__.state.hoveredIndex === 0")
            # A single selected atom owns the property footer while hover
            # picking still identifies the replica independently above.
            assert "Selected atom: #0 · H" in page.locator('#hover-readout').inner_text()

            page.fill('#super-x', '3')
            page.fill('#super-y', '3')
            page.fill('#super-z', '1')
            page.keyboard.press('Tab')
            page.wait_for_function(
                "JSON.stringify(window.__ASE_APP__.state.display.supercell) === '[3,3,1]'"
            )
            centered = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const replicas = renderer.supercellGroup.children.find(
                    child => child.userData?.supercellInstanced
                );
                return {
                    offsets: replicas.userData.cellOffsets,
                    opacity: replicas.material.opacity,
                    editableCellHalos: renderer.cellGroup.children.filter(
                        child => child.userData?.editableCellHalo
                    ).length,
                };
            }""")
            assert sorted(map(tuple, centered["offsets"])) == [
                (-1, -1, 0), (-1, 0, 0), (-1, 1, 0),
                (0, -1, 0), (0, 1, 0),
                (1, -1, 0), (1, 0, 0), (1, 1, 0),
            ]
            assert centered["opacity"] == pytest.approx(1.0)
            assert centered["editableCellHalos"] == 1
            for control in ('#super-x', '#super-y', '#super-z'):
                page.fill(control, '1')
                page.keyboard.press('Tab')
            page.wait_for_function(
                "window.__ASE_APP__.state.display.supercell.every(value => value === 1)"
            )

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.selected.clear();
                app.state.selected.add(1);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.keyboard.press('g')
            page.keyboard.press('x')
            page.keyboard.type('0.1')
            page.keyboard.press('Enter')
            page.wait_for_function("window.__ASE_APP__.transform.mode === 'IDLE'")
            page.evaluate("async () => { await window.__ASE_APP__.pendingApply; }")
            persisted = page.evaluate("""() => ({
                style: window.__ASE_APP__.state.display.bondStyle,
                thickness: window.__ASE_APP__.state.display.bondThickness,
                colorMode: window.__ASE_APP__.state.display.bondColorMode,
                customColor: window.__ASE_APP__.state.display.bondCustomColor,
                styleControl: document.getElementById('bond-style').value,
                thicknessControl: Number(document.getElementById('bond-thickness').value),
                colorControl: document.getElementById('bond-color-mode').value
            })""")
            assert persisted == {
                "style": "flat",
                "thickness": 0.24,
                "colorMode": "split",
                "customColor": "#18a7d8",
                "styleControl": "flat",
                "thicknessControl": 0.24,
                "colorControl": "split",
            }
            browser.close()
    finally:
        editor.close()


def test_viz_only_replica_selection_measurements_and_atomic_label_commit():
    atoms = Atoms(
        "Cu2",
        positions=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
        cell=[4.0, 4.0, 4.0],
        pbc=True,
    )
    set_atom_labels(atoms, ["Cu", "Cu2"])
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 820})
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 2")

            _expand_inspector(page)
            open_editor_route(page, 'appearance')
            _open_panel(page, 'appearance')
            type_palette = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const labels = ['Cu', 'Cu2'];
                return {
                    types: labels.map(label => document.querySelector(`.chemical-type-select[data-atom-label="${label}"]`).value),
                    controls: labels.map(label => document.querySelector(`.label-color-input[data-atom-label="${label}"]`).value.toLowerCase()),
                    rendered: [0, 1].map(index => app.renderer.atomVisualColor(index).toLowerCase())
                };
            }""")
            assert type_palette["types"] == ["Cu", "Cu"]
            assert type_palette["controls"][0] == type_palette["controls"][1]
            assert type_palette["rendered"][0] == type_palette["rendered"][1]
            assert type_palette["controls"] == type_palette["rendered"]

            label_input = page.locator('.atom-label-input[data-atom-label="Cu2"]')
            label_input.fill('Cu')
            label_input.press('Enter')
            page.get_by_role('button', name='Merge labels', exact=True).click()
            page.wait_for_function("""() => {
                const labels = window.__ASE_APP__.state.atoms.symbols;
                return labels[0] === 'Cu' && labels[1] === 'Cu';
            }""")
            toasts = page.locator('#toast-container .toast').all_inner_texts()
            assert all('already exists' not in text for text in toasts)
            assert sum('Updated trajectory labels.' in text for text in toasts) == 1
            assert all('atoms found' not in text for text in toasts)

            open_editor_route(page, 'cell-replication')
            for control, value in (('#super-x', '2'), ('#super-y', '2'), ('#super-z', '1')):
                page.fill(control, value)
                page.keyboard.press('Tab')
            page.wait_for_function("""() =>
                window.__ASE_APP__.state.display.supercell.join(',') === '2,2,1' &&
                window.__ASE_APP__.renderer.supercellSelectionReferences().length === 6
            """)
            replica_material = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const base = renderer.atomMeshByIndex.get(0);
                const replica = renderer.supercellGroup.children.find(mesh =>
                    mesh.userData.supercellInstanced && mesh.userData.atomIndices.includes(0)
                );
                return {
                    useInstancedAtoms: renderer.useInstancedAtoms,
                    sameMaterial: base.material === replica.material,
                    baseColor: base.material.color.getHexString(),
                    replicaColor: replica.material.color.getHexString(),
                    baseEmissive: base.material.emissive.getHexString(),
                    replicaEmissive: replica.material.emissive.getHexString(),
                    baseRoughness: base.material.roughness,
                    replicaRoughness: replica.material.roughness,
                    hasInstanceColor: Boolean(replica.instanceColor)
                };
            }""")
            assert replica_material["useInstancedAtoms"] is False
            assert replica_material["sameMaterial"] is True
            assert replica_material["replicaColor"] == replica_material["baseColor"]
            assert replica_material["replicaEmissive"] == replica_material["baseEmissive"]
            assert replica_material["replicaRoughness"] == replica_material["baseRoughness"]
            assert replica_material["hasInstanceColor"] is False

            points = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const Vector3 = renderer.camera.position.constructor;
                renderer.camera.position.set(2, 2, 20);
                renderer.camera.up.set(0, 1, 0);
                renderer.controls.target.set(2, 2, 0);
                renderer.camera.lookAt(renderer.controls.target);
                renderer.camera.updateMatrixWorld(true);
                renderer.scene.updateMatrixWorld(true);
                const rect = renderer.domElement.getBoundingClientRect();
                const project = values => {
                    const point = new Vector3(...values).project(renderer.camera);
                    return {
                        x: rect.left + (point.x + 1) * rect.width / 2,
                        y: rect.top + (1 - point.y) * rect.height / 2,
                    };
                };
                return {
                    xReplica: project([4, 0, 0]),
                    base: project([0, 0, 0]),
                    yReplica: project([0, 4, 0]),
                };
            }""")
            page.mouse.click(points['xReplica']['x'], points['xReplica']['y'])
            page.wait_for_function("""() => (
                window.__ASE_APP__.selectionCount() === 1
                && document.getElementById('selected-measure').innerText.includes(
                    '[ASE] atomic_number = 29'
                )
            )""")
            replica_atom_detail = page.locator('#selected-measure').inner_text()
            assert replica_atom_detail.startswith("Element: Cu")
            assert "Element: Cu" in replica_atom_detail
            assert "Label: Cu" in replica_atom_detail
            assert "Position (Cartesian): (4.000000, 0.000000, 0.000000) A" in replica_atom_detail
            assert "[ASE] atomic_number = 29" in replica_atom_detail
            base_point = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return renderer.projectWorldToClient(renderer.atomMeshByIndex.get(0).position);
            }""")
            page.keyboard.down('Shift')
            page.mouse.click(base_point['x'], base_point['y'])
            page.keyboard.up('Shift')
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 2")
            replica_distance = page.evaluate("""() => ({
                detail: document.getElementById('selected-measure').innerText,
                summary: document.getElementById('selection-measure-value').innerText,
                overlay: [...document.querySelectorAll('.measure-value-badge text')]
                    .map(label => label.textContent),
                direct: window.__ASE_APP__.selectionDistance(
                    ...window.__ASE_APP__.selectionEntries(),
                    {mic: false}
                ),
                mic: window.__ASE_APP__.selectionDistance(
                    ...window.__ASE_APP__.selectionEntries(),
                    {mic: true}
                ),
                unitCell: window.__ASE_APP__.selectionUnitCellDistance(
                    ...window.__ASE_APP__.selectionEntries()
                )
            })""")
            assert replica_distance["direct"] == pytest.approx(4.0)
            assert replica_distance["mic"] == pytest.approx(0.0)
            assert replica_distance["unitCell"] == pytest.approx(0.0)
            assert "Direct: d(a1-a2) = 4.0000 A" in replica_distance["detail"]
            assert "MIC: d(a1-a2) = 0.0000 A" in replica_distance["detail"]
            assert "Unit cell: d(a1-a2) = 0.0000 A" in replica_distance["detail"]
            assert replica_distance["summary"] == (
                "Distance a1-a2 | Direct 4.0000 A | MIC 0.0000 A | "
                "Unit cell 0.0000 A"
            )
            assert replica_distance["overlay"] == [
                "Direct 4.000 | MIC 0.000 | Cell 0.000 A"
            ]

            y_replica_point = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                const position = new renderer.camera.position.constructor(0, 4, 0);
                return renderer.projectWorldToClient(position);
            }""")
            page.keyboard.down('Shift')
            page.mouse.click(y_replica_point['x'], y_replica_point['y'])
            page.keyboard.up('Shift')
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 3")
            open_editor_route(page, 'selection')
            _open_panel(page, 'selection')

            selected = page.evaluate("""() => ({
                count: window.__ASE_APP__.selectionCount(),
                indices: document.getElementById('selected-indices').innerText,
                centerLines: [...document.getElementById('selected-center').children]
                    .map(line => line.textContent),
                centerLineDelta: (() => {
                    const lines = [...document.getElementById('selected-center').children];
                    return lines.length === 2
                        ? lines[1].getBoundingClientRect().top - lines[0].getBoundingClientRect().top
                        : 0;
                })(),
                measure: document.getElementById('selected-measure').innerText,
                measureSummary: document.getElementById('selection-measure-value').innerText,
                measureVisible: !document.getElementById('selection-measure-readout').classList.contains('hidden'),
                replicaOutlines: window.__ASE_APP__.renderer.replicaSelectionOutlines.children
                    .reduce((sum, mesh) => sum + mesh.count, 0),
                overlayKind: document.getElementById('measurement-overlay').dataset.measureKind,
                overlayLabels: [...document.querySelectorAll('.measure-atom-badge text')]
                    .map(label => label.textContent),
                overlayReferences: [...document.querySelectorAll('.measure-atom-badge')]
                    .map(label => label.dataset.reference),
                connectorCount: document.querySelectorAll('.measure-connector').length,
                angleArcCount: document.querySelectorAll('.measure-angle-arc').length,
            })""")
            assert selected['count'] == 3
            assert selected['indices'] == '0@[1,0,0], 0, 0@[0,1,0]'
            assert selected['centerLines'] == [
                '1.333, 1.333, 0.000 A',
                '(frac 0.3333, 0.3333, 0.0000)',
            ]
            assert selected['centerLineDelta'] > 5
            assert 'a1=#0@[1,0,0] Cu' in selected['measure']
            assert 'a2=#0 Cu' in selected['measure']
            assert 'a3=#0@[0,1,0] Cu' in selected['measure']
            assert 'Direct: d(a1-a2) = 4.0000 A' in selected['measure']
            assert 'MIC:' not in selected['measure']
            assert 'angle(a1-a2-a3) = 90.00 deg' in selected['measure']
            assert selected['measureSummary'] == (
                'Angle a1-a2-a3 | Direct 90.00 deg'
            )
            assert selected['measureVisible'] is True
            assert selected['replicaOutlines'] == 2
            assert selected['overlayKind'] == 'angle'
            assert selected['overlayLabels'] == ['a1', 'a2', 'a3']
            assert selected['overlayReferences'] == ['0@[1,0,0]', '0', '0@[0,1,0]']
            assert selected['connectorCount'] == 2
            assert selected['angleArcCount'] == 1

            page.mouse.move(points['yReplica']['x'], points['yReplica']['y'])
            page.wait_for_function("window.__ASE_APP__.state.hoveredReference?.key === 'replica:0:0,1,0'")
            hover_text = page.locator('#hover-readout').inner_text()
            assert '#0@[0,1,0] · Cu' in hover_text
            assert 'measure=' not in hover_text
            assert page.locator('#selection-measure-value').inner_text() == selected['measureSummary']

            page.locator('#app-viewport canvas').focus()
            page.keyboard.press('Control+a')
            page.wait_for_function("window.__ASE_APP__.selectionCount() === 8")
            assert page.locator('#prop-selected').inner_text() == '8'
            assert page.locator('#measurement-overlay').get_attribute('data-measure-kind') == 'none'
            assert page.locator('.measure-atom-badge').count() == 0
            assert page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const selected = app.selection.boxSelect(
                    {left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight},
                    app.renderer.atomMeshes,
                    app.renderer.camera,
                    app.renderer.supercellGroup,
                    true
                );
                return [...selected].filter(value => value?.kind === 'replica').length;
            }""") == 6
            browser.close()
    finally:
        editor.close()


def test_runtime_mode_switch_preserves_explicit_label_merge_and_inherited_material():
    atoms = Atoms(
        "C3",
        positions=[[0.0, 0.0, 0.0], [1.6, 0.0, 0.0], [3.2, 0.0, 0.0]],
        cell=[8.0, 8.0, 8.0],
        pbc=True,
    )
    set_atom_labels(atoms, ["C_a", "C_b", "C_b"])
    original_positions = atoms.positions.tolist()
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        viz_only=True,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error" else None,
            )
            page.on(
                "pageerror",
                lambda error: console_errors.append(
                    f"pageerror: {error}\n{getattr(error, 'stack', '')}"
                ),
            )
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            try:
                page.wait_for_function(
                    "window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3",
                    timeout=8_000,
                )
            except PlaywrightError as exc:
                pytest.fail(f"v_ase did not initialize: {console_errors!r}; {exc}")

            assert page.locator('[data-runtime-mode="view"]').get_attribute("aria-pressed") == "true"
            _expand_inspector(page)
            open_editor_route(page, 'appearance')
            _open_panel(page, "appearance")
            page.select_option(
                '.appearance-material-select[data-atom-label="C_b"]',
                "metal",
            )
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.display.labelMaterials.C_b === 'metal'
                    && Math.abs(app.renderer.atomMeshByIndex.get(1).material.metalness - 0.90) < 1e-6;
            }""")

            page.click('[data-runtime-mode="edit"]')
            page.wait_for_function("""() =>
                window.__ASE_APP__.state.vizOnly === false
                && document.querySelector('[data-runtime-mode="edit"]').getAttribute('aria-pressed') === 'true'
            """)
            assert not page.locator("#selected-appearance").is_visible()

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.clearAtomSelection();
                app.state.selected.add(0);
                app.updateSelectionVisuals();
                app.updateUI();
            }""")
            page.fill("#selected-atom-label", "C_b")
            page.locator('#selected-atom-label').press('Enter')
            page.click('#modal-confirm-action')
            page.evaluate('window.__ASE_APP__.settleScientificMutations()')
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.atoms.symbols.every(label => label === 'C_b')
                    && app.atomMaterialPreset(0) === 'metal';
            }""")
            page.wait_for_function("Math.abs(window.__ASE_APP__.renderer.atomMeshByIndex.get(0).material.metalness - .9) < 1e-6")

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.state.atoms.positions[2][1] = 0.35;
                app.renderer.updatePositions(app.state.atoms.positions);
            }""")
            page.click('[data-runtime-mode="view"]')
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__;
                return app.state.vizOnly === true
                    && app.state.atoms.symbols.join(',') === 'C_b,C_b,C_b'
                    && Object.keys(app.state.display.atomMaterials).length === 0
                    && app.state.display.labelMaterials.C_b === 'metal';
            }""")
            switched = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    positions: app.state.atoms.positions,
                    selected: [...app.state.selected],
                    materials: [0, 1, 2].map(index => ({
                        roughness: app.renderer.atomMeshByIndex.get(index).material.roughness,
                        metalness: app.renderer.atomMeshByIndex.get(index).material.metalness,
                    })),
                };
            }""")
            expected_positions = np.asarray(original_positions, dtype=float)
            expected_positions[2, 1] = 0.35
            assert np.allclose(switched["positions"], expected_positions)
            assert switched["selected"] == [0]
            assert switched["materials"][0]["metalness"] == pytest.approx(0.90)
            assert switched["materials"][1]["metalness"] == pytest.approx(0.90)
            assert switched["materials"][2]["metalness"] == pytest.approx(0.90)

            page.click('[data-runtime-mode="edit"]')
            page.wait_for_function("""() =>
                window.__ASE_APP__.state.vizOnly === false
                && window.__ASE_APP__.state.atoms.symbols.join(',') === 'C_b,C_b,C_b'
            """)
            assert not [message for message in console_errors if "favicon" not in message]
            browser.close()
    finally:
        editor.close()


def test_camera_toolbar_white_background_and_flat_2d_display():
    atoms = molecule("H2O")
    atoms.set_cell([8.0, 8.0, 8.0])
    atoms.set_pbc(True)
    atoms.set_constraint(FixAtoms(indices=[0]))
    port = find_free_port()
    editor = view(
        atoms,
        notebook=True,
        block=False,
        port=port,
        show_bonds=True,
        viz_only=False,
        close_on_disconnect=False,
    )

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                pytest.skip(f"Playwright Chromium is not installed: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.goto(f"http://127.0.0.1:{port}/?session_id={editor.session_id}")
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 3")
            page.wait_for_function("window.__ASE_APP__?.renderer?.bondPairs?.length === 2")
            assert page.evaluate("""() => ({
                state: window.__ASE_APP__.state.display.viewportBackground,
                background: `#${window.__ASE_APP__.renderer.scene.background.getHexString()}`,
                control: document.getElementById('viewport-background').value,
                atomRadiusScale: window.__ASE_APP__.state.display.atomRadiusScale,
                bondThickness: window.__ASE_APP__.state.display.bondThickness,
                radiusControl: Number(document.getElementById('atom-radius-scale').value),
                thicknessControl: Number(document.getElementById('bond-thickness').value),
                radiusOutput: document.getElementById('atom-radius-scale-value').innerText,
                thicknessOutput: document.getElementById('bond-thickness-value').innerText
            })""") == {
                "state": "white",
                "background": "#ffffff",
                "control": "white",
                "atomRadiusScale": pytest.approx(0.6),
                "bondThickness": pytest.approx(0.25),
                "radiusControl": pytest.approx(0.6),
                "thicknessControl": pytest.approx(0.25),
                "radiusOutput": "0.60x",
                "thicknessOutput": "0.25 A",
            }

            toolbar_geometry = page.evaluate("""() => {
                const header = document.getElementById('top-bar').getBoundingClientRect();
                const toolbar = document.getElementById('view-toolbar').getBoundingClientRect();
                const arrows = [...document.querySelectorAll('[data-view-rotate]')];
                return {
                    headerCenterY: header.top + header.height / 2,
                    toolbarCenterY: toolbar.top + toolbar.height / 2,
                    toolbarVisible: toolbar.width > 0 && toolbar.height > 0,
                    toolbarLeft: toolbar.left,
                    toolbarRight: toolbar.right,
                    viewportWidth: window.innerWidth,
                    arrowCount: arrows.length,
                    arrowText: arrows.map(button => button.textContent.trim()),
                    arrowDirections: arrows.map(button => button.dataset.viewRotate),
                    arrowGeometry: arrows.map(button => {
                        const icon = button.querySelector('.interface-camera-icon');
                        const bounds = icon.getBBox();
                        const style = getComputedStyle(icon);
                        return {
                            width: bounds.width,
                            height: bounds.height,
                            path: icon.querySelector('path')?.getAttribute('d'),
                            svgWidth: icon.getBoundingClientRect().width,
                            svgHeight: icon.getBoundingClientRect().height,
                            fill: style.fill,
                            stroke: style.stroke,
                            filter: style.filter
                        };
                    }),
                    popupExists: Boolean(
                        document.getElementById('btn-view-toggle')
                        || document.getElementById('view-card')
                    )
                };
            }""")
            assert toolbar_geometry["toolbarVisible"] is True
            assert toolbar_geometry["toolbarCenterY"] > toolbar_geometry["headerCenterY"]
            assert toolbar_geometry["toolbarLeft"] >= 0
            assert toolbar_geometry["toolbarRight"] <= toolbar_geometry["viewportWidth"]
            assert toolbar_geometry["arrowCount"] == 6
            assert toolbar_geometry["arrowText"] == [""] * 6
            assert toolbar_geometry["arrowDirections"] == [
                "up",
                "down",
                "left",
                "right",
                "roll-ccw",
                "roll-cw",
            ]
            # The interface uses original flat line glyphs; camera direction
            # and rendering behavior below remain the scientific contract.
            assert all(
                min(arrow["width"], arrow["height"]) >= 10
                and arrow["svgWidth"] == 18
                and arrow["svgHeight"] == 18
                and arrow["fill"] == "none"
                and arrow["stroke"] != "none"
                and arrow["filter"] == "none"
                for arrow in toolbar_geometry["arrowGeometry"]
            )
            assert len({arrow["path"] for arrow in toolbar_geometry["arrowGeometry"]}) == 6
            assert toolbar_geometry["popupExists"] is False

            _expand_inspector(page)
            open_editor_route(page, 'view')
            page.select_option("#viewport-background", "white")
            page.wait_for_function(
                "window.__ASE_APP__.state.display.viewportBackground === 'white'"
            )
            white_state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const grid = app.renderer.gridGroup.children[0];
                return {
                    background: `#${app.renderer.scene.background.getHexString()}`,
                    dataset: app.renderer.domElement.dataset.viewportBackground,
                    sidebar: document.getElementById('viewport-background').value,
                    gridDepthWrite: grid.material.depthWrite,
                    gridColor: `#${grid.material.uniforms.gridColor.value.getHexString()}`
                };
            }""")
            assert white_state == {
                "background": "#ffffff",
                "dataset": "white",
                "sidebar": "white",
                "gridDepthWrite": False,
                "gridColor": "#aeb7b3",
            }

            page.select_option("#atom-display-mode", "2d")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.atomDisplayMode === '2d'"
            )
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.bondStyle === 'flat'"
            )
            flat_state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    mode: app.state.display.atomDisplayMode,
                    requestedBondStyle: app.state.display.bondStyle,
                    effectiveBondStyle: app.renderer.effectiveBondStyle(),
                    atomMaterials: app.renderer.atomMeshes.children.map(
                        mesh => mesh.material.type
                    ),
                    fixedFlatMaterialCount: app.renderer.atomMeshes.children.filter(
                        mesh => mesh.userData.fixed
                            && mesh.material.userData.fixedEtchedFlatApplied === true
                    ).length,
                    outlineMaterialCount: app.renderer.atomMeshes.children.filter(
                        mesh => mesh.material.userData.flatOutlineEnabled === true
                    ).length,
                    hardOutlineMaterialCount: app.renderer.atomMeshes.children.filter(
                        mesh => mesh.material.userData.flatOutlineProfile === 'hard'
                    ).length,
                    atomMeshCount: app.renderer.atomMeshes.children.length,
                    bondGeometry: app.renderer.bondGroup.children.map(
                        mesh => mesh.geometry.type
                    ),
                    sidebar: document.getElementById('atom-display-mode').value
                };
            }""")
            assert flat_state["mode"] == "2d"
            assert flat_state["requestedBondStyle"] == "cylinder"
            assert flat_state["effectiveBondStyle"] == "flat"
            assert set(flat_state["atomMaterials"]) == {"MeshBasicMaterial"}
            assert flat_state["fixedFlatMaterialCount"] == 1
            assert flat_state["outlineMaterialCount"] == flat_state["atomMeshCount"]
            assert flat_state["hardOutlineMaterialCount"] == flat_state["atomMeshCount"]
            assert set(flat_state["bondGeometry"]) == {"PlaneGeometry"}
            assert flat_state["sidebar"] == "2d"
            page.wait_for_timeout(150)
            assert not [
                message
                for message in console_errors
                if "Shader Error" in message or "WebGLProgram" in message
            ]

            page.select_option("#viewport-background", "dark")
            page.wait_for_function(
                "window.__ASE_APP__.state.display.viewportBackground === 'dark'"
            )
            assert page.evaluate("""() => window.__ASE_APP__.renderer.atomMeshes.children.every(
                mesh => mesh.material.userData.flatOutlineEnabled === true
            )""") is True

            page.select_option("#viewport-background", "white")
            page.wait_for_function(
                "window.__ASE_APP__.state.display.viewportBackground === 'white'"
            )
            page.select_option("#atom-display-mode", "3d")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.atomDisplayMode === '3d'"
            )
            solid_state = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                return {
                    atomMaterials: app.renderer.atomMeshes.children.map(
                        mesh => mesh.material.type
                    ),
                    bondGeometry: app.renderer.bondGroup.children.map(
                        mesh => mesh.geometry.type
                    )
                };
            }""")
            assert set(solid_state["atomMaterials"]) == {"MeshPhysicalMaterial"}
            assert set(solid_state["bondGeometry"]) == {"CylinderGeometry"}

            page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const camera = app.renderer.camera;
                const target = app.renderer.controls.target;
                const distance = Math.max(camera.position.distanceTo(target), 4);
                camera.position.set(target.x, target.y, target.z + distance);
                camera.up.set(0, 1, 0);
                app.completeCameraViewChange('test-top-view');
            }""")
            if page.locator('#camera-rotation-toggle').get_attribute('aria-expanded') != 'true':
                page.locator('#camera-rotation-toggle').click()
            page.fill("#view-rotate-step", "45")
            before_rotation = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const target = renderer.controls.target.clone();
                const point = target.clone().add({x: 1, y: 0, z: 0});
                const projected = point.project(renderer.camera);
                return {
                    positions: JSON.stringify(app.state.atoms.positions),
                    cameraPosition: renderer.camera.position.toArray(),
                    target: target.toArray(),
                    projected: [
                        projected.x * renderer.domElement.clientWidth,
                        projected.y * renderer.domElement.clientHeight
                    ]
                };
            }""")
            assert math.degrees(math.atan2(
                before_rotation["projected"][1],
                before_rotation["projected"][0],
            )) == pytest.approx(0, abs=1e-5)

            page.click('[data-view-rotate="roll-ccw"]')
            rotated = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const renderer = app.renderer;
                const target = renderer.controls.target.clone();
                const point = target.clone().add({x: 1, y: 0, z: 0});
                const projected = point.project(renderer.camera);
                return {
                    positions: JSON.stringify(app.state.atoms.positions),
                    cameraPosition: renderer.camera.position.toArray(),
                    cameraUp: renderer.camera.up.toArray(),
                    projected: [
                        projected.x * renderer.domElement.clientWidth,
                        projected.y * renderer.domElement.clientHeight
                    ],
                    step: app.state.display.viewRotationStepDeg,
                    saved: app.designSettingsSnapshot().display
                };
            }""")
            assert rotated["positions"] == before_rotation["positions"]
            assert rotated["cameraPosition"] == pytest.approx(
                before_rotation["cameraPosition"], abs=1e-8
            )
            assert rotated["cameraUp"] == pytest.approx(
                [math.sqrt(0.5), math.sqrt(0.5), 0], abs=1e-7
            )
            assert math.degrees(math.atan2(
                rotated["projected"][1],
                rotated["projected"][0],
            )) == pytest.approx(45, abs=0.05)
            assert rotated["step"] == pytest.approx(45)
            assert rotated["saved"]["viewportBackground"] == "white"
            assert rotated["saved"]["atomDisplayMode"] == "3d"
            assert rotated["saved"]["viewRotationStepDeg"] == pytest.approx(45)

            page.click('[data-view-rotate="roll-cw"]')
            camera_after_roll_pair = page.evaluate("""() => {
                const renderer = window.__ASE_APP__.renderer;
                return {
                    position: renderer.camera.position.toArray(),
                    up: renderer.camera.up.toArray()
                };
            }""")
            assert camera_after_roll_pair["position"] == pytest.approx(
                before_rotation["cameraPosition"], abs=1e-8
            )
            assert camera_after_roll_pair["up"] == pytest.approx([0, 1, 0], abs=1e-8)

            for first, inverse, component, expected_sign, screen_component, screen_sign in (
                ("left", "right", 0, 1, 0, -1),
                ("right", "left", 0, -1, 0, 1),
                ("up", "down", 1, -1, 1, -1),
                ("down", "up", 1, 1, 1, 1),
            ):
                page.evaluate("""() => {
                    const app = window.__ASE_APP__;
                    const camera = app.renderer.camera;
                    const target = app.renderer.controls.target;
                    const distance = Math.max(camera.position.distanceTo(target), 4);
                    camera.position.set(target.x, target.y, target.z + distance);
                    camera.up.set(0, 1, 0);
                    app.completeCameraViewChange('test-top-view');
                }""")
                camera_before_pair = page.evaluate("""() => {
                    const renderer = window.__ASE_APP__.renderer;
                    return {
                        position: renderer.camera.position.toArray(),
                        up: renderer.camera.up.toArray()
                    };
                }""")
                probe_before = page.evaluate("""direction => {
                    const renderer = window.__ASE_APP__.renderer;
                    const target = renderer.controls.target.clone();
                        const offsets = {
                            left: [1, 0, 0],
                            right: [-1, 0, 0],
                            up: [0, 1, 0],
                            down: [0, -1, 0]
                    };
                    const point = target.clone().add({
                        x: offsets[direction][0],
                        y: offsets[direction][1],
                        z: offsets[direction][2]
                    });
                    renderer.camera.updateMatrixWorld(true);
                    const projected = point.clone().project(renderer.camera);
                    return {
                        projected: [projected.x, projected.y],
                        distance: point.distanceTo(renderer.camera.position)
                    };
                }""", first)
                page.click(f'[data-view-rotate="{first}"]')
                moved_direction = page.evaluate("""() => {
                    const renderer = window.__ASE_APP__.renderer;
                    return renderer.camera.position.clone()
                        .sub(renderer.controls.target).normalize().toArray();
                }""")
                assert moved_direction[component] * expected_sign > 0.6
                probe_after = page.evaluate("""direction => {
                    const renderer = window.__ASE_APP__.renderer;
                    const target = renderer.controls.target.clone();
                        const offsets = {
                            left: [1, 0, 0],
                            right: [-1, 0, 0],
                            up: [0, 1, 0],
                            down: [0, -1, 0]
                    };
                    const point = target.clone().add({
                        x: offsets[direction][0],
                        y: offsets[direction][1],
                        z: offsets[direction][2]
                    });
                    renderer.camera.updateMatrixWorld(true);
                    const projected = point.clone().project(renderer.camera);
                    return {
                        projected: [projected.x, projected.y],
                        distance: point.distanceTo(renderer.camera.position)
                    };
                }""", first)
                assert (
                    probe_after["projected"][screen_component]
                    - probe_before["projected"][screen_component]
                ) * screen_sign > 1e-4
                if first in {"left", "right"}:
                    assert probe_after["distance"] < probe_before["distance"]
                else:
                    assert probe_after["distance"] > probe_before["distance"]
                page.click(f'[data-view-rotate="{inverse}"]')
                camera_after_pair = page.evaluate("""() => {
                    const renderer = window.__ASE_APP__.renderer;
                    return {
                        position: renderer.camera.position.toArray(),
                        up: renderer.camera.up.toArray()
                    };
                }""")
                assert camera_after_pair["position"] == pytest.approx(
                    camera_before_pair["position"], abs=1e-8
                )
                assert camera_after_pair["up"] == pytest.approx(
                    camera_before_pair["up"], abs=1e-8
                )

            undo_baseline = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const camera = app.renderer.camera;
                const target = app.renderer.controls.target;
                const distance = Math.max(camera.position.distanceTo(target), 4);
                camera.position.set(target.x, target.y, target.z + distance);
                camera.up.set(0, 1, 0);
                app.completeCameraViewChange('test-undo-baseline');
                app.resetHistoryTimeline();
                document.querySelector('#app-viewport canvas').focus();
                return app.cameraSettingsSnapshot();
            }""")
            page.click('[data-view-rotate="up"]')
            undo_moved = page.evaluate("""() => ({
                camera: window.__ASE_APP__.cameraSettingsSnapshot(),
                undoKinds: window.__ASE_APP__.undoTimeline.map(action => action.kind),
                redoCount: window.__ASE_APP__.redoTimeline.length
            })""")
            assert undo_moved["undoKinds"] == []
            assert undo_moved["redoCount"] == 0
            assert undo_moved["camera"]["position"] != pytest.approx(
                undo_baseline["position"], abs=1e-8
            )

            visual_baseline = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.resetHistoryTimeline();
                return {
                    color: app.state.display.labelColors.O || null,
                    rendered: app.labelVisualColor('O')
                };
            }""")
            page.evaluate("""() => {
                const input = document.querySelector('.label-color-input[data-atom-label="O"]');
                input.value = '#12a4d9';
                input.dispatchEvent(new Event('input', {bubbles: true}));
                input.dispatchEvent(new Event('change', {bubbles: true}));
            }""")
            page.wait_for_function(
                "window.__ASE_APP__.undoTimeline.length === 1"
                " && window.__ASE_APP__.undoTimeline[0].kind === 'visual'"
            )
            assert page.evaluate(
                "window.__ASE_APP__.state.display.labelColors.O"
            ) == "#12a4d9"

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Control+z")
            page.wait_for_function(
                "window.__ASE_APP__.undoTimeline.length === 0"
                " && window.__ASE_APP__.redoTimeline.length === 1"
            )
            visual_undone = page.evaluate("""() => ({
                color: window.__ASE_APP__.state.display.labelColors.O || null,
                rendered: window.__ASE_APP__.labelVisualColor('O'),
                camera: window.__ASE_APP__.cameraSettingsSnapshot()
            })""")
            assert visual_undone["color"] == visual_baseline["color"]
            assert visual_undone["rendered"] == visual_baseline["rendered"]
            assert visual_undone["camera"]["position"] == pytest.approx(
                undo_moved["camera"]["position"], abs=1e-8
            )
            assert visual_undone["camera"]["up"] == pytest.approx(
                undo_moved["camera"]["up"], abs=1e-8
            )

            page.keyboard.press("Control+Shift+z")
            page.wait_for_function(
                "window.__ASE_APP__.undoTimeline.length === 1"
                " && window.__ASE_APP__.redoTimeline.length === 0"
            )
            assert page.evaluate("""() => ({
                color: window.__ASE_APP__.state.display.labelColors.O,
                rendered: window.__ASE_APP__.labelVisualColor('O')
            })""") == {
                "color": "#12a4d9",
                "rendered": "#12a4d9",
            }

            appearance_baseline = page.evaluate("""() => ({
                radius: window.__ASE_APP__.state.display.labelRadii.O,
                material: window.__ASE_APP__.state.display.labelMaterials.O || 'standard'
            })""")
            changed_radius = appearance_baseline["radius"] + 0.17
            page.evaluate("""value => {
                const input = document.querySelector(
                    '.label-radius-input[data-atom-label="O"]'
                );
                input.value = value;
                input.dispatchEvent(new Event('input', {bubbles: true}));
                input.dispatchEvent(new Event('change', {bubbles: true}));
            }""", f"{changed_radius:.4f}")
            page.wait_for_function("window.__ASE_APP__.undoTimeline.length === 2")
            page.evaluate("""() => {
                const select = document.querySelector(
                    '.appearance-material-select[data-atom-label="O"]'
                );
                select.value = 'metal';
                select.dispatchEvent(new Event('change', {bubbles: true}));
            }""")
            page.wait_for_function("window.__ASE_APP__.undoTimeline.length === 3")

            page.locator("#app-viewport canvas").focus()
            page.keyboard.press("Control+z")
            page.wait_for_function("window.__ASE_APP__.undoTimeline.length === 2")
            material_undone = page.evaluate("""() => ({
                radius: window.__ASE_APP__.state.display.labelRadii.O,
                material: window.__ASE_APP__.state.display.labelMaterials.O || 'standard'
            })""")
            assert material_undone["radius"] == pytest.approx(changed_radius)
            assert material_undone["material"] == appearance_baseline["material"]

            page.keyboard.press("Control+z")
            page.wait_for_function("window.__ASE_APP__.undoTimeline.length === 1")
            appearance_undone = page.evaluate("""() => ({
                color: window.__ASE_APP__.state.display.labelColors.O,
                radius: window.__ASE_APP__.state.display.labelRadii.O,
                material: window.__ASE_APP__.state.display.labelMaterials.O || 'standard'
            })""")
            assert appearance_undone == {
                "color": "#12a4d9",
                "radius": appearance_baseline["radius"],
                "material": appearance_baseline["material"],
            }

            orbit_baseline = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                const camera = app.renderer.camera;
                const target = app.renderer.controls.target;
                const distance = Math.max(camera.position.distanceTo(target), 4);
                camera.position.set(target.x, target.y, target.z + distance);
                camera.up.set(0, 1, 0);
                app.completeCameraViewChange('test-orbit-undo-baseline');
                app.resetHistoryTimeline();
                return app.cameraSettingsSnapshot();
            }""")
            canvas_box = page.locator("#app-viewport canvas").bounding_box()
            assert canvas_box is not None
            orbit_x = canvas_box["x"] + canvas_box["width"] * 0.35
            orbit_y = canvas_box["y"] + canvas_box["height"] * 0.35
            page.mouse.move(orbit_x, orbit_y)
            page.mouse.down(button="middle")
            page.mouse.move(orbit_x + 90, orbit_y + 55, steps=8)
            page.mouse.up(button="middle")
            page.wait_for_timeout(120)
            orbit_moved = page.evaluate("window.__ASE_APP__.cameraSettingsSnapshot()")
            assert orbit_moved["position"] != pytest.approx(
                orbit_baseline["position"], abs=1e-8
            )
            assert page.evaluate("window.__ASE_APP__.undoTimeline.length") == 0

            translation_baseline = page.evaluate("""() => {
                const app = window.__ASE_APP__;
                app.resetHistoryTimeline();
                return {
                    positions: app.state.atoms.positions.map(position => [...position]),
                    cell: app.state.atoms.cell.map(vector => [...vector])
                };
            }""")
            _expand_inspector(page)
            _select_structure_section(page, "cell-replication")
            page.wait_for_timeout(450)
            page.fill("#translate-x", "1.25")
            page.fill("#translate-y", "-0.5")
            page.fill("#translate-z", "0.75")
            page.click("#btn-apply-translation")
            page.wait_for_function(
                """() => {
                    const app = window.__ASE_APP__;
                    const expected = [1.25, -0.5, 0.75];
                    return app.state.display.translation.every(
                        (value, index) => Math.abs(value - expected[index]) < 1e-8
                    ) && app.renderer.domElement.dataset.visualTranslation === '1.250000,-0.500000,0.750000';
                }"""
            )
            translated_ui = page.evaluate("""() => ({
                positions: window.__ASE_APP__.state.atoms.positions,
                cell: window.__ASE_APP__.state.atoms.cell,
                undoKinds: window.__ASE_APP__.undoTimeline.map(action => action.kind),
                translation: window.__ASE_APP__.state.display.translation,
                atomGroup: window.__ASE_APP__.renderer.atomMeshes.position.toArray(),
                cellGroup: window.__ASE_APP__.renderer.cellGroup.position.toArray(),
                inputs: ['translate-x', 'translate-y', 'translate-z'].map(
                    id => Number(document.getElementById(id).value)
                )
            })""")
            assert translated_ui["undoKinds"] == []
            assert translated_ui["inputs"] == [1.25, -0.5, 0.75]
            assert translated_ui["translation"] == pytest.approx([1.25, -0.5, 0.75])
            assert translated_ui["atomGroup"] == pytest.approx([1.25, -0.5, 0.75])
            assert translated_ui["cellGroup"] == pytest.approx([0, 0, 0])
            np.testing.assert_allclose(
                translated_ui["cell"],
                translation_baseline["cell"],
            )
            for current_position, original_position in zip(
                translated_ui["positions"],
                translation_baseline["positions"],
            ):
                assert current_position == pytest.approx(original_position)

            page.fill("#translate-x", "0")
            page.fill("#translate-y", "0")
            page.fill("#translate-z", "0")
            page.click("#btn-apply-translation")
            page.wait_for_function(
                "window.__ASE_APP__.renderer.domElement.dataset.visualTranslation === '0.000000,0.000000,0.000000'"
            )
            translation_reset = page.evaluate("""() => ({
                positions: window.__ASE_APP__.state.atoms.positions,
                cell: window.__ASE_APP__.state.atoms.cell,
                translation: window.__ASE_APP__.state.display.translation,
                inputs: ['translate-x', 'translate-y', 'translate-z'].map(
                    id => Number(document.getElementById(id).value)
                )
            })""")
            np.testing.assert_allclose(
                translation_reset["positions"],
                translation_baseline["positions"],
            )
            np.testing.assert_allclose(
                translation_reset["cell"],
                translation_baseline["cell"],
            )
            assert translation_reset["translation"] == [0, 0, 0]
            assert translation_reset["inputs"] == [0, 0, 0]

            assert page.evaluate(
                "JSON.stringify(window.__ASE_APP__.state.atoms.positions)"
            ) == before_rotation["positions"]
            browser.close()
    finally:
        editor.close()

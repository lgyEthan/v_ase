"""Scene structure overlays share a camera, never a scientific atom list."""
import asyncio

import numpy as np
import pytest
from ase import Atoms
from fastapi import HTTPException
from playwright.sync_api import sync_playwright

from v_ase import server
from v_ase.analysis import calculate_rdf
from v_ase.export import export_html_response
from v_ase.project import read_project_archive, read_project_html, write_project_archive
from v_ase.session import EditorSession, sessions
from v_ase.structure_overlays import import_rows, structure
from v_ase.viewer import find_free_port, view


def make_project(tmp_path):
    atoms = Atoms('CuO', positions=[[0, 0, 0], [1.7, 0, 0]], cell=[6, 6, 6], pbc=True)
    atoms.set_celldisp([.1, .2, .3])
    guest = EditorSession('guest', atoms.copy(), atoms)
    style = dict(labelColors={'Cu': '#123456'}, labelMaterials={'Cu': 'rubber'},
                 showCell=True, cellColor='#ff77aa', showBonds=True, bondMode='manual',
                 manualBondPairs=[[0, 1]], bondThickness=.16, supercell=[4, 1, 1])
    return write_project_archive(tmp_path/'guest.vase', guest, {'display': style})


def test_nested_snapshot_and_isolated_calculations(tmp_path):
    project = read_project_archive(make_project(tmp_path))
    rows, _ = import_rows(project, 'guest.vase')
    rows[0]['offset'] = [50, 21, -3]
    atoms = Atoms('H2', positions=[[0, 0, 0], [.75, 0, 0]], cell=[6]*3, pbc=True)
    session = EditorSession('host-overlay-test', atoms.copy(), atoms, structure_overlays={'0': rows})
    sessions[session.session_id] = session
    try:
        options = {'mode': 'host-guest', 'max_area_ratio': 4}
        assert server._run_commensurate_search(session, options)['candidates']
        guest = structure(rows[0])
        assert np.allclose(guest.positions, project.frames[0].positions)
        assert np.allclose(guest.get_celldisp().reshape(3), [.1, .2, .3])
        for target, request in [(atoms, {}), (guest, {'overlay_id': rows[0]['id']})]:
            rdf = server._calculate_session_rdf(session, request)
            np.testing.assert_allclose(rdf.total, calculate_rdf(target).total)
        output = tmp_path/'nested.html'
        output.write_bytes(export_html_response(session, {'embed_project': True}).body)
        saved = read_project_html(output)
        assert saved.settings['structureOverlays']['0'] == rows
        nested, _ = import_rows(saved, 'nested.html')
        assert nested[1]['parent'] == nested[0]['id'] and nested[1]['id'] != rows[0]['id']
        assert nested[1]['offset'] == rows[0]['offset']
        session.structure_overlays = {'0': nested}
        with pytest.raises(ValueError, match='one overlay'):
            server._run_commensurate_search(session, options)
        with pytest.raises(HTTPException):
            asyncio.run(server.change_structure_overlay(session.session_id, {'id':'other', 'remove':True}))
        asyncio.run(server.change_structure_overlay(session.session_id, {'id':nested[0]['id'], 'remove':True}))
        assert session.structure_overlays == {}
        session.undo()
        assert session.structure_overlays['0'] == nested
        session.redo()
        assert session.structure_overlays == {}
    finally:
        sessions.pop(session.session_id)


def test_browser_overlay_controls_and_independent_graphs(tmp_path):
    path = make_project(tmp_path)
    host = Atoms('H2', positions=[[0, 0, 0], [.75, 0, 0]], cell=[6]*3, pbc=True)
    editor = view([host, host.copy()], notebook=True, open_browser=False, block=False,
                  viz_only=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            p = browser.new_page(viewport={'width': 1440, 'height': 900})
            p.set_default_timeout(10000)
            errors = []
            p.on('pageerror', lambda err: (errors.append(str(err)), print(err)))
            p.on('console', lambda msg: print(msg.text[:300]) if msg.type == 'error' else None)
            p.goto(editor.url)
            p.wait_for_function('window.__ASE_APP__?.collaborationReady')
            p.evaluate('window.a = window.__ASE_APP__; window.r = a.renderer;')
            p.evaluate("""() => {
                a.showOpenFileModal(new File([], 'castle.vase'), {chooseDestination:true});
            }""")
            assert p.locator('.open-file-runtime').is_hidden()
            p.locator('input[name="open-file-mode"][value="overlay"]').check()
            assert p.locator('#open-file-confirm').inner_text() == 'Add as Overlay'
            p.locator('#open-file-cancel').click()
            assert not p.evaluate('a.structureOverlays().length')

            def add(file):
                with p.expect_file_chooser() as chooser:
                    p.locator('[data-object-id="add-overlay"]').click()
                chooser.value.set_files(str(file))
                p.locator('#overlay-confirm').wait_for()
                assert 'Sun' in p.locator('#overlay-warnings').inner_text()
                p.locator('#overlay-confirm').click()
                p.evaluate('async () => await a.overlayMutation')
            add(path)
            p.wait_for_function('r.structureLayers?.size === 1')
            assert p.evaluate("""() => {
                const l = [...r.structureLayers.values()][0];
                return l.atomVisualColor(0) === '#123456' && l.atomMaterialPreset(0) === 'rubber'
                  && l.displayOptions.cellColor === '#ff77aa' && l.baseBondCount === 1
                  && l.scene.position.length() > 6 && r.atomMeshByIndex.size === 2
                  && l.displayOptions.supercell.join() === '4,1,1'
                  && a.commensurateMode() === 'host-guest';
            }""")
            for key, group in [('showAtoms','atomMeshes'), ('showCell','cellGroup'), ('showBonds','bondGroup')]:
                box = p.locator(f'[data-scene-visibility$=":{key}"]')
                for value in [False, True]:
                    box.click()
                    p.wait_for_function(f"[...r.structureLayers.values()][0].{group}.visible === {str(value).lower()}")
            p.evaluate("a.openEditorRoute('rdf')")
            p.locator('#btn-rdf-calculate').click()
            p.locator('#rdf-plot .xtitle').wait_for()
            p.locator('#rdf-structure').select_option(index=1)
            p.locator('#btn-rdf-calculate').click()
            p.locator('.overlay-distribution .xtitle').wait_for()
            assert p.locator('#rdf-plot .xtitle').is_visible()
            p.locator('#rdf-bins').fill('91')
            p.locator('#btn-rdf-calculate').click()
            p.wait_for_function('[...a.overlayPlots.values()][0].plot.data[0].x.length === 91')
            assert p.evaluate('a.state.rdfResult.radius.length') == 200
            graph_doc = tmp_path/'guest-plot.html'
            data = p.evaluate("""async () => {
                const {contract} = await a.renderHtmlCompositionPreview({width: 800, height: 600, options:{ includeGraph:true }});
                return { settings: a.projectSettingsSnapshot('html', contract), export_profile: contract };
            }""")
            assert len(data['export_profile']['overlayGraphs']) == 1
            graph_doc.write_bytes(export_html_response(sessions[editor.session_id], dict(data, embed_project=True)).body)
            offline = browser.new_page()
            offline.on('pageerror', lambda err: errors.append(str(err)))
            offline.goto(graph_doc.as_uri())
            offline.locator('.standalone-rdf-overlay .xtitle').wait_for(timeout=30000)
            assert offline.evaluate('window.v_aseStandalone.renderer.structureLayers.size') == 1
            offline.close()
            p.evaluate('async () => await a.loadFrame(1)')
            assert p.evaluate('r.structureLayers.size') == 0
            p.evaluate('async () => await a.loadFrame(0)')
            assert p.evaluate('r.structureLayers.size') == 1
            p.evaluate('async settings => await a.restoreProjectRdf(settings)', data['settings'])
            p.locator('.overlay-distribution .xtitle').wait_for()
            assert p.evaluate('[...a.overlayPlots.values()][0].plot.data[0].x.length') == 91
            saved = tmp_path/'nested.html'
            saved.write_bytes(export_html_response(sessions[editor.session_id], {'embed_project':True}).body)
            add(saved)
            p.wait_for_function('r.structureLayers.size === 3')
            assert p.locator('#chk-commensurate-guide').is_enabled()
            assert p.locator('#overlay-match-guest option').count() == 3
            assert p.evaluate("a.commensurateMode()") == 'host-guest'
            assert p.locator('[data-depth="2"][data-scene-id^="structure:"]').count() == 3
            assert not errors
            browser.close()
    finally:
        editor.close()


def test_frame_copy_delete_match_and_restore(tmp_path):
    from ase.constraints import FixAtoms
    guest = Atoms('CuO', positions=[[0, 0, 0], [1.7, 0, 0]], cell=[6]*3, pbc=True)
    guest.set_constraint(FixAtoms([0]))
    guest.set_tags([8, 9])
    guest.set_masses([66., 18.])
    guest_doc = EditorSession('guest-source', guest.copy(), guest)
    path = write_project_archive(tmp_path/'.castle.vase', guest_doc, {})
    rows, _ = import_rows(read_project_archive(path), path.name)
    rows[0]['offset'] = [100, 0, 0]
    host = Atoms('H2', positions=[[0, 0, 0], [.75, 0, 0]], cell=[6]*3, pbc=True)
    session = EditorSession('overlay-history', host.copy(), host, structure_overlays={'0':rows})
    sid = session.session_id
    sessions[sid] = session
    try:
        asyncio.run(server.duplicate_trajectory_frame(sid, {'frame_index':0}))
        assert session.structure_overlays == {'0': rows, '1': rows}
        asyncio.run(server.change_structure_overlay(sid, {
            'frame_index':1, 'id':rows[0]['id'], 'offset':[13, 4, 0]}))
        assert session.structure_overlays['0'][0]['offset'] == [100, 0, 0]
        asyncio.run(server.delete_trajectory_frame(sid, {'frame_index':0}))
        assert session.structure_overlays['0'][0]['offset'] == [13, 4, 0]
        session.undo()
        assert session.frame_count == 2 and session.structure_overlays['0'] == rows
        session.redo()
        options = {'mode':'host-guest', 'max_area_ratio':1, 'strain_tolerance':.01}
        candidate = server._run_commensurate_search(session, options)['candidates'][0]
        request = dict(options, candidate=candidate, frame_index=0, guest_offset=[0, 0, 3])
        preview = asyncio.run(server.preview_commensurate_supercell(sid, request))
        assert preview['materialization_supported']
        asyncio.run(server.apply_commensurate_supercell(sid, request))
        assert not session.structure_overlays
        assert session.working_atoms.get_chemical_symbols() == ['H','H','Cu','O']
        assert session.working_atoms.get_tags().tolist()[-2:] == [8, 9]
        assert session.working_atoms.get_masses().tolist()[-2:] == [66., 18.]
        assert session.working_atoms.constraints[0].get_indices().tolist() == [2]
        assert np.allclose(session.working_atoms.positions[-2], [0, 0, 3])
        session.undo()
        assert len(session.working_atoms) == 2 and session.structure_overlays['0'][0]['name'] == '.castle.vase'
    finally:
        sessions.pop(sid)


def test_reject_invalid_overlay_without_mutation(tmp_path):
    from v_ase.structure_overlays import decode, encode
    rows, _ = import_rows(read_project_archive(make_project(tmp_path)), 'broken.vase')
    rows[0]['parent'] = rows[0]['id']
    with pytest.raises(ValueError):
        decode(encode({'0':rows}), 1)
    rows[0]['parent'] = None
    rows[0]['display']['manualBondPairs'] = [None]
    with pytest.raises(ValueError, match='bond pairs'):
        decode(encode({'0':rows}), 1)
    rows[0]['display']['manualBondPairs'] = []
    rows[0]['atoms']['chemical_symbols'] = 'Cu99999999'
    with pytest.raises(ValueError):
        decode(encode({'0':rows}), 1)


def test_materialize_guest_and_match_only_the_chosen_cell(tmp_path):
    from ase.constraints import FixAtoms
    from v_ase.structure_overlays import read_source
    host = Atoms('H', positions=[[0,0,0]], cell=[6]*3, pbc=True)
    guest = Atoms('CO', positions=[[1,1,0], [2,1,0]], cell=[6]*3, pbc=True)
    guest.set_constraint(FixAtoms([1]))
    guest.set_tags([11, 22])
    guest.set_celldisp([.25, .25, .5])
    guest.write(tmp_path/'CO.traj')
    other, _ = import_rows(read_project_archive(make_project(tmp_path)), 'other.vase')
    source = read_source(tmp_path/'CO.traj', 'CO.traj')
    source.frames[0].set_celldisp([.25, .25, .5])  # ASE trajectories omit the origin.
    rows, _ = import_rows(source, 'CO.traj')
    rows[0]['display'].update(manualBondPairs=[[0, 1]], atomColors={'0':'#11aabb'})
    rows[0]['offset'] = [50., 12., -8.]
    sid = 'guest-preview-test'
    session = EditorSession(sid, host.copy(), host, structure_overlays={'0': other + rows})
    sessions[sid] = session
    key = rows[0]['id']
    def patch(**changes):
        return asyncio.run(server.change_structure_overlay(sid, dict(id=key, **changes)))['rows'][1]
    try:
        for invalid in ([0,1,1], [1.5,1,1], [True,1,1], [2], [999999,1,1]):
            with pytest.raises(HTTPException):
                patch(supercell=invalid)
        session.config = {'viz_only': True}
        preview = patch(supercell=[3,1,1])
        assert len(structure(preview)) == 2
        with pytest.raises(HTTPException):
            patch(supercell=[3,1,1], materialize=True)
        session.config['viz_only'] = False
        made = patch(supercell=[3,1,1], materialize=True)
        assert len(session.working_atoms) == 1
        assert made['offset'] == rows[0]['offset']
        assert made['display']['supercell'] == [1,1,1]
        assert made['display']['manualBondPairs'] == [[0,1],[2,3],[4,5]]
        assert made['display']['atomColors']['4'] == '#11aabb'
        atoms = structure(made)
        np.testing.assert_allclose(atoms.cell.array, np.diag([18,6,6]))
        np.testing.assert_allclose(atoms.get_celldisp().ravel(), [-5.75,.25,.5])
        assert atoms.get_tags().tolist() == [11,22]*3
        assert made['atoms']['constraints']['fixed_indices'] == [1,3,5]
        archive = write_project_archive(tmp_path/'made.vase', session, {})
        assert read_project_archive(archive).settings['structureOverlays']['0'][1] == made
        session.undo()
        assert session.structure_overlays['0'][1] == preview
        options = dict(mode='host-guest', host_repeats=[3,1,1], overlay_id=key, max_area_ratio=1)
        result = asyncio.run(server.commensurate_rotation_candidates(sid, options))
        assert result['guest']['name'] == 'CO.traj' and result['guest']['natoms'] == 6
        request = dict(options, candidate=result['candidates'][0], guest_offset=[0,0,3], show_atoms=True)
        proposal = asyncio.run(server.preview_commensurate_supercell(sid, request))
        assert proposal['materialization_supported']
        asyncio.run(server.apply_commensurate_supercell(sid, request))
        assert session.structure_overlays['0'] == other
        assert len(session.working_atoms) == 9
        np.testing.assert_allclose(session.working_atoms.positions[3:,2], 3.)
        session.undo()
        assert session.structure_overlays['0'] == other + [preview]
    finally:
        sessions.pop(sid)


def test_guest_supercell_dialog_and_match_cells(tmp_path):
    host = Atoms('H2', positions=[[0,0,0],[.7,0,0]], cell=[6]*3, pbc=True)
    editor = view(host, notebook=True, open_browser=False, block=False, viz_only=False,
                  port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width':1500,'height':920})
            page.set_default_timeout(12000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(editor.url)
            page.wait_for_function('window.__ASE_APP__?.collaborationReady')
            page.evaluate('window.a = window.__ASE_APP__; window.r = a.renderer')
            def add(file):
                with page.expect_file_chooser() as chooser:
                    page.locator('[data-object-id="add-overlay"]').click()
                chooser.value.set_files(str(file))
                page.locator('#overlay-confirm').click()
                page.evaluate('async () => await a.overlayMutation')
            add(make_project(tmp_path))
            page.evaluate('window.layer = () => [...r.structureLayers.values()][0]')
            page.evaluate("window.original = layer()")
            page.evaluate("a.changeOverlay({id:a.structureOverlays()[0].id,offset:[13,4,-1]})")
            assert page.evaluate('layer() === original && layer().scene.position.toArray().join() === "13,4,-1"')
            assert page.evaluate("layer().supercellGroup.children.some(c => c.userData.supercellCellPreview)")
            assert page.evaluate("layer().supercellGroup.children.some(c => c.userData.supercellInstanced)")
            cell = page.locator('[data-scene-id$=":showCell"]').first
            cell.click(button='right')
            page.locator('#overlay-repeats input').first.fill('2')
            page.locator('#overlay-preview').click()
            page.wait_for_function('layer().displayOptions.supercell[0]===2')
            assert page.evaluate('r.displayOptions.supercell.join()') == '1,1,1'
            cell.click(button='right')
            page.locator('#overlay-set-cell').click()
            page.wait_for_function("layer().atomsData.positions.length===4")
            assert page.evaluate("a.commensurateGuestMetadata().cell[0][0]") == 12
            assert page.evaluate("layer().supercellGroup.children.length") == 0
            host.write(tmp_path/'second.extxyz')
            add(tmp_path/'second.extxyz')
            page.evaluate("a.openEditorRoute('build-match')")
            page.locator('#overlay-match-guest').select_option(index=1)
            assert page.evaluate('a.commensurateGuestMetadata().name') == 'second.extxyz'
            page.locator('#chk-commensurate-guide').check()
            page.wait_for_function("a.state.commensurateSearch?.guest?.name === 'second.extxyz'")
            page.locator('#overlay-match-guest').select_option(index=0)
            page.wait_for_function("a.state.commensurateSearch?.guest?.name === 'guest.vase'")
            page.wait_for_function("a.state.commensurateProposal?.data?.materialization_supported")
            page.locator('#btn-apply-commensurate-cell').click()
            page.wait_for_function("a.structureOverlays().length===1 && a.state.atoms.positions.length > 2")
            assert page.evaluate('a.structureOverlays()[0].name') == 'second.extxyz'
            assert page.evaluate("r.structureOverlayGroup.visible")
            page.keyboard.press('Meta+Shift+b')
            page.locator('#super-x').wait_for(state='visible')
            assert not page.locator('#overlay-repeats').is_visible()
            assert not errors
            browser.close()
    finally:
        editor.close()

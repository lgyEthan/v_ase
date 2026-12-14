"""Notebook/direct editors adopt tabs without reloading the first document."""
from tests.ui_navigation import open_document_menu, open_editor_route

import os
import base64
import json
import pytest
from ase import Atoms
from playwright._impl._errors import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from v_ase.viewer import find_free_port, view
from v_ase.session import EditorSession, create_workspace, sessions
from v_ase.project import write_project_archive
from v_ase.export import export_html_response


@pytest.mark.parametrize("shell", ["direct", "workspace"])
def test_visual_preset_exports_imports_and_applies_only_to_chosen_tab(tmp_path, monkeypatch, shell):
    monkeypatch.setenv("V_ASE_CONFIG_DIR", str(tmp_path / "preferences"))
    atoms = Atoms("OH", positions=[[0, 0, 0], [0.8, 0.2, 0.6]])
    destination_atoms = Atoms("He2O", positions=[[1, 0, 0], [0, 2, 0], [0, 0, 3]])
    project = tmp_path / "Destination.vase"
    write_project_archive(project, EditorSession("destination", destination_atoms.copy(), destination_atoms), {})
    encoded = base64.b64encode(project.read_bytes()).decode("ascii")
    editor = view(atoms, notebook=True, block=False, port=find_free_port(), document_name="Source",
                  open_browser=False, close_on_disconnect=False, viz_only=False)
    workspace = create_workspace(sessions[editor.session_id]) if shell == "workspace" else None
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 850}, accept_downloads=True)
            if workspace:
                page.goto(f"http://127.0.0.1:{editor.port}/workspace?workspace_id={workspace.workspace_id}")
                page.locator('.vg-launch [data-l="later"]').click()
                source = page.frame_locator(".document-pane").first
                pane_selector = ".document-pane"
            else:
                page.goto(editor.url)
                source = page
                pane_selector = ".direct-document-pane"
            source.locator('#app-viewport canvas').wait_for()
            page.wait_for_function("""() => {
                const app = window.__ASE_APP__ || document.querySelector('.document-pane')?.contentWindow?.__ASE_APP__;
                return app?.collaborationReady && app.visualHistoryReady
                    && (!app.workspaceChild || app.workspaceBaselineSettled);
            }""")
            page.evaluate("""async encoded => {
                const app = window.__ASE_APP__ || document.querySelector('.document-pane').contentWindow.__ASE_APP__;
                const settings = app.designSettingsSnapshot();
                Object.assign(settings.display, {
                    viewportBackground:'dark', labelColors:{O:'#114477'},
                    bondMode:'manual', manualBondPairs:[[0,1]], atomColors:{0:'#112233'},
                    hiddenAtomReferences:['atom:0'], atomColorScaleScope:'selected', atomColorScaleIndices:[0],
                });
                settings.applyConstraints = false;
                app.applyDesignSettings(settings);
                app.flushVisualHistoryCommit();
                const sourcePositions = app.state.atoms.positions;
                const file = new File([Uint8Array.from(atob(encoded), char => char.charCodeAt(0))],
                    'Destination.vase', {type:'application/vnd.v-ase.project+zip'});
                await app.openStructureFileInNewTab(file, '', ':', 'edit');
                window.presetSource = app;
                window.presetSourcePositions = JSON.stringify(sourcePositions);
            }""", encoded)
            page.wait_for_function("""selector => {
                const app = document.querySelector(selector + ':not([hidden])')?.contentWindow?.__ASE_APP__;
                return app?.sessionId !== window.presetSource.sessionId && app?.workspaceBaselineSettled
                    && app.workspaceRecoveryAcknowledged && app.state.atoms.positions.length === 3;
            }""", arg=pane_selector)
            target_id = page.evaluate("""selector => {
                const app = document.querySelector(selector + ':not([hidden])').contentWindow.__ASE_APP__;
                window.presetTarget = app;
                const settings = app.designSettingsSnapshot();
                Object.assign(settings.display, {
                    viewportBackground:'white', bondMode:'manual', manualBondPairs:[[0,2]],
                    atomColors:{0:'#ddcc11'}, hiddenAtomReferences:['atom:1']
                });
                app.applyDesignSettings(settings);
                app.flushVisualHistoryCommit();
                window.presetTargetUndo = app.undoTimeline.length;
                return app.sessionId;
            }""", pane_selector)
            page.get_by_role('tab', name='Source', exact=False).click()
            source.get_by_role('tab', name='Style', exact=True).click()
            source.locator('#inspector-tool-trigger').click()
            source.get_by_role('menuitemradio', name='Visual presets').click()

            with page.expect_download() as download:
                source.get_by_role('button', name='Export Preset').click()
            path = tmp_path / "visual-preset.json"
            download.value.save_as(path)
            downloaded = json.loads(path.read_text())["settings"]
            assert downloaded["display"]["labelColors"]["O"] == "#114477"
            assert downloaded["display"]["viewportBackground"] == "dark"
            assert {"positions", "cell", "frames", "applyConstraints"}.isdisjoint(downloaded)
            assert {
                "manualBondPairs", "bondMode", "atomColors", "hiddenAtomReferences",
                "atomColorScaleIndices", "volumetricPlanes",
            }.isdisjoint(downloaded["display"])

            source.get_by_role('button', name='Apply to Open Tab…').click()
            destination = source.get_by_label('Destination tab')
            assert destination.locator('option').count() == 2
            assert source.get_by_role('button', name='Apply Preset', exact=True).is_disabled()
            assert destination.locator('option').nth(1).inner_text() == "Destination.vase"
            destination.select_option(target_id)
            source.get_by_role('button', name='Apply Preset', exact=True).click()
            source.get_by_text('Visual preset applied to Destination.vase.', exact=True).wait_for()
            applied = page.evaluate("""() => {
                const source = window.presetSource, target = window.presetTarget;
                const d = target.state.display;
                return {active: window.__V_ASE_WORKSPACE__.activeSessionId === source.sessionId,
                    sourceSame: JSON.stringify(source.state.atoms.positions) === window.presetSourcePositions,
                    sourceColor: source.state.display.atomColors['0'],
                    positions:target.state.atoms.positions, background:d.viewportBackground,
                    label:d.labelColors.O, color:d.atomColors['0'], hidden:d.hiddenAtomReferences,
                    bonds:d.manualBondPairs, bondMode:d.bondMode, applyConstraints:target.state.applyConstraints,
                    undo:target.undoTimeline.length - window.presetTargetUndo};
            }""")
            assert applied == {
                "active": True, "sourceSame": True, "sourceColor": "#112233",
                "positions": [[1, 0, 0], [0, 2, 0], [0, 0, 3]], "background": "dark",
                "label": "#114477", "color": "#ddcc11", "hidden": ["atom:1"],
                "bonds": [[0, 2]], "bondMode": "manual", "applyConstraints": True, "undo": 1,
            }

            page.get_by_role('tab', name='Destination.vase', exact=False).click()
            target = page.frame_locator(f"{pane_selector}:not([hidden])")
            open_editor_route(target, "settings")
            canvas = target.locator('#app-viewport canvas[data-viewport-tool]')
            shortcut = page.evaluate("window.presetTarget.shortcutPlatform")
            canvas.press('Meta+z' if shortcut == 'mac' else 'Control+z')
            page.wait_for_function("window.presetTarget.state.display.viewportBackground === 'white'")
            with page.expect_file_chooser() as file_picker:
                target.get_by_role('button', name='Import Preset').click()
            file_picker.value.set_files(path)
            target.get_by_text('Visual settings applied to matching labels; new labels use defaults.', exact=True).wait_for()
            assert page.evaluate("""() => {
                const d = window.presetTarget.state.display;
                return d.viewportBackground === 'dark' && d.labelColors.O === '#114477'
                    && d.atomColors['0'] === '#ddcc11' && d.bondMode === 'manual';
            }""")
            if workspace:
                unopened = page.evaluate("window.__V_ASE_WORKSPACE__.createDocument({activate:false})")
                unopened_pane = page.locator(f'.document-pane[data-session-id="{unopened["session_id"]}"]')
                assert unopened_pane.get_attribute('data-loaded') == 'false'
                target.get_by_role('button', name='Apply to Open Tab…').click()
                target.get_by_label('Destination tab').select_option(unopened['session_id'])
                target.get_by_role('button', name='Apply Preset', exact=True).click()
                target.get_by_text('Visual preset applied to Untitled.', exact=True).wait_for()
                assert unopened_pane.is_hidden()
                assert unopened_pane.evaluate("""pane =>
                    pane.contentWindow.__ASE_APP__.state.display.viewportBackground === 'dark'""")
            page.get_by_role('tab', name='Source', exact=False).click()
            page.evaluate("""id => {
                window.__V_ASE_WORKSPACE__.tabs.get(id).pane.contentWindow.location.reload();
            }""", target_id)
            page.wait_for_function("""id => {
                const workspace = window.__V_ASE_WORKSPACE__;
                const entry = workspace.tabs.get(id);
                const app = entry.appInstance;
                return entry.pane.hidden && app !== window.presetTarget && app?.workspaceRecoveryAcknowledged
                    && app.projectFile.filename === 'Destination.vase'
                    && app.state.display.viewportBackground === 'dark'
                    && app.state.display.atomColors['0'] === '#ddcc11';
            }""", arg=target_id)
            browser.close()
    finally:
        editor.close()


def test_direct_editor_adopts_tabs_in_place_and_preserves_host_file_handle():
    editor = view(Atoms("H", positions=[[0, 0, 0]]), notebook=True,
                  block=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                pytest.skip(f"Playwright Chromium unavailable: {error}")
            page = browser.new_page(viewport={"width": 1200, "height": 800})
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1")
            page.evaluate("""() => {
                window.__hostApp=window.__ASE_APP__;
                window.__hostHandle={name:'retained.vase'};
                window.__hostApp.projectFile.handle=window.__hostHandle;
            }""")
            page.locator('#editor-menu-toggle').click()
            open_document_menu(page)
            page.click('[data-editor-menu-action="new"]')
            page.wait_for_function("""() => window.__V_ASE_WORKSPACE__?.tabs?.size===2
                && window.__V_ASE_WORKSPACE__.activeSessionId!==window.__hostApp.sessionId""")
            page.locator('.direct-document-pane:not([hidden])').wait_for(state='visible')
            page.locator('.direct-document-tab').first.locator('.direct-document-select').click()
            assert page.evaluate("""() => {
                const tools=document.getElementById('viewport-tools').getBoundingClientRect();
                const camera=document.getElementById('viewport-camera-tools').getBoundingClientRect();
                return tools.right<=camera.left || tools.left>=camera.right
                    || tools.bottom<=camera.top || tools.top>=camera.bottom;
            }""") is True
            if path := os.environ.get('V_ASE_DIRECT_QA_SCREENSHOT'):
                page.screenshot(path=path)
            assert page.evaluate("""() => window.__ASE_APP__===window.__hostApp
                && window.__hostApp.projectFile.handle===window.__hostHandle
                && !window.__hostApp.disposed""") is True
            page.locator('.direct-document-tab').first.locator('.direct-document-close').click()
            page.wait_for_function("""() => window.__V_ASE_WORKSPACE__.tabs.size===1
                && window.__hostApp.disposed""")
            assert page.locator('.direct-document-pane:not([hidden])').is_visible()
            page.wait_for_function("""() => {
                const child=document.querySelector('.direct-document-pane')?.contentWindow?.__ASE_APP__;
                return child?.collaborationReady && child.workspaceBaselineSettled
                    && child.workspaceBaselineTimer===null && !child.projectFile.dirty;
            }""")
            previous = page.evaluate("window.__V_ASE_WORKSPACE__.activeSessionId")
            page.locator('.direct-document-tab').first.locator('.direct-document-close').click()
            page.wait_for_function("""previous => window.__V_ASE_WORKSPACE__.tabs.size===1
                && window.__V_ASE_WORKSPACE__.activeSessionId!==previous""", arg=previous)
            assert page.locator('#direct-document-bar').is_visible()
            browser.close()
    finally:
        editor.close()


def test_direct_editor_open_file_in_new_tab_preserves_first_document():
    editor = view(Atoms("H", positions=[[0, 0, 0]]), notebook=True,
                  block=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1")
            result = page.evaluate("""async () => {
                const app=window.__ASE_APP__;
                const original=app;
                const handle={name:'original.vase'};
                app.projectFile.handle=handle;
                const file=new File(['2\\nexample\\nH 0 0 0\\nH 1 0 0\\n'],
                    'two-hydrogen.xyz',{type:'text/plain'});
                await app.openStructureFileInNewTab(file,'xyz',':','edit');
                const workspace=window.__V_ASE_WORKSPACE__;
                return {tabs:workspace.tabs.size,hostSame:window.__ASE_APP__===original,
                    handleSame:original.projectFile.handle===handle,
                    active:workspace.activeSessionId!==original.sessionId};
            }""")
            assert result == {"tabs": 2, "hostSame": True, "handleSame": True, "active": True}
            page.wait_for_function("""() => document.querySelector('.direct-document-pane:not([hidden])')
                ?.contentWindow?.__ASE_APP__?.state?.atoms?.positions?.length === 2""")
            browser.close()
    finally:
        editor.close()


def test_direct_editor_dirty_child_close_cancel_then_discard():
    editor = view(Atoms("H", positions=[[0, 0, 0]]), notebook=True,
                  block=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function("window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1")
            page.locator('#editor-menu-toggle').click()
            open_document_menu(page)
            page.click('[data-editor-menu-action="new"]')
            page.wait_for_function("window.__V_ASE_WORKSPACE__?.tabs?.size === 2")
            child = page.frame_locator('.direct-document-pane:not([hidden])')
            child.locator('#app-viewport').wait_for()
            page.wait_for_function("""() => {
                const app=document.querySelector('.direct-document-pane:not([hidden])')
                    ?.contentWindow?.__ASE_APP__;
                return app?.visualHistoryReady && app.workspaceBaselineSettled;
            }""")
            child.locator('#workbench-tabs [data-workbench="style"]').click()
            child.locator('#atom-radius-scale-number').fill('0.85')
            child.locator('#atom-radius-scale-number').press('Tab')
            page.wait_for_function("document.querySelector('.direct-document-tab.active.dirty')")
            page.locator('.direct-document-tab.active .direct-document-close').click()
            child.locator('#modal-keep-editing').click()
            assert page.locator('.direct-document-tab').count() == 2
            page.locator('.direct-document-tab.active .direct-document-close').click()
            child.locator('#modal-discard-document').click()
            page.wait_for_function("window.__V_ASE_WORKSPACE__.tabs.size === 1")
            assert page.evaluate("window.__V_ASE_WORKSPACE__.activeSessionId === window.__ASE_APP__.sessionId")
            browser.close()
    finally:
        editor.close()


@pytest.mark.parametrize('format_name', ['vase', 'html'])
def test_direct_new_project_tab_adopts_format_profile_and_writable_handle(tmp_path, format_name):
    atoms = Atoms('H', positions=[[0, 0, 0]])
    session = EditorSession('new-tab-source', atoms.copy(), atoms.copy(), config={'viz_only': True})
    profile = {'kind': 'html', 'width': 640, 'height': 480,
               'options': {'scaleMode': 'physical', 'pixelsPerAngstrom': 47}}
    settings = {'projectSave': {'html': {'exportProfile': profile}}}
    if format_name == 'html':
        data = export_html_response(session, {'settings': settings, 'embed_project': True,
                                             'document_name': 'audit', 'export_profile': profile}).body
    else:
        source = tmp_path / 'audit.vase'
        write_project_archive(source, session, settings)
        data = source.read_bytes()
    encoded = base64.b64encode(data).decode('ascii')
    editor = view(atoms, notebook=True, block=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function('window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1')
            page.evaluate('''async ({encoded,formatName}) => {
                const bytes=Uint8Array.from(atob(encoded), char=>char.charCodeAt(0));
                const file=new File([bytes], `audit.${formatName}`, {
                    type:formatName==='html'?'text/html':'application/vnd.v-ase.project+zip',
                    lastModified:1234
                });
                const handle={name:file.name, getFile:async()=>file,
                    createWritable:async()=>({write:async()=>{},close:async()=>{}})};
                window.__auditHandle=handle;
                await window.__ASE_APP__.openStructureFileInNewTab(file,'',':','view',{handle});
            }''', {'encoded': encoded, 'formatName': format_name})
            page.wait_for_function('''() => {
                const child=document.querySelector('.direct-document-pane:not([hidden])')?.contentWindow?.__ASE_APP__;
                return child?.projectFile?.format;
            }''')
            result = page.evaluate('''() => {
                const child=document.querySelector('.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__;
                return {format:child.projectFile.format,filename:child.projectFile.filename,
                    handle:child.projectFile.handle===window.__auditHandle,
                    width:child.projectFile.outputProfile?.width,
                    pixelsPerAngstrom:child.projectFile.outputProfile?.options?.pixelsPerAngstrom,
                    dirty:child.projectFile.dirty};
            }''')
            assert result['format'] == format_name
            assert result['filename'] == f'audit.{format_name}'
            assert result['handle'] is True
            if format_name == 'html':
                assert result['width'] == 640
                assert result['pixelsPerAngstrom'] == 47
            page.evaluate('''() => {
                const pane=document.querySelector('.direct-document-pane:not([hidden])');
                window.__oldProjectChild=pane.contentWindow.__ASE_APP__;
                pane.contentWindow.location.reload();
            }''')
            page.wait_for_function('''formatName => {
                const child=document.querySelector('.direct-document-pane:not([hidden])')
                    ?.contentWindow?.__ASE_APP__;
                const workspace=window.__V_ASE_WORKSPACE__;
                return child && child!==window.__oldProjectChild
                    && child.collaborationReady && child.projectFile.format===formatName
                    && child.workspaceRecoveryAcknowledged
                    && workspace.tabs.get(workspace.activeSessionId)?.appInstance===child;
            }''', arg=format_name)
            reloaded = page.evaluate('''() => {
                const child=document.querySelector('.direct-document-pane:not([hidden])')
                    .contentWindow.__ASE_APP__;
                return {format:child.projectFile.format,filename:child.projectFile.filename,
                    handle:child.projectFile.handle===window.__auditHandle,
                    scale:child.projectFile.outputProfile?.options?.pixelsPerAngstrom,
                    dirty:child.projectFile.dirty};
                }''')
            assert reloaded['format'] == format_name
            assert reloaded['filename'] == f'audit.{format_name}'
            assert reloaded['handle'] is True
            assert reloaded['dirty'] is False
            if format_name == 'html':
                assert reloaded['scale'] == 47
            if format_name == 'vase':
                page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .openEditorRoute('appearance')''')
                radius = page.frame_locator('.direct-document-pane:not([hidden])')
                radius.locator('#atom-radius-scale-number').fill('0.85')
                radius.locator('#atom-radius-scale-number').press('Tab')
                page.wait_for_function('''() => document.querySelector(
                    '.direct-document-tab.active.dirty') !== null''')
                page.wait_for_function('''() => {
                    const workspace=window.__V_ASE_WORKSPACE__;
                    return workspace.tabs.get(workspace.activeSessionId)
                        ?.visualSnapshot?.display?.atomRadiusScale===0.85;
                }''')
                before_reload = page.evaluate('''() => {
                    const workspace=window.__V_ASE_WORKSPACE__;
                    const entry=workspace.tabs.get(workspace.activeSessionId);
                    const child=entry.pane.contentWindow.__ASE_APP__;
                    return {current:child.state.display.atomRadiusScale,
                        retained:entry.visualSnapshot?.display?.atomRadiusScale,
                        dirty:entry.dirty};
                }''')
                assert before_reload == {'current': 0.85, 'retained': 0.85, 'dirty': True}
                page.evaluate('''() => {
                    const pane=document.querySelector('.direct-document-pane:not([hidden])');
                    window.__oldProjectChild=pane.contentWindow.__ASE_APP__;
                    pane.contentWindow.location.reload();
                }''')
                page.wait_for_function('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        ?.contentWindow?.__ASE_APP__;
                    const workspace=window.__V_ASE_WORKSPACE__;
                    return child && child!==window.__oldProjectChild
                        && child.collaborationReady && child.projectFile.format==='vase'
                        && workspace.tabs.get(workspace.activeSessionId)?.appInstance===child;
                }''')
                restored = page.evaluate('''() => {
                    const workspace=window.__V_ASE_WORKSPACE__;
                    const entry=workspace.tabs.get(workspace.activeSessionId);
                    const child=entry.pane.contentWindow.__ASE_APP__;
                    return {current:child.state.display.atomRadiusScale,
                        retained:entry.visualSnapshot?.display?.atomRadiusScale,
                        dirty:entry.dirty};
                }''')
                assert restored['current'] == pytest.approx(0.85), restored
                page.wait_for_timeout(350)  # Cross the former delayed baseline timer.
                assert page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .updateProjectDirtyState()''') is True
                page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .openEditorRoute('appearance')''')
                radius = page.frame_locator('.direct-document-pane:not([hidden])')
                for value in ('0.90', '0.95'):
                    radius.locator('#atom-radius-scale-number').fill(value)
                    radius.locator('#atom-radius-scale-number').press('Tab')
                assert page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .state.display.atomRadiusScale''') == pytest.approx(0.95)
                page.evaluate('''() => {
                    const pane=document.querySelector('.direct-document-pane:not([hidden])');
                    window.__oldProjectChild=pane.contentWindow.__ASE_APP__;
                    pane.contentWindow.location.reload();
                }''')
                page.wait_for_function('''() => {
                    const pane=document.querySelector('.direct-document-pane:not([hidden])');
                    const child=pane?.contentWindow?.__ASE_APP__;
                    const entry=window.__V_ASE_WORKSPACE__?.tabs
                        .get(window.__V_ASE_WORKSPACE__.activeSessionId);
                    return child && child!==window.__oldProjectChild
                        && entry?.appInstance===child;
                }''')
                assert page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .state.display.atomRadiusScale''') == pytest.approx(0.95)
                saved_as = page.evaluate('''async () => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        .contentWindow.__ASE_APP__;
                    let size=0, version=1;
                    const handle={name:'after-save-as.vase',
                        isSameEntry:async()=>false,
                        getFile:async()=>({size,lastModified:version}),
                        createWritable:async()=>({
                            write:async blob=>{size=blob.size;},
                            close:async()=>{version+=1;}
                        })};
                    window.__afterSaveAsHandle=handle;
                    child.filePickerAdapter={showSaveFilePicker:async()=>handle};
                    return await child.saveCompactProject({saveAs:true});
                }''')
                assert saved_as is True
                page.wait_for_function('''() => {
                    const workspace=window.__V_ASE_WORKSPACE__;
                    return workspace.tabs.get(workspace.activeSessionId)?.provenance
                        ?.filename==='after-save-as.vase';
                }''')
                assert page.evaluate('''async () => {
                    const listing=await window.v_aseAI.documents();
                    return listing.documents.find(item => item.active)?.title;
                }''') == 'after-save-as.vase'
                page.evaluate('''() => {
                    const pane=document.querySelector('.direct-document-pane:not([hidden])');
                    window.__oldProjectChild=pane.contentWindow.__ASE_APP__;
                    pane.contentWindow.location.reload();
                }''')
                page.wait_for_function('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        ?.contentWindow?.__ASE_APP__;
                    return child && child!==window.__oldProjectChild
                        && child.projectFile.filename==='after-save-as.vase';
                }''')
                assert page.evaluate('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        .contentWindow.__ASE_APP__;
                    return child.projectFile.handle===window.__afterSaveAsHandle
                        && child.state.display.atomRadiusScale===0.95
                        && child.projectFile.dirty===false;
                }''') is True
            if format_name == 'html':
                page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .openEditorRoute('export')''')
                renderer = page.frame_locator('.direct-document-pane:not([hidden])')
                renderer.locator('#renderer-framing-mode').select_option('physical')
                renderer.locator('#renderer-pixels-per-angstrom').fill('51')
                renderer.locator('#renderer-pixels-per-angstrom').press('Tab')
                page.wait_for_function('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        ?.contentWindow?.__ASE_APP__;
                    return child?.projectFile.outputProfile?.options?.pixelsPerAngstrom===51
                        && child.projectFile.dirty;
                }''')
                page.evaluate('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        .contentWindow.__ASE_APP__;
                    child.rotateCameraView('up', 17);
                    child.completeCameraViewChange('recovery-audit');
                    window.__savedCamera=child.cameraSettingsSnapshot();
                }''')
                saved_as = page.evaluate('''async () => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        .contentWindow.__ASE_APP__;
                    let size=0, version=1;
                    const handle={name:'after-save-as.html',
                        isSameEntry:async()=>false,
                        getFile:async()=>({size,lastModified:version}),
                        createWritable:async()=>({
                            write:async blob=>{size=blob.size;},
                            close:async()=>{version+=1;}
                        })};
                    window.__afterSaveAsHandle=handle;
                    child.filePickerAdapter={showSaveFilePicker:async()=>handle};
                    return await child.saveHtmlProject(child.projectFile.outputProfile,
                        {saveAs:true});
                }''')
                assert saved_as is True
                page.wait_for_function('''() => window.__V_ASE_WORKSPACE__
                    .tabs.get(window.__V_ASE_WORKSPACE__.activeSessionId)
                    ?.provenance?.filename==='after-save-as.html' ''')
                page.evaluate('''() => {
                    const pane=document.querySelector('.direct-document-pane:not([hidden])');
                    window.__oldProjectChild=pane.contentWindow.__ASE_APP__;
                    pane.contentWindow.location.reload();
                }''')
                page.wait_for_function('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        ?.contentWindow?.__ASE_APP__;
                    return child && child!==window.__oldProjectChild
                        && child.projectFile.filename==='after-save-as.html';
                }''')
                assert page.evaluate('''() => {
                    const child=document.querySelector('.direct-document-pane:not([hidden])')
                        .contentWindow.__ASE_APP__;
                    return child.projectFile.format==='html'
                        && child.projectFile.outputProfile.options.pixelsPerAngstrom===51
                        && child.projectFile.handle===window.__afterSaveAsHandle
                        && child.projectFile.dirty===false;
                }''') is True
                restored_camera = page.evaluate('''() => document.querySelector(
                    '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                        .cameraSettingsSnapshot()''')
                expected_camera = page.evaluate('window.__savedCamera')
                for key in ('position', 'target', 'up'):
                    assert restored_camera[key] == pytest.approx(expected_camera[key], abs=1e-7)
            browser.close()
    finally:
        editor.close()


def test_direct_workspace_parent_focus_shortcuts_and_http_agent_bridge():
    editor = view(Atoms('H', positions=[[0, 0, 0]]), notebook=True,
                  block=False, port=find_free_port(), close_on_disconnect=False)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(editor.url)
            page.wait_for_function('window.__ASE_APP__?.renderer?.atomMeshByIndex?.size === 1')
            page.evaluate('window.__ASE_APP__.ensureDirectWorkspace()')
            page.evaluate('window.__V_ASE_WORKSPACE__.createDocument()')
            page.wait_for_function('''() => document.querySelector('.direct-document-pane:not([hidden])')
                ?.contentWindow?.__ASE_APP__?.collaborationReady''')
            page.evaluate('''() => {
                const host=window.__ASE_APP__;
                const child=document.querySelector('.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__;
                window.__saveCalls=[];
                host.saveDocument=async()=>window.__saveCalls.push('host');
                child.saveDocument=async()=>window.__saveCalls.push('child');
            }''')
            page.locator('.direct-document-tab.active .direct-document-select').click()
            before_camera = page.evaluate('''() => document.querySelector(
                '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                    .cameraSettingsSnapshot().position''')
            page.keyboard.press('ArrowLeft')
            after_camera = page.evaluate('''() => document.querySelector(
                '.direct-document-pane:not([hidden])').contentWindow.__ASE_APP__
                    .cameraSettingsSnapshot().position''')
            assert after_camera != pytest.approx(before_camera, abs=1e-8)
            page.keyboard.press('Meta+s')
            assert page.evaluate('window.__saveCalls') == ['child']
            assert page.evaluate('''() => {
                const workspace=window.__V_ASE_WORKSPACE__;
                const entry=workspace.tabs.get(workspace.activeSessionId);
                const child=entry.pane.contentWindow.__ASE_APP__;
                entry.dirty=false;
                child.pendingApplyInFlight=true;
                const event=new Event('beforeunload',{cancelable:true});
                window.dispatchEvent(event);
                child.pendingApplyInFlight=false;
                return event.defaultPrevented;
            }''') is True
            response = page.evaluate('''async () => {
                const workspace=window.__V_ASE_WORKSPACE__;
                const result=await fetch(`/api/ai/command/workspace/${workspace.workspaceId}`, {
                    method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({method:'documents',timeout_seconds:5})
                });
                return {status:result.status,body:await result.json()};
            }''')
            assert response['status'] == 200
            assert len(response['body']['result']['documents']) == 2
            assert all(isinstance(item['title'], str) and item['title']
                       for item in response['body']['result']['documents'])
            assert [item['title'] for item in response['body']['result']['documents']] == page.evaluate('''() =>
                [...window.__V_ASE_WORKSPACE__.tabs.values()].map(entry => entry.name)
            ''')
            page.evaluate('window.__V_ASE_WORKSPACE__.closeDocument(window.__ASE_APP__.sessionId)')
            assert page.evaluate('''async () => {
                const listing=await window.v_aseAI.documents();
                return listing.documents.length===1 && (await window.v_aseAI.describe()).protocol;
            }''')
            browser.close()
    finally:
        editor.close()

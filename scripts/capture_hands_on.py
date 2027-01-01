"""Capture working v_ase controls and package the two reproducible surface labs."""
import argparse
import io
import os
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from ase.io import read
from playwright.sync_api import sync_playwright
from capture_readme_screenshots import ROOT, open_scene, set_camera, set_display
from v_ase.server import _tutorial_density_sample, _TUTORIAL_GRIDS

folder = ROOT / 'docs/assets/surface-analysis'


def shot(page, name, node=None):
    page.mouse.move(3, 3)
    page.wait_for_timeout(600)
    (node or page).screenshot(path=str(folder / (name + '.png')), animations='disabled')
    print(name, flush=True)


def densities(page):
    page.wait_for_function('window.__V_ASE_WORKSPACE__?.tutorialEngine?.state === "step"')
    page.evaluate('window.guide=window.__V_ASE_WORKSPACE__.tutorialEngine; void guide.start("cdd.intro")')
    page.locator('[data-vg=start]').click()
    page.wait_for_function("guide.state==='step' && guide.stepId()==='cdd.intro'")
    editor = page.frame_locator('.document-pane:not([hidden])')
    add = editor.locator('#btn-volume-add')
    picker = page.locator('.vgx-picker')
    shot(page,'co-start')
    for i,(directory,label) in enumerate(zip(('1_total','2_slab','3_CO'),('CO on Cu','Cu slab','CO molecule'))):
        add.click()
        picker.locator('[data-name="1_total"]').wait_for()
        if not i:
            shot(page,'co-folders',picker)
        picker.locator(f'[data-name="{directory}"]').dblclick()
        picker.locator('[data-name="CHGCAR"]').click()
        shot(page,['co-choose','co-slab','co-molecule'][i],picker)
        picker.locator('[data-pick=open]').click()
        dialog=editor.locator('#volume-import[open]')
        dialog.wait_for()
        editor.locator('#import-name').fill(label)
        editor.locator('#import-format').select_option('chgcar')
        editor.locator('#volume-import-precision').select_option('float64')
        shot(page,['co-import','co-import-slab','co-import-molecule'][i],dialog)
        editor.locator('#volume-import [type=submit]').click()
        page.wait_for_function('n=>guide.lmem.fields.length===n && !guide.mem.pending',arg=i+1,timeout=90000)
        shot(page,f'co-ready-{i+1}')
    def advance(name):
        page.locator('[data-vg=next]').click()
        page.wait_for_function("id=>guide.state==='step' && guide.stepId()==='cdd.'+id",arg=name,timeout=90000)
    advance('calculate')
    editor.locator('#volume-tool-tab-difference').click()
    rows=editor.locator('#volume-difference-terms .volume-difference-term')
    for i,op in enumerate(('add','subtract','subtract')):
        rows.nth(i).locator('select').select_option(op)
        rows.nth(i).locator('input').fill('1')
        rows.nth(i).locator('input').blur()
    editor.locator('#btn-volume-difference').scroll_into_view_if_needed()
    shot(page,'co-combine')
    editor.locator('#btn-volume-difference').click()
    page.wait_for_function('guide.stepDone', timeout=90000)
    shot(page,'co-result')
    advance('isosurface')
    editor.locator('#volume-surface-mode').select_option('signed')
    for value, suffix in (('0.006','iso'), ('0.012','stronger'),('0.006','pair')):
        level=editor.locator('#volume-level')
        level.fill(value)
        level.blur()
        page.wait_for_timeout(1500)
        shot(page,'co-'+suffix)
    advance('slice')
    shot(page,'co-plane-add')
    editor.locator('#btn-volume-plane-add').click()
    editor.locator('[data-density-plane-axis="0"]').click()
    page.evaluate('''() => {
        const {ctx} = guide, symbols = ctx.app.state.atoms.chemical_symbols;
        return ctx.select(['C', 'O'].map(s => symbols.indexOf(s)));
    }''')
    offset = editor.locator('#volume-plane-fit-offset')
    offset.click()
    page.wait_for_function('''() => {
        const app = guide.ctx.app, plane = app.densityGraph.selectedPlane();
        const cut = app.state.volumetricPlanePayloads.get(plane.id)?.header;
        return cut?.hkl.join(',') === '1,0,0' && Math.abs(cut.offset_angstrom - 3.19524) < 1e-4;
    }''')
    offset.scroll_into_view_if_needed()
    shot(page,'co-plane')
    button=editor.locator('#volume-open-section')
    if button.get_attribute('aria-pressed')!='true':
        button.click()
    page.wait_for_function('guide.stepDone',timeout=60000)
    page.locator('[data-vg=min]').click()
    page.wait_for_timeout(1200)
    shot(page,'co-cross-section')
    editor.locator('#density-settings').click()
    editor.locator('#density-graph-style').select_option('both')
    editor.locator('#density-graph-step').fill('0.006')
    editor.locator('#density-graph-step').blur()
    editor.locator('#density-graph-atoms').check()
    editor.locator('#density-labels').check()
    page.wait_for_function('''() => guide.ctx.app.densityGraph.plot.data.some(
        trace => trace.type === 'contour' && trace.contours.size === 0.006)''')
    shot(page,'co-contours')
    editor.locator('#density-graph-style').select_option('contours')
    page.wait_for_function("() => !guide.ctx.app.densityGraph.plot.data.some(trace => trace.type === 'heatmap')")
    shot(page,'co-lines')


def vacuum(browser):
    with tempfile.TemporaryDirectory() as temp, ZipFile(ROOT/'examples/cu111_locpot/Cu111-LOCPOT.zip') as archive:
        path=Path(archive.extract('LOCPOT',temp))
        doc,p=open_scene(browser,str(path),viz_only=True)
        try:
            p.set_viewport_size({'width':1440,'height':940})
            p.evaluate("window.__V_ASE_APP__.openEditorRoute('volumetric')")
            p.locator('#volume-open-average').scroll_into_view_if_needed()
            shot(p,'cu-open')
            p.locator('#volume-open-average').click()
            p.wait_for_function("window.__V_ASE_APP__.densityGraph.current?.profileView?.profile.axis === 2")
            p.locator('[data-camera-preset="front"]').first.click()
            p.wait_for_timeout(800)
            shot(p,'cu-plain')
            p.locator('#density-settings').click()
            if not p.locator('#vac-region').is_visible():
                p.locator('#density-vacuum > summary').click()
            p.locator('#vac-region').scroll_into_view_if_needed()
            plot=p.locator('#density-graph-plot .nsewdrag').first
            box=plot.bounding_box()
            p.mouse.click(box['x']+box['width']*.87,box['y']+box['height']*.35)
            p.mouse.move(8,8)
            p.wait_for_function("window.__V_ASE_APP__.densityGraph.current?.pinMeshes.length===1")
            shot(p,'cu-edge')
            p.locator('#vac-region').select_option('0')
            p.wait_for_function("document.querySelector('#vac-result').textContent.includes('n=229')")
            p.locator('#vac-result').scroll_into_view_if_needed()
            print(p.locator('#vac-result').inner_text(),flush=True)
            shot(p,'cu-band')
            p.locator('#density-vacuum').screenshot(path=str(folder/'cu-lower.png'))
            p.locator('[data-camera-preset="3d"]').first.click(timeout=4500)
            shot(p,'cu-vacuum')
        finally:
            p.close()
            doc.close()


def fragments(browser):
    total=read(io.BytesIO(_tutorial_density_sample('CO_Cu.traj')),format='traj')
    with ZipFile(folder/'CO-Cu-inputs.zip','w',compression=ZIP_DEFLATED,compresslevel=5) as z:
        for i,(name,d) in enumerate(zip(_TUTORIAL_GRIDS,('1_total','2_slab','3_CO'))):
            raw=_tutorial_density_sample(name)
            pos=raw.split(b'\n\n')[0]+b'\n'
            z.writestr(d+'/POSCAR',pos)
            z.writestr(d+'/CHGCAR',raw)
            atoms=read(io.StringIO(pos.decode('ascii')),format='vasp')
            assert len(atoms)==[18,16,2][i]
            assert np.allclose(total.cell,atoms.cell)
            doc,page=open_scene(browser,atoms,show_bonds=True,viz_only=True)
            try:
                page.set_viewport_size({'width':1210,'height':980})
                set_display(page,dict(showGrid=False,showAxes=False,showCell=True,viewportBackground="white",projectionMode='orthographic'))
                center=total.cell.array.sum(axis=0)/2
                set_camera(page,target=center.tolist(),position=(center+[12,-43,3]).tolist())
                el=page.locator('#viewport canvas').first
                if not el.count():el=page.locator('canvas:visible').first
                shot(page,'system-'+str(i),el)
            finally:
                page.close()
                doc.close()
        z.writestr('README.txt','CO on Cu. Frozen geometries and reconstructed charge grids from the v_ase CO-on-Cu project. For visualization only. No PAW augmentation blocks or POTCAR. Do not use as restart files.\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tasks',nargs='*',default=['fragments','vacuum','density'])
    args=parser.parse_args()
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['V_ASE_CONFIG_DIR']=tmp
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                if 'fragments' in args.tasks:fragments(browser)
                if 'vacuum' in args.tasks:vacuum(browser)
            finally:browser.close()
        if 'density' in args.tasks:
            from tests.test_tutorial import tutorial_page
            pages=tutorial_page.__wrapped__(None)
            try:
                p=next(pages)
                p.set_viewport_size({'width':1440,'height':940})
                p.set_default_timeout(30000)
                densities(p)
            finally:pages.close()


if __name__=='__main__':
    main()

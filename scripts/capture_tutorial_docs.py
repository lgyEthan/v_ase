"""Record tutorial instructions and before/after views from both real walkthroughs."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tests.test_tutorial import tutorial_page


# For actions that return to the same view, show the useful intermediate state.
DETAIL_VIEWS = {
    'export.frame-shot': 'guide.ctx.mem.left && !guide.ctx.app.cameraViewActive',
    'export.export-image': "guide.ctx.visible('#modal-export-image')",
    'export.vase-html': "guide.ctx.visible('#html-export-confirm')",
    'overlay.scene': 'guide.ctx.mem.hidden && guide.ctx.app.structureOverlays()[0].display.showAtoms === false',
}


def capture(page, language, destination):
    destination.mkdir(parents=True, exist_ok=True)
    page.set_viewport_size({'width':1440,'height':940})
    page.set_default_timeout(90000)
    failures=[]
    page.on('pageerror', lambda e: failures.append(str(e)))
    page.evaluate('lang=>guide.ws.applyWorkspaceLanguage(lang)',language)
    page.locator('.vg-card select[data-vg-lang]').select_option(language)
    page.evaluate("""() => {
        window.states = {};
        window.sample = () => {
            const g=guide;
            if (g.state !== 'step' || g.card.hidden || g.collapsed) return;
            const node=g.card.querySelector('.vg-card-body');
            if (!node || node.querySelector('h2')?.textContent !== g.val(g.step.title)) return;
            const copy=node.cloneNode(true);
            copy.querySelector('h2').remove();
            copy.querySelectorAll('svg').forEach(v => {
                v.replaceWith(v.classList.contains('vg-loop-symbol') ? '↻' : ' ');
            });
            const text=copy.innerHTML.trim();
            const items=window.states[g.stepId()] ||= [];
            if (text && !items.includes(text)) items.push(text);
        };
        window.timer = setInterval(window.sample, 100);
        void guide.start('view.rotate');
    }""")
    rows=[]
    for i in range(page.evaluate('guide.allStepIds().length')):
        page.wait_for_function("['intro','step'].includes(guide.state)")
        if page.evaluate("guide.state==='intro'"):
            page.locator('[data-vg=start]').click()
        page.wait_for_function("guide.state==='step'")
        page.wait_for_timeout(490)
        page.mouse.move(4,4)
        record = page.evaluate("""() => {
            const g=guide;
            sample();
            const box=g.card.getBoundingClientRect();
            return {id:g.stepId(), section:g.li+1, number:g.si+1, lesson:g.val(g.lesson.title),
                    group:g.lessonLabel().group, title:g.val(g.step.title),
                    overflow:box.x<0 || box.right>innerWidth+1 || box.bottom>innerHeight-g.dockHeight()+1,
                    demo:!!g.step.showMe && !g.stepDone};
        }""")
        step=record['id']
        print(i+1,step,flush=True)
        if record['overflow']:
            failures.append('overflow '+step)
        if step == 'path.endpoints':
            assert page.evaluate("guide.ws.tabs.size === 1 && !guide.ctx.app.state.atoms?.positions?.length")
        page.screenshot(path=str(destination/(step+'.png')))
        result_image = destination / (step + '-result.png')
        if record['demo']:
            page.locator('[data-vg=showme]').click()
            if step in DETAIL_VIEWS:
                page.wait_for_function(DETAIL_VIEWS[step])
                page.wait_for_timeout(150)
                page.screenshot(path=str(result_image))
            page.wait_for_function('!guide.showing', timeout=210000)
            page.wait_for_timeout(420)
            if not page.evaluate('guide.stepDone'):
                failures.append('incomplete '+step)
        page.mouse.move(4,4)
        if step not in DETAIL_VIEWS:
            page.screenshot(path=str(result_image))
        record.update(page.evaluate("""() => {
            sample();
            return {phases:states[guide.stepId()], result:guide.card.querySelector('.vg-status-text').textContent};
        }"""))
        if not record.get('phases'):
            failures.append('no text '+step)
        if not record['result'] or record['result'].startswith(('Done', '완료 ·')) or record['result'] == '완료':
            failures.append('missing result '+step)
        rows.append(record)
        (destination/'lessons.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1))
        page.locator('[data-vg=next]').click()
        page.wait_for_function("id=>guide.state==='dialog'||guide.stepId()!==id",arg=step)
    page.wait_for_function("guide.state==='dialog'")
    print(page.evaluate('[guide.finishReason,guide.completedNow.size]'),failures)
    assert len(rows)==len({r['id'] for r in rows})==page.evaluate("guide.completedNow.size")
    assert not failures,failures


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lang',choices=['ko','en'])
    parser.add_argument('--out',type=Path,default=ROOT/'docs/assets/tutorial')
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        os.environ['V_ASE_CONFIG_DIR']=tmp
        pages=tutorial_page.__wrapped__(None)
        try:capture(next(pages),args.lang,args.out/args.lang)
        finally:pages.close()

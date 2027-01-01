/* v_ase tutorial content. Step identifiers are stable: progress is stored by
 * "<lesson>.<step>" so later releases can add steps without replaying old ones.
 * Never rename an identifier; add new ones instead.
 *
 * Principles
 * - The user may try anything at any time. A step's setup() only fills in
 *   what is missing when arriving with Next ("forward"); a jump, a new
 *   category or Back establishes the full state.
 * - When the user's state differs from what a step expects, `needs` explains
 *   it and offers a one-click fix; nothing is reset silently.
 * - `done` reads the editor's real state, so a step completes the moment the
 *   user does the action, however they did it.
 * - Text is bilingual: L(English, 한국어). UI names go through ui()/tr(), so
 *   they match the interface language exactly.
 */
import { mouseSvg, L } from './engine.js?v=0.6.9-11';

const SAMPLES = {
    ferrocene: 'ferrocene.traj',
    cu2o: 'Cu2O_on_Cu111.traj',
    slab: 'Cu111_slab.traj',
    clean: 'Cu111_4AL.traj',
    contraction: 'C60_contraction.traj',
    glass: 'CuZr_glass.traj',
    cdd: 'CO_Cu.traj',
    locpot: 'LOCPOT',
};
const MOVIE = Array.from({ length: 8 }, (_, i) => `C60_relax_${String(i + 1).padStart(2, '0')}.xyz`);
const EXPLORER_FILES = [
    { name: 'Cu2O_on_Cu111.traj', type: 'ASE trajectory', size: 13569 },
    { name: 'ferrocene.traj', type: 'ASE trajectory', size: 1015 },
    ...MOVIE.map(name => ({ name, type: 'Extended XYZ', size: 3563 })),
];

/* ---------- helpers ---------- */
/** A UI label exactly as the interface shows it in the current language. */
const tr = text => { try { return window.v_aseI18n?.translate?.(text) ?? text; } catch { return text; } };
const ui = text => `<span class="vg-ui">${tr(text)}</span>`;
/** Korean particle (을/를, 이/가, 은/는, 과/와, 으로/로) that fits the end of a word. */
const pk = (word, particle) => {
    const w = String(word ?? '').replace(/<[^>]+>/g, '').trim();
    const ch = w.slice(-1), code = ch.charCodeAt(0);
    let has, rieul = false;
    if (code >= 0xAC00 && code <= 0xD7A3) { const b = (code - 0xAC00) % 28; has = b !== 0; rieul = b === 8; }
    else { const c = ch.toLowerCase(); has = 'lmnrgkpbt'.includes(c) || /[013678]/.test(c); rieul = c === 'l'; }
    if (particle === '으로' || particle === '로') return has && !rieul ? '으로' : '로';
    const pairs = { 을: ['을', '를'], 를: ['을', '를'], 이: ['이', '가'], 가: ['이', '가'], 은: ['은', '는'], 는: ['은', '는'], 과: ['과', '와'], 와: ['과', '와'] };
    const [a, b] = pairs[particle] || [particle, particle];
    return has ? a : b;
};
// The interface and the guide have separate language preferences. Resolve
// control names on each render so the visible labels always match the app.
const controlName = (path, particle = '') => {
    const label = path.split(' → ').map(tr).join(' → ');
    return `<b>${label}</b>${particle ? pk(label,particle) : ''}`;
};
const kbd = text => text.split(' ').map(part => part.split('+').map(k => `<kbd>${k}</kbd>`).join('+')).join(' ');
const sc = (ctx, key, shift = false) => kbd(`${ctx.platform.mac ? '⌘' : 'Ctrl'}+${shift ? 'Shift+' : ''}${key}`);
const ko = ctx => ctx.lang === 'ko';
const camSig = app => {
    const r = app?.renderer;
    if (!r?.camera) return '';
    const p = r.camera.position, q = r.camera.quaternion, t = r.controls?.target;
    return [p.x, p.y, p.z, q.x, q.y, q.z, q.w, t?.x, t?.y, t?.z, r.camera.zoom].map(v => Number(v || 0).toFixed(3)).join(',');
};
const camParts = app => {
    const r = app?.renderer;
    if (!r?.camera) return null;
    const p = r.camera.position, t = r.controls?.target || { x: 0, y: 0, z: 0 };
    return { q: r.camera.quaternion.clone(), target: [t.x, t.y, t.z], dist: Math.hypot(p.x - t.x, p.y - t.y, p.z - t.z), zoom: r.camera.zoom };
};
const substrate = app => {
    const tags = app?.state?.atoms?.tags || [];
    return tags.map((tag, i) => (tag === 3 || tag === 4 ? i : -1)).filter(i => i >= 0);
};
// Keep the original ring membership when the exercise moves or tilts it.
const sampleRings = new WeakMap();
function ferroceneRing(app) {
    const atoms = app?.state?.atoms;
    const fe = ironIndex(app);
    if (fe < 0) return [];
    if (!sampleRings.has(app)) {
        const z = atoms.positions[fe][2];
        const ring = atoms.positions.flatMap((position, i) => position[2] > z + 0.5 ? [i] : []);
        if (ring.length === 10) sampleRings.set(app, ring);
    }
    return sampleRings.get(app) || [];
}
const ironIndex = app => app?.state?.atoms?.chemical_symbols?.indexOf('Fe') ?? -1;
function ringSelected(ctx, includeIron = false) {
    const selected = new Set(ctx.selected());
    const ring = ferroceneRing(ctx.app);
    return ring.length === 10 && selected.size === ring.length + Number(includeIron)
        && ring.every(i => selected.has(i)) && (!includeIron || selected.has(ironIndex(ctx.app)));
}
const ringThenIron = ctx => {
    const app = ctx.app, fe = ironIndex(app), selected = ctx.selected();
    return ringSelected(ctx, true) && app.activeRotationPivotIndex(selected) === fe;
};
const ferroceneReady = ctx => ctx.visible('#open-file-confirm')
    && ctx.$('#open-file-name')?.textContent.includes(SAMPLES.ferrocene);
const hasFerrocene = app => ironIndex(app) >= 0 && app.state.atoms.positions.length === 21;
const hasMovie = app => app?.timelineFrameCount?.() === MOVIE.length
    && app.state.atoms.chemical_symbols.length === 60
    && app.state.atoms.chemical_symbols.every(symbol => symbol === 'C');
const tabApp = (ctx, id) => ctx.ws.tabs.get(id)?.pane?.contentWindow?.__ASE_APP__;
const ferroceneTab = ctx => ctx.ws.tabs.get(ctx.lmem.ferroceneTab)?.tab;
const movieReady = ctx => hasMovie(tabApp(ctx, ctx.lmem.movieTab)) && !!ferroceneTab(ctx);
const movieActive = ctx => ctx.ws.activeSessionId === ctx.lmem.movieTab && hasMovie(ctx.app);
const trajectoryOption = 'input[name="open-batch-mode"][value="trajectory"]';

// Keep real documents opened by the exercise, including their view and
// current frame. A direct jump/resume may need to supply one or both.
async function useFerrocene(ctx) {
    if (hasFerrocene(tabApp(ctx, ctx.lmem.ferroceneTab))) {
        ctx.ws.activateDocument(ctx.lmem.ferroceneTab);
    } else if (!hasFerrocene(ctx.app)) {
        await ctx.sample(SAMPLES.ferrocene, { mode: 'view' });
    }
    ctx.lmem.ferroceneTab = ctx.ws.activeSessionId;
}

async function useMovie(ctx) {
    ctx.closeModal();
    if (!hasFerrocene(tabApp(ctx, ctx.lmem.ferroceneTab))) await useFerrocene(ctx);
    if (hasMovie(tabApp(ctx, ctx.lmem.movieTab))) {
        ctx.ws.activateDocument(ctx.lmem.movieTab);
    } else {
        const { importFileBatch } = await import('../file_open_batch.js?v=0.6.9&ui=20261111.2');
        const entries = await Promise.all(MOVIE.map(async name => ({ file: await ctx.fetchSample(name) })));
        const app = await ctx.ready();
        const [id] = await importFileBatch(ctx.ws, app, entries, 'trajectory');
        ctx.lmem.movieTab = id;
    }
    const app = await ctx.ready();
    app.stopPlayback();
}

function moviePhase(ctx) {
    if (movieReady(ctx)) return 'opened';
    if (ctx.visible('#open-batch-confirm')) return ctx.$(trajectoryOption)?.checked ? 'confirm' : 'choose';
    return ctx.engine.explorer?.pending ? 'opening' : 'drag';
}

function movieTarget(ctx) {
    switch (moviePhase(ctx)) {
        case 'opened': {
            const tabs = document.querySelector('#document-tabs').getBoundingClientRect();
            const add = document.querySelector('#new-document').getBoundingClientRect();
            return { rect: { x: tabs.left, y: tabs.top, w: add.right - tabs.left, h: tabs.height } };
        }
        case 'choose': return ctx.$(trajectoryOption)?.closest('label');
        case 'confirm': return '#open-batch-confirm';
        case 'opening': return '#open-batch-progress';
    }
    const first = ctx.engine.explorer?.rowRect(MOVIE[0]);
    const last = ctx.engine.explorer?.rowRect(MOVIE[MOVIE.length - 1]);
    return first && last ? { rect: { ...first, h: last.y + last.h - first.y } } : null;
}

async function startMovieDrop(ctx) {
    ctx.closeModal();
    if (hasMovie(tabApp(ctx, ctx.lmem.movieTab))) return useMovie(ctx);
    await useFerrocene(ctx);
    const mem = ctx.mem;
    ctx.explorer({
        files: EXPLORER_FILES,
        accept(names) {
            if (names.length !== MOVIE.length || !MOVIE.every(name => names.includes(name))) {
                ctx.toast(L('Drag only the eight C60 files, from 01 to 08.', 'C60 파일 01부터 08까지 8개만 끌어 놓으세요.'));
                return false;
            }
            mem.previousCount = ctx.app?.timelineFrameCount();
            mem.beforeDrop = new Set(ctx.ws.tabs.keys());
            mem.retry = false;
            mem.appended = false;
            return true;
        },
        async onSettled() {
            const added = [...ctx.ws.tabs.keys()].filter(id => !mem.beforeDrop.has(id));
            if (added.length === 1 && ctx.ws.activeSessionId === added[0]) {
                const app = await ctx.ready();
                if (mem !== ctx.mem) return;
                if (hasMovie(app)) {
                    ctx.lmem.movieTab = added[0];
                    ctx.closeExplorer();
                    return;
                }
            }
            // Cancellation or a different destination. Leave any independently
            // opened documents intact and keep the eight files selected.
            mem.appended = !added.length && ctx.app?.timelineFrameCount() > (mem.previousCount || 1);
            mem.retry = added.length > 0;
            if (ferroceneTab(ctx)) ctx.ws.activateDocument(ctx.lmem.ferroceneTab);
        },
    });
}

async function demonstrateMovie(ctx) {
    if (!movieReady(ctx)) {
        const explorer = ctx.engine.explorer;
        if (explorer && !explorer.pending) await ctx.dragFiles(MOVIE);
        const finished = () => !explorer?.pending || movieReady(ctx);
        await ctx.until(() => ctx.visible('#open-batch-confirm') || finished());
        if (!finished() && !ctx.$(trajectoryOption)?.checked) await ctx.click(ctx.$(trajectoryOption).closest('label'));
        if (!finished() && ctx.$(trajectoryOption)?.checked) await ctx.click('#open-batch-confirm');
        await ctx.until(finished,15000);
    }
    if (movieActive(ctx) && movieReady(ctx)) {
        await ctx.sleep(950);
        await ctx.click(ferroceneTab(ctx).querySelector('.document-select'));
    }
}

// Compare the server-confirmed coordinates, including all ten ring atoms.
// Polling the preview can miss fast key sequences or accept a cancelled move.
function ringTransformed(ctx, mode, pivotMode) {
    const edit = ctx.mem.transform;
    if (edit?.mode !== mode) return false;
    const ring = ferroceneRing(ctx.app);
    const before = edit.before, after = ctx.app.state.atoms.positions;
    if (!before || ring.length !== 10 || before.length !== after.length) return false;
    const close = (a, b) => Math.abs(a - b) < 1e-5;
    const same = (u, v) => u.every((n, j) => close(n, v[j]));
    if (!before.every((row, i) => ring.includes(i) || same(row, after[i]))) return false;
    if (!ring.some(i => !same(before[i], after[i]))) return false;
    if (mode === 'MOVE') {
        const delta = after[ring[0]].map((n, j) => n - before[ring[0]][j]);
        return ring.every(i => same(after[i], before[i].map((n, j) => n + delta[j])));
    }
    if (edit.pivot !== pivotMode) return false;
    const center = rows => [0, 1, 2].map(j => ring.reduce((sum, i) => sum + rows[i][j], 0) / ring.length);
    const pivot = pivotMode === 'active' ? before[ironIndex(ctx.app)] : center(before);
    const distance = (u, v) => Math.hypot(...u.map((n, j) => n - v[j]));
    if (mode === 'SCALE') {
        const sample = ring.find(i => distance(before[i], pivot) > 1e-5);
        if (sample == null) return false;
        const factor = distance(after[sample], pivot) / distance(before[sample], pivot);
        return factor > 0 && ring.every(i => same(after[i], before[i].map((n, j) =>
            pivot[j] + factor * (n - pivot[j]))));
    }
    // A rigid turn preserves every pair distance and every distance to
    // the chosen pivot, independent of the camera, axis or angle.
    return (pivotMode === 'active' || same(center(after), pivot)) && ring.every(i =>
        close(distance(before[i], pivot), distance(after[i], pivot)) &&
        ring.every(j => close(distance(before[i], before[j]), distance(after[i], after[j]))));
}
const RING_CENTROID_NEED = {
    ok: ctx => ringSelected(ctx) && ctx.app.state.display.rotatePivot === 'selection',
    text: L('Use the top ring and its centroid.', '위쪽 고리와 선택 중심 피벗을 사용하세요.'),
    fix: ctx => { ctx.select(ferroceneRing(ctx.app)); ctx.setValue('#rotate-pivot', 'selection'); },
};
const ENDPOINTS = ['Cu_hop_01_start.traj', 'Cu_hop_02_end.traj'];
const bandLoaded = ctx => ctx.app?.loadedFrameCount() === 2 && ctx.app.state.atoms?.positions?.length === 28
    && ctx.app.sessionId === ctx.lmem.band;
async function ensureBand(ctx,withImages) {
    ctx.closeModal();
    await ctx.app.stopPlayback();
    if (!bandLoaded(ctx)) {
        if (withImages && ctx.app?.sessionId === ctx.lmem.band
            && ctx.app.state.atoms.metadata.interpolated_frames?.length === ctx.app.loadedFrameCount()-2) return;
        await ctx.sample(ENDPOINTS[0],{mode:'edit',files:ENDPOINTS,fresh:true});
        ctx.lmem.band = ctx.app.sessionId;
    }
    await ctx.mode('edit');
    if (ctx.lmem.focusedBand !== ctx.app.sessionId) {
        // The hopping atom moves along x. View the surface edge-on and use
        // a visual override so all 28 atomic numbers stay unchanged.
        const atoms=ctx.app.state.atoms.positions;
        const adatom=atoms.reduce((top,p,i)=>p[2]>atoms[top][2]?i:top,0);
        await ctx.apply({operation:{name:'style-atoms',indices:[adatom],color:'#0bada1'}});
        await ctx.apply({camera:{axis:'-Y',fit:'structure'}});
        ctx.lmem.focusedBand=ctx.app.sessionId;
    }
    if (withImages) {
        const data = await ctx.app.api.jsonPost('/api/trajectory/interpolate/{session_id}',{start:0,end:1,images:5,mic:false});
        ctx.app.setAtomsData(data);
    }
}
const loopIcon = '<svg class="vg-loop-symbol" viewBox="0 0 24 24" role="img" aria-label="Repeat"><path d="M17 2l3 3-3 3M4 11V9a4 4 0 0 1 4-4h12M7 22l-3-3 3-3M20 13v2a4 4 0 0 1-4 4H4"/></svg>';
async function transformDemo(ctx, key, active = false) {
    if (ctx.app.transform.mode !== 'IDLE') ctx.app.cancelTransform();
    if (ctx.app.stickyAtomTool) await ctx.click('#tool-select');
    if (active && !ringThenIron(ctx)) await ctx.select([...ferroceneRing(ctx.app), ironIndex(ctx.app)]);
    if (!active && !ringSelected(ctx)) await ctx.select(ferroceneRing(ctx.app));
    await ctx.tryTransform(ringTarget, key);
}
const labelOf = (app, i) => app?.state?.atoms?.symbols?.[i];
const elementOf = (app, i) => app?.state?.atoms?.chemical_symbols?.[i];
const lightingCardOpen = ctx => { const c = ctx.$('#lighting-card'); return Boolean(c && !c.classList.contains('hidden')); };
const lightingMode = ctx => ctx.app?.state?.display?.lightingMode;
const lightingName = ctx => {
    const select = ctx.$('#lighting-mode');
    const option = [...(select?.options || [])].find(o => o.value === lightingMode(ctx));
    return option?.textContent?.trim() || lightingMode(ctx) || '';
};
const overlayCount = ctx => { try { return ctx.app?.structureOverlays?.()?.length || 0; } catch { return 0; } };

const MOUSE_TEXT = {
    en: ['Click to select · Drag to box-select', 'Middle-drag to rotate', 'Scroll · zoom', 'Right-drag to pan'],
    ko: ['왼쪽 클릭 · 원자 선택 (드래그 = 영역 선택)', '휠 버튼 드래그 · 회전', '스크롤 · 확대/축소', '오른쪽 드래그 또는 Shift + 휠 드래그 · 이동'],
};
const withMouse = (ctx, on, extra = '') => {
    const t = MOUSE_TEXT[ctx.lang] || MOUSE_TEXT.en;
    const row = (flag, text) => `<li class="${flag ? 'vg-on' : 'vg-off'}"><i style="background:${flag ? '#3d7bff' : '#c3c8d0'}"></i>${text}</li>`;
    return `<div class="vg-mouse">${mouseSvg(on)}<ul>${row(on.left, t[0])}${row(on.wheel, t[1])}${row(on.scroll, t[2])}${row(on.right, t[3])}</ul></div>${extra}`;
};

const lightPhase = ctx => lightingMode(ctx) === 'studio-shadow' && ctx.app?.state.display.sunGizmo ? 'ready'
    : !lightingCardOpen(ctx) ? 'open' : lightingMode(ctx) === 'studio-shadow' ? 'handles' : 'renderer';
const lightPose = ctx => [...ctx.app.state.display.sunPosition, ...ctx.app.state.display.sunTarget];
function sunTarget(ctx) {
    const renderer = ctx.app.renderer;
    const obj = renderer.sunGizmoGroup.userData.targetHandle;
    const pt = renderer.projectWorldToClient(obj.getWorldPosition(obj.position.clone()));
    const frame = ctx.frame.getBoundingClientRect();
    return {rect: { x: frame.x + pt.x - 16, y: frame.y + pt.y - 16, w:32, h:32 }};
}
async function setLighting(ctx, mode) {
    const app = await ctx.ready();
    if (app.state.display.lightingMode !== mode) await ctx.apply({ display: { lightingMode: mode } });
}
const overlayAtomEye = '#workspace-scene-list [data-scene-id^="structure:"][data-scene-id$=":showAtoms"] .scene-visibility';
const oxygenSelect = '#appearance-table-body .label-select-checkbox[data-atom-label="O"]';
const editSwitch = '#runtime-mode-switch [data-runtime-mode="edit"]';
const editing = ctx => ctx.app?.state?.vizOnly === false && !ctx.app.state.modeSwitchInFlight;
async function enableEditing(ctx) {
    if (!ctx.app.state.modeSwitchInFlight && !editing(ctx)) await ctx.click(editSwitch);
    await ctx.until(() => editing(ctx),15000);
}
const profileOpen = ctx => ctx.app?.state?.display?.volumetricProfile?.plot?.open === true;
const profileGraph = ctx => ctx.app?.densityGraph?.current;
const profilePhase = ctx => !profileOpen(ctx) ? 'open'
    : ctx.app.state.display.volumetricProfile.plot.axis !== 2 ? 'axis'
    : profileGraph(ctx)?.profileView?.profile?.axis === 2 ? 'probe' : 'loading';
const plotArea = '#density-graph-plot .nsewdrag';
function makeProfileRoom(ctx) {
    // On smaller screens the dock otherwise floats in front of the slab.
    if (ctx.frame?.clientWidth < 1080 && !document.body.classList.contains('workspace-nav-collapsed')) {
        ctx.ws.setNavigatorCollapsed(true, false);
        const pref = ctx.ws.navigatorPreference;
        ctx.mem.restoreNav = () => {
            if (ctx.ws.navigatorPreference === pref) ctx.ws.setNavigatorCollapsed(false, false);
        };
    }
}
const ringTarget = { atoms: ctx => ferroceneRing(ctx.app), pad: 23 };
const ironTarget = { atoms: ctx => [ironIndex(ctx.app)], pad: 8 };
const pivotPhase = ctx => {
    if (ctx.app?.state?.display?.rotatePivot !== 'active') return 'pivot';
    if (ringThenIron(ctx)) return 'rotate';
    return ringSelected(ctx) ? 'iron' : 'ring';
};
const fresh = ctx => ctx.direction !== 'forward';
async function cu2oBase(ctx, { mode = 'view' } = {}) {
    const app = await ctx.sample(SAMPLES.cu2o, { mode });
    ctx.closeModal();
    return app;
}
/** The same structure as cu2oBase, already styled the way the Appearance lesson ends. */
async function cu2oStyled(ctx, { mode = 'view' } = {}) {
    const app = await ctx.sample('cu2o-styled', {
        files: [SAMPLES.cu2o], mode,
        prepare: async c => {
            const sub = substrate(c.app);
            await c.apply({ operation: { name: 'set-visual-label', indices: sub, label: 'Cu_sub' } });
            await c.apply({ display: { lightingMode: 'studio-shadow' } }).catch(() => {});
            await sideView(c);
        },
    });
    ctx.closeModal();
    return app;
}
/** The pose the X key restores: looking along +X, a side view of a slab. */
async function sideView(ctx) {
    await ctx.apply({ camera: { axis: '+X', fit: 'structure' } }).catch(() => {});
}
const SIDE_NEED = {
    ok: ctx => ctx.sideView(),
    text: L(ctx => `The view is rotated. Selecting layers is easiest from the side: move the mouse over the viewport and press ${kbd('X')}.`,
        ctx => `뷰가 회전되어 있습니다. 층을 선택할 때는 옆에서 보는 것이 가장 쉽습니다. 마우스를 뷰포트 위에 두고 ${kbd('X')}를 누르세요.`),
    fixLabel: L('Side view', '옆에서 보기'),
    fix: ctx => sideView(ctx),
};
const SUN_NEED = {
    ok: ctx => ['studio', 'studio-shadow'].includes(lightingMode(ctx)),
    text: L(ctx => `This step moves the sun, which needs a sun renderer. The renderer is now <b>${lightingName(ctx)}</b>.`,
        ctx => `이 단계에서는 태양광을 움직이므로 태양광 렌더러가 필요합니다. 현재 렌더러는 <b>${lightingName(ctx)}</b>입니다.`),
    fixLabel: L(() => `Use ${tr('Sun + Soft Shadow')}`, () => `${tr('Sun + Soft Shadow')} 사용`),
    fix: ctx => setLighting(ctx, 'studio-shadow'),
};

const EDIT_NEED = {
    ok: ctx => ctx.app?.state?.vizOnly === false,
    text: L(() => `This step needs ${ui('Edit structure')} mode.`, () => `이 단계는 ${ui('Edit structure')} 모드가 필요합니다.`),
    fixLabel: L(() => tr('Edit structure'), () => tr('Edit structure')),
    fix: ctx => ctx.mode('edit'),
};
const routeNeed = (route, name) => ({
    ok: ctx => ctx.routeIs(route),
    text: L(() => `The ${name.en} panel is not open in the right sidebar.`, () => `오른쪽 사이드바에 ${name.ko} 패널이 열려 있지 않습니다.`),
    fixLabel: L('Open it', '열기'),
    fix: ctx => ctx.route(route),
});
/** The atoms the appearance steps style: the user's own selection when there is one. */
function styleGroup(ctx) {
    const app = ctx.app;
    const sel = ctx.selected();
    if (sel.length) return sel;
    return ctx.lmem.group?.length ? ctx.lmem.group : substrate(app);
}
const densityFiles = [
    ['CHGCAR.total','CO on Cu','1_total'], ['CHGCAR.slab','Cu slab','2_slab'], ['CHGCAR.CO','CO molecule','3_CO']
];
const densityField = (ctx,i) => ctx.app.volumetricDatasets().find(d => d.id === ctx.lmem.fields?.[i] && d.quantity === 'charge_density');
const densityReady = (ctx,i) => densityField(ctx,i)?.name === densityFiles[i][1];
const differenceField = ctx => ctx.app.volumetricDatasets().find(field => {
    const {sources,coefficients} = field.metadata || {};
    return field.quantity === 'charge_density_difference' && sources?.length === 3 &&
        sources.every((id,i) => id === ctx.lmem.fields?.[i] && coefficients[i] === (i ? -1 : 1));
});
const differenceReady = ctx => Boolean(differenceField(ctx));
// The axis preset initially bisects the cell. CO is at fractional x = 5/8.
const carbonOffset = ctx => {
    const atoms = ctx.app.state.atoms;
    return atoms.positions[atoms.chemical_symbols.indexOf('C')]?.[0];
};
const is100 = plane => plane?.hkl?.join(',') === '1,0,0';
const adsorbate = ctx => ['C','O'].map(symbol => ctx.app.state.atoms.chemical_symbols.indexOf(symbol));
const adsorbateSelected = ctx => ctx.selected().slice().sort((a,b) => a-b).join() === adsorbate(ctx).sort((a,b) => a-b).join();
const atCarbon = (ctx, offset) => Math.abs(offset - carbonOffset(ctx)) < 0.0005;
function throughCO(ctx) {
    const plane = ctx.app.densityGraph.selectedPlane();
    const header = plane && ctx.app.state.volumetricPlanePayloads.get(plane.id)?.header;
    return is100(plane) && atCarbon(ctx, plane.offsetAngstrom)
        && is100(header) && atCarbon(ctx, header.offset_angstrom)
        && header.dataset_id === differenceField(ctx)?.id
        && profileGraph(ctx)?.id === plane.id && Boolean(profileGraph(ctx).lastExport?.grid);
}
const signReady = ctx => {
    const rows = ctx.app.fieldCombinationRows().filter(r => r.operation !== 'exclude');
    return rows.length === 3 && rows.every((row,i) => row.id === ctx.lmem.fields?.[i] &&
        row.operation === (i ? 'subtract' : 'add') && Number(row.scale) === 1);
};

async function loadDensity(ctx,index,interactive) {
    const [fileName,name] = densityFiles[index];
    const app = ctx.app, memory = ctx.lmem, token = ctx.engine.seq;
    const sample = await ctx.fetchSample(fileName);
    const file = new File([sample], 'CHGCAR', {type:sample.type});
    if (ctx.engine.seq !== token) return;
    const known = new Set(app.volumetricDatasets().map(d => d.id));
    const loaded = await app.addVolumetricFile(file,interactive ? null : {
        format:'chgcar', precision:'float64', options:{name}
    });
    if (!loaded) return;
    const field = app.volumetricDatasets().find(d => !known.has(d.id));
    if (field) memory.fields[index] = field.id;
}

async function densitySetup(ctx,count) {
    const app = await ctx.sample(SAMPLES.cdd, {mode:'view'});
    if (ctx.lmem.session !== app.sessionId) {
        ctx.lmem.fields = [];
        ctx.lmem.session = app.sessionId;
    }
    ctx.route('isosurfaces');
    // Direct entry to a later exercise reconstructs only its prerequisites.
    for (let i=0; i<count; i++) if (!densityField(ctx,i)) {
        ctx.engine.setStatus(ko(ctx)
            ? `예제 전하 밀도 읽는 중 · ${i+1}/${count} · ${densityFiles[i][2]}/CHGCAR`
            : `Loading example density · ${i+1}/${count} · ${densityFiles[i][2]}/CHGCAR`, 'busy');
        await loadDensity(ctx,i,false);
    }
}

const nextDensity = ctx => densityFiles.findIndex((_,i)=>!densityReady(ctx,i));
function densityChecklist() {
    const steps = densityFiles.map((_,i)=>densityImportStep(i));
    const active = ctx => steps[nextDensity(ctx)];
    return {
        id:'intro', title:L('Import three CHGCAR files','CHGCAR 파일 세 개 불러오기'),
        setup:steps[0].setup, leave:ctx=>ctx.mem.cleanup?.(), allow:steps[0].allow,
        phase:ctx=>[nextDensity(ctx),active(ctx)?.phase(ctx),!!ctx.mem.pending].join(),
        body:ctx=>{
            const index=nextDensity(ctx);
            const list=densityFiles.map(([,label,folder],i)=>{
                const done=densityReady(ctx,i);
                return `<li ${done?'data-complete':index===i?'aria-current="step"':''}><b>${done?'✓':i+1}</b><span>${folder}/CHGCAR → ${label}</span></li>`;
            }).join('');
            return `<ol class="vg-checklist">${list}</ol>` + (ctx.mem.pending && !ctx.visible('#volume-import[open]') ? '' : ctx.engine.val(active(ctx)?.body(ctx)) || '');
        },
        target:ctx=>ctx.mem.pending&&!ctx.visible('#volume-import[open]') ? null : active(ctx)?.target(ctx), also:ctx=>active(ctx)?.also(ctx)||[],
        done:ctx=>nextDensity(ctx)<0,
        doneText: L('Check the three names before assigning signs. All three files are called CHGCAR.', '세 파일의 이름이 모두 CHGCAR입니다. 부호를 정하기 전에 각 폴더에서 불러온 데이터의 이름을 확인하세요.'),
        showMe:async ctx=>{
            for (let i=0;i<steps.length;i++) {
                if (densityReady(ctx,i)) continue;
                await steps[i].showMe(ctx);
                await ctx.until(()=>densityReady(ctx,i),30000);
            }
        },
    };
}
function densityImportStep(index) {
    const [,name,folder] = densityFiles[index];
    const file = folder+'/CHGCAR';
    const pickerTarget = ctx => {
        const picker=ctx.engine.explorer;
        if (!picker) return null;
        if (picker.folder && picker.folder!==folder) return '[data-pick=back]';
        const wanted=picker.folder ? 'CHGCAR' : folder;
        return picker.selectedName===wanted ? '[data-pick=open]' : `[data-name="${wanted}"]`;
    };
    const missingName = ctx => densityField(ctx,index) && !densityReady(ctx,index);
    return {
        phase:ctx=>pickerTarget(ctx) || (ctx.visible('#volume-import[open]')?'name':missingName(ctx)?'rename':'browse'),
        body: ctx=>{
            if (missingName(ctx)) return L(`<p>Set the dataset name to <b>${name}</b>.</p>`,`<p>데이터 이름을 <b>${name}</b>로 바꾸세요.</p>`);
            if (ctx.visible('#volume-import[open]')) return L(
                () => `<p>Enter <b>${name}</b> under ${ui('Name')}. Select VASP · CHGCAR and FP64, then click ${ui('Import')}.</p>`,
                () => `<p>${ui('Name')}에 <b>${name}</b>를 입력하고 VASP · CHGCAR와 FP64를 선택한 뒤 ${controlName('Import','를')} 누르세요.</p>`);
            const picker=ctx.engine.explorer;
            if (picker?.folder && picker.folder!==folder) return L(
                `<p>Use <b>← Up</b> to go back. Open <b>${file}</b> for this step.</p>`,
                `<p><b>← 상위 폴더</b>로 돌아가 <b>${file}</b>를 여세요.</p>`);
            if (picker) {
                const wanted=picker.folder ? 'CHGCAR' : folder;
                return L(`<p>Double-click <b>${wanted}</b> or select it and click <b>Open</b>.</p>`,
                    `<p><b>${wanted}</b> 항목을 두 번 클릭하거나, 선택 후 <b>열기</b>를 누르세요.</p>`);
            }
            return L(
                () => `<p>Click ${ui('Import volumetric data…')}. Look for <b>${file}</b> in the sample folders.</p><p>All three files have the same name. The folder identifies the system.</p>`,
                () => `<p>오른쪽 ${controlName('Import volumetric data…','를')} 누르고 예제 폴더에서 <b>${file}</b>를 찾으세요.</p><p>세 파일의 이름이 모두 CHGCAR이므로 폴더 이름으로 구분합니다.</p>`);
        },
        target: ctx => pickerTarget(ctx) ? {top:'.vgx-picker '+pickerTarget(ctx)} :
            ctx.visible('#volume-import[open]') ? '#import-name' : missingName(ctx) ? '#volume-name' : '#btn-volume-add',
        also: ctx => ctx.visible('#volume-import[open]') ? ['#import-format','#volume-import-precision','#volume-import [type=submit]'] : [],
        allow:['#volume-import','#inspector-pane'],
        setup: async ctx => {
            await densitySetup(ctx,0);
            const mem = ctx.mem, button = ctx.$('#btn-volume-add');
            mem.begin = index => {
                if (mem.pending || densityField(ctx,index)) return;
                ctx.engine.setStatus(ctx.lang === 'ko' ? '격자를 읽는 중…' : 'Reading grid…','busy');
                mem.pending = loadDensity(ctx,index,true).catch(e => {
                    if (mem === ctx.mem) ctx.engine.setStatus(String(e.message).replaceAll('<','&lt;'),'error');
                }).finally(() => {
                    mem.pending = null;
                    if (mem === ctx.mem && densityField(ctx,index) && !ctx.engine.stepDone) ctx.engine.setStatus('');
                    if (mem === ctx.mem && !ctx.engine.stepDone && !densityField(ctx,index))
                        ctx.engine.setStatus(ctx.lang === 'ko' ? '다시 불러올 수 있습니다.' : 'Choose Import to try again.');
                });
            };
            const close = () => { ctx.closeExplorer(); ctx.engine.kick(); };
            const start = event => {
                event.preventDefault();
                event.stopImmediatePropagation();
                const index = nextDensity(ctx);
                if (index < 0 || mem.pending || densityField(ctx,index) || ctx.engine.explorer) return;
                ctx.explorer({
                    folder:'CO on Cu',
                    files:densityFiles.map(([, ,dir])=>({name:dir,file:{name:'CHGCAR'}})),
                    picker:{expected:densityFiles[index][2],cancel:close,choose:()=>{close();mem.begin(index);}}
                });
                ctx.engine.kick();
            };
            const prompt = ctx.$('#volume-import');
            const checkImport = event => {
                const wrong = ctx.$('#import-format').value !== 'chgcar' ? '#import-format'
                    : ctx.$('#volume-import-precision').value !== 'float64' ? '#volume-import-precision' : null;
                if (!wrong) return;
                event.preventDefault();
                event.stopImmediatePropagation();
                ctx.$(wrong).focus();
                ctx.engine.setStatus(ctx.lang === 'ko' ? '이 예제에서는 VASP · CHGCAR와 FP64를 선택하세요.' : 'Choose VASP · CHGCAR and FP64 for this example.', 'error');
            };
            prompt.addEventListener('submit',checkImport,true);
            button.addEventListener('click',start,true);
            mem.cleanup = () => {
                ctx.closeExplorer();
                prompt.removeEventListener('submit',checkImport,true);
                button.removeEventListener('click',start,true);
                const dialog = ctx.$('#volume-import[open]');
                if (dialog) dialog.close('cancel');
            };
        },
        showMe: async ctx => {
            if (missingName(ctx)) { await ctx.setValue('#volume-name',name); return; }
            if (!ctx.visible('#volume-import[open]') && !ctx.engine.explorer && !ctx.mem.pending)
                await ctx.click('#btn-volume-add');
            for (let n=0; n<5 && ctx.engine.explorer; n++) {
                const picker=ctx.engine.explorer;
                await ctx.click(picker.el.querySelector(pickerTarget(ctx)));
            }
            await ctx.until(() => ctx.visible('#volume-import[open]'),25000);
            await ctx.setValue('#import-name',name);
            await ctx.setValue('#import-format','chgcar');
            await ctx.setValue('#volume-import-precision','float64');
            await ctx.sleep(750);
            await ctx.click('#volume-import [type=submit]');
            await ctx.mem.pending;
        }
    };
}
async function setSigns(ctx,animate) {
    for (const [i,row] of [...ctx.doc.querySelectorAll('#volume-difference-terms .volume-difference-term')].entries()) {
        const operation = i>2 ? 'exclude' : i ? 'subtract' : 'add';
        const select = row.querySelector('select');
        if (select.value !== operation) await ctx.setValue(select,operation);
        else if (animate && i<3) await ctx.point(select, i ? '−' : '+', false);
        if (i<3 && Number(row.querySelector('input').value) !== 1) await ctx.setValue(row.querySelector('input'),'1');
        if (animate) await ctx.sleep(360);
    }
}
async function openCombine(ctx) {
    await densitySetup(ctx,3);
    ctx.click('#volume-tool-tab-difference');
    await ctx.until(() => ctx.visible('#volume-difference-terms'));
}
/** Records the current snapped pose for the view-keys step. */
const lessonsPoll = ctx => { const now = viewLabels(ctx).join(); if (now && now !== ctx.mem.start) ctx.mem.seen?.add(now); };
/** Axis-aligned view directions, Cartesian and along the cell vectors. */
function routeButton(ctx,route) {
    return ctx.visible('#inspector-tool-menu') ? `#inspector-tool-menu [data-editor-route="${route}"]` : '#inspector-tool-trigger';
}
async function demonstrateRoute(ctx,route) {
    if (ctx.routeIs(route)) return;
    if (!ctx.visible('#inspector-tool-menu')) await ctx.click('#inspector-tool-trigger');
    await ctx.click(routeButton(ctx,route));
}
function viewLabels(ctx) {
    const d = ctx.viewDir();
    if (!d) return [];
    const out = [];
    const axes = { X: [1, 0, 0], Y: [0, 1, 0], Z: [0, 0, 1] };
    const cell = ctx.app?.state?.atoms?.cell || [];
    ['a', 'b', 'c'].forEach((name, i) => {
        const v = cell[i];
        const n = v && Math.hypot(...v);
        if (n > 1e-6) axes[name] = v.map(x => x / n);
    });
    for (const [name, v] of Object.entries(axes)) {
        const dot = -(d[0] * v[0] + d[1] * v[1] + d[2] * v[2]);
        if (dot > 0.995) out.push(`+${name}`);
        if (dot < -0.995) out.push(`-${name}`);
    }
    return out;
}

/* ======================================================================== */
// Tutorial actions go through the same controls as the main window. Jumping
// into a later exercise reconstructs its prerequisites in a disposable tab.
const addition = ctx => ctx.app?.addAtomsUI?.active;
const batch = ctx => ctx.visible('#add-atoms-pane-batch');
const regionOf = (ctx, role) => ctx.app?.addAtomsRegions()?.find(r=>r.role === role);
const entry = key => '#add-atoms-entries .add-atoms-entry-' + key;
const inserted = ctx => addition(ctx)?.new_count > 0;
const oxygenReady = ctx => inserted(ctx) && addition(ctx).last_content_kind==='atoms'
    && ctx.app.state.atoms.chemical_symbols.slice(-addition(ctx).new_count).every(s=>s==='O');
const runDone = ctx => oxygenReady(ctx) && !addition(ctx).is_relaxing
    && ['relaxed','stopped','steps','converged'].includes(addition(ctx).status) && ctx.app.relaxFrameCount() > 1;
const contactPanel = '.relax-calculator-details';
function contactReady(ctx) {
    const app = ctx.app;
    const distance = Number(ctx.$('#calc-cutoff-distance')?.value);
    const pairs = app.uniqueLabelPairs().map(([a,b]) => app.state.repulsionPairRanges?.[app.repulsionPairKey(a,b)]);
    // Check the actual Apply result for the current labels, not a prescribed value.
    return distance > 0 && Number.isFinite(distance) && pairs.length > 0 &&
        pairs.every(p => p?.enabled && Math.abs(p.distance - Math.min(100, Math.max(.01, distance))) < 1e-6);
}
// Offer a local reset when an exploratory click changes the topology,
// ends a trial too soon or leaves a different input document open.
const restorePractice = (valid, text) => ({
    ok: ctx => ctx.engine.stepDone || valid(ctx),
    text, fixLabel:L('Restart step','이 단계 다시 시작'),
    fix:ctx=>ctx.engine.go(ctx.engine.li,ctx.engine.si,'restart'),
});
const insertPractice = {
    scrim:'light', keys:true,
    allow:['#inspector-pane','#inspector-tool-menu','#workbench-tabs','#create-atom-card','#trajectory-panel','#active-add-session-controls',{viewport:true}],

    needs:[restorePractice(ctx=>{
        const id = ctx.engine.stepId();
        const trial = addition(ctx);
        if (id==='create.cancel') return !!trial || ctx.app.state.atoms.chemical_symbols.every(s=>s==='Cu');
        if (id==='create.single') return ctx.app.state.atoms.positions.length===21
            || ctx.app.state.atoms.chemical_symbols.includes('He');
        if (id==='create.water') return !trial || (inserted(ctx) && trial.last_content_kind==='molecules');
        if (id==='create.build') return !ctx.app.state.atoms?.positions?.length
            || ctx.app.state.atoms.chemical_symbols.join('')==='CuCuCuCu';
        if (id.startsWith('displacement.')) return hasMovie(ctx.app);
        if (!id.startsWith('insertion.')) return true;
        if (id==='insertion.finish') return true;
        if (trial) return oxygenReady(ctx);
        return !['insertion.relax','insertion.review'].includes(id)
            && ctx.app.state.atoms.positions.length===144
            && !ctx.app.addAtomsRegions().some(r=>r.basis!=='fractional');
    }, L('The example has changed. Restart this step to restore its sample and settings.',
        '실습 조건이 달라졌습니다. 이 단계의 예제와 설정을 복원할 수 있습니다.'))],
};
async function chooseBatch(ctx) {
    if (!ctx.visible('#add-atoms-tab-batch')) await ctx.click('#tool-add');
    if (!batch(ctx)) await ctx.click('#add-atoms-tab-batch');
}
async function useValue(ctx, selector, value) {
    if (ctx.$(selector)?.value !== String(value)) await ctx.setValue(selector, String(value));
}
async function checkOption(ctx, selector, wanted = true) {
    if (ctx.$(selector)?.checked !== wanted) await ctx.click(selector);
}
function placementTarget(ctx) {
    if (!ctx.visible('#add-atoms-tab-batch')) return '#tool-add';
    if (!batch(ctx)) return '#add-atoms-tab-batch';
    if (!ctx.visible(entry('type'))) return '#add-atoms-content-atoms';
    if (ctx.$(entry('type')).value!=='O') return entry('type');
    if (!(Number(ctx.$(entry('count')).value)>0)) return entry('count');
    if (!ctx.$('#add-atoms-placement-random').classList.contains('active')) return '#add-atoms-placement-random';
    if (ctx.$('#add-atoms-region-basis').value!=='fractional') return '#add-atoms-region-basis';
    if (!ctx.$('#add-atoms-mic').checked) return '#add-atoms-mic';
    return null;
}
const optionsReady = ctx => !placementTarget(ctx);
function allowTarget(ctx) {
    const setup=placementTarget(ctx);
    if (setup) return setup;
    const region=regionOf(ctx,'allow');
    if (!region) return '#btn-add-atoms-allow-region';
    if (region.bounds[0]>0) return '#add-atoms-xmin';
    if (region.bounds[1]<1) return '#add-atoms-xmax';
    if (Math.abs(region.bounds[4]-.65)>1e-6) return '#add-atoms-zmin';
    return '#add-atoms-zmax';
}
const allowedReady = ctx => {
    const region = regionOf(ctx,'allow');
    return region?.basis==='fractional' && region.bounds[0]<=0 && region.bounds[1]>=1
        && Math.abs(region.bounds[4]-.65)<1e-6 && Math.abs(region.bounds[5]-.95)<1e-6;
};
async function oxygen(ctx) {
    await chooseBatch(ctx);
    if (!ctx.visible(entry('type'))) await ctx.click('#add-atoms-content-atoms');
    const configured = ctx.$(entry('type')).value === 'O' && Number(ctx.$(entry('count')).value) > 0;
    await useValue(ctx,entry('type'),'O');
    if (!configured) await useValue(ctx,entry('count'),100);
    if (!ctx.$('#add-atoms-placement-random').classList.contains('active')) await ctx.click('#add-atoms-placement-random');
    await useValue(ctx,'#add-atoms-region-basis','fractional');
    await checkOption(ctx,'#add-atoms-mic');
}
async function allowSlab(ctx) {
    if (!regionOf(ctx,'allow')) await ctx.click('#btn-add-atoms-allow-region');
    if (!allowedReady(ctx)) {
        await useValue(ctx,'#add-atoms-xmin','');
        await useValue(ctx,'#add-atoms-xmax','');
        await useValue(ctx,'#add-atoms-zmin',.65);
        await useValue(ctx,'#add-atoms-zmax',.95);
    }
}
const rejectedReady = ctx => regionOf(ctx,'reject')?.bounds[5]>=.95;
async function excludeCenter(ctx) {
    if (!regionOf(ctx,'reject')) await ctx.click('#btn-add-atoms-reject-region');
    if (!rejectedReady(ctx)) await useValue(ctx,'#add-atoms-zmax',.95);
}
async function stageOxygen(ctx) {
    if (oxygenReady(ctx)) return;
    await useValue(ctx,'#add-atoms-seed',2027);
    await checkOption(ctx,'#add-atoms-freeze-existing');
    await checkOption(ctx,'#add-atoms-constrain-domain');
    await ctx.click('#btn-add-atoms-scatter');
    await ctx.until(()=>oxygenReady(ctx));
}
async function setContact(ctx) {
    if (!ctx.$(contactPanel).open) await ctx.click(contactPanel+' summary');
    await useValue(ctx,'#calc-device','cpu');
    await useValue(ctx,'#calc-cutoff-mode','absolute');
    await useValue(ctx,'#calc-cutoff-distance',3);
    await ctx.click('#btn-repulsion-set-all');
}
async function runContact(ctx) {
    if (!addition(ctx)?.is_relaxing && !runDone(ctx)) {
        await useValue(ctx,'#relax-steps',150);
        await ctx.click('#btn-relax');
    }
    await ctx.until(()=>runDone(ctx),120000);
}
// Use two identical input frames so changes on the second timeline can only
// come from the small, real Repulsion run. No generated optimizer snapshots.
async function prepareTimelines(ctx) {
    const app=await ctx.sample('two-timelines',{mode:'edit',fresh:true,files:[SAMPLES.ferrocene,SAMPLES.ferrocene]});
    ctx.route('scientific-tools');
    await useValue(ctx,'#calc-device','cpu');
    await useValue(ctx,'#relax-steps',5);
    await useValue(ctx,'#calc-cutoff-distance',2.1);
    await ctx.click('#btn-repulsion-set-all');
    await ctx.until(()=>!app.state.calculatorApplyTimer);
    await app.calculatorConfigQueue;
    await ctx.click('#btn-relax');
    await ctx.until(()=>app.relaxFrameCount()>1 && app.state.relaxTrajectory.finished && !app.state.isRelaxing,25000);
}

const pathPoints = ctx => ctx.app?.state.measurementIntent?.kind==='path'
    ? ctx.app.state.measurementIntent.keys : [];
function measureRing(ctx) {
    const atoms=ctx.app.state.atoms;
    const angle=i=>Math.atan2(atoms.positions[i][1]-atoms.positions[ironIndex(ctx.app)][1],
        atoms.positions[i][0]-atoms.positions[ironIndex(ctx.app)][0]);
    return ferroceneRing(ctx.app).filter(i=>atoms.chemical_symbols[i]==='C').sort((i,j)=>angle(i)-angle(j));
}
const measureSetup = count => async ctx=>{
    const app=await ctx.sample('measure-ring',{mode:'view',files:[SAMPLES.ferrocene],fresh:!count || ctx.direction!=='forward'});
    if(!count || ctx.direction!=='forward')ctx.click('[data-camera-preset="top"]');
    if(count && pathPoints(ctx).length<count) {
        if(!app.measureToolArmed)ctx.click('#tool-measure');
        app.appendMeasurementPoint(null);
        for(const index of measureRing(ctx).slice(0,count))app.appendMeasurementPoint(index);
    }
};
async function demonstratePath(ctx,count) {
    if(!ctx.app.measureToolArmed)await ctx.click('#tool-measure');
    const indices=measureRing(ctx);
    const path=ctx.app.measurementReferences();
    const matches=path.length<count && path.every((ref,i)=>ref.index===indices[i]);
    if(!matches) {
        await ctx.point({viewport:true},'',true,.25,.75);
        ctx.app.appendMeasurementPoint(null);
    }
    for(const index of indices.slice(matches ? path.length : 0,count)) {
        await ctx.point({atoms:[index],pad:5});
        ctx.app.appendMeasurementPoint(index);
        await ctx.sleep(450);
    }
}
const insertionSetup = stage => async ctx => {
    const app = await ctx.sample('placement-slab',{files:[SAMPLES.clean],mode:'edit',
        fresh:stage===0 || ctx.direction!=='forward'});
    if (stage===0) {
        ctx.inspector(true);
        await ctx.until(()=>ctx.$(entry('count')));
        await useValue(ctx,entry('count'),100);
        return;
    }
    if (stage===4 && ctx.$('#relax-steps')) await useValue(ctx,'#relax-steps',150);
    if (addition(ctx) && (!oxygenReady(ctx) || stage<4)) return;
    await chooseBatch(ctx);
    const prerequisites = [oxygen,allowSlab,excludeCenter,stageOxygen,setContact,runContact];
    const checks = [optionsReady,allowedReady,rejectedReady,inserted,contactReady,runDone];
    for (let i=0;i<stage;i++) {
        if (checks[i](ctx)) continue;
        if (i===5) ctx.engine.setStatus(ko(ctx)
            ? '재생할 예제를 위해 반발력으로 원자 간격을 조정하는 중입니다. 최대 150단계까지 계산합니다.'
            : 'Preparing the example movie with up to 150 Repulsion steps.', 'busy');
        await prerequisites[i](ctx);
    }
    if (stage===6) ctx.mem.last = app.timelineFrameIndex('relax');
};
const distanceTarget = ctx => !ctx.$(contactPanel)?.open ? contactPanel+' summary'
    : ctx.$('#calc-device').value!=='cpu' ? '#calc-device'
    : ctx.$('#calc-cutoff-mode').value!=='absolute' ? '#calc-cutoff-mode'
    : Number(ctx.$('#calc-cutoff-distance').value)>0 ? '#btn-repulsion-set-all' : '#calc-cutoff-distance';
const contactsApplied = ctx => contactReady(ctx) && ctx.$('#calc-device')?.value==='cpu'
    && ctx.$('#calc-cutoff-mode')?.value==='absolute';
function relaxTarget(ctx) {
    if (runDone(ctx)) return null;
    if (addition(ctx)?.is_relaxing) return '#btn-stop-relax';
    if (!contactsApplied(ctx)) return distanceTarget(ctx);
    return !(Number(ctx.$('#relax-steps')?.value)>0) ? '#relax-steps' : '#btn-relax';
}
const vectors = ctx => ctx.app?.state.displacementStats;
const vectorReady = ctx => ctx.$('#chk-displacement')?.checked && vectors(ctx)?.matched===60 && vectors(ctx)?.current_frame===7;
async function vectorOn(ctx) {
    if (!ctx.visible('#chk-displacement')) {
        if (ctx.doc.body.dataset.workbench!=='analyze') await ctx.click('#workbench-tabs [data-workbench="analyze"]');
        await demonstrateRoute(ctx,'displacement');
    }
    await checkOption(ctx,'#chk-displacement');
    await ctx.until(()=>vectorReady(ctx));
}
async function fixedReference(ctx) {
    await useValue(ctx,'#displacement-anchor','reference');
    await useValue(ctx,'#displacement-reference-mode','frame');
    await useValue(ctx,'#displacement-reference-frame',1);
    await ctx.until(()=>vectorReady(ctx) && vectors(ctx).reference_frame===0);
}
const vectorSetup = stage => async ctx => {
    const reset = !stage || ctx.direction!=='forward';
    const app = await ctx.sample(SAMPLES.contraction,{mode:'edit',fresh:reset});
    if (reset) {
        ctx.setValue('#atom-radius-scale',0.25);
        ctx.setValue('#displacement-anchor','reference');
    }
    app.stopPlayback();
    if (app.timelineFrameIndex('loaded')!==7) await app.loadFrame(7);
    ctx.inspector(true);
    if (!stage) return;
    ctx.route('displacement');
    await vectorOn(ctx);
};

async function copperOrder(ctx, fresh=false) {
    await ctx.sample('Cu_EMT_interface.traj',{mode:'view',fresh});
    await ctx.apply({camera:{axis:'+X',fit:'structure'},display:{showBonds:false}});
    const renderer=ctx.app.renderer;
    renderer.camera.zoom *= .78;
    renderer.camera.updateProjectionMatrix();
    renderer.requestRender();
    ctx.inspector(true);
    if(fresh) await ctx.app.loadFrame(0);
}



const dumpName='sample.lammpstrj', dataName='system.data';
const lmMeta=ctx=>ctx.app?.state?.atoms?.metadata || {};
const dumpReady=ctx=>lmMeta(ctx).lammps_dump && ctx.app.loadedFrameCount()===11;
const hasData=ctx=>lmMeta(ctx).lammps_attachment===dataName;
const lmAllow=['#inspector-pane','#modal-container','#lm-settings','#analysis-floating',{viewport:true}];
const lmType=n=>'[aria-label="Type '+n+' label"]';
const lmFile=(ctx,name)=>{
    ctx.explorer({files:[{name,type:name===dumpName?'LAMMPS dump':'LAMMPS data',size:name===dumpName?49121:4022}],
        accept:names=>names.length===1 && names[0]===name,
        onSettled:()=>ctx.closeExplorer()});
};
const fileTarget=(ctx,name)=>ctx.modalOpen()?'#open-file-confirm':{rect:ctx.engine.explorer?.rowRect(name)};
async function dropSample(ctx,name){
    if(!ctx.modalOpen())await ctx.dragFiles([name]);
    await ctx.until(()=>ctx.visible('#open-file-confirm'));
    if(name===dumpName && !ctx.$('[name=open-runtime-mode][value=view]')?.checked)
        await ctx.click(ctx.$('[name=open-runtime-mode][value=view]').closest('label'));
    await ctx.click('#open-file-confirm');
    await ctx.until(()=>name===dumpName?dumpReady(ctx):ctx.visible('#lm-apply:enabled'),30000);
}
async function lmUnit(ctx) {
    await ctx.setValue('#rdf-lm-unit','metal');
    await ctx.click('#rdf-lm-apply');
    await ctx.app.lammpsUnitsTask;
    await ctx.until(()=>lmMeta(ctx).lammps_units==='metal',30000);
}
async function lmBase(ctx,units=true) {
    ctx.closeExplorer();
    if(!dumpReady(ctx))await ctx.sample(dumpName,{mode:'view'});
    ctx.inspector(true);
    ctx.route('rdf');
    await ctx.app.lammpsUnitsTask;
    if(units && lmMeta(ctx).lammps_units==='unknown')await lmUnit(ctx);
}
async function lmTable(ctx) {
    ctx.closeExplorer();
    const step = ctx.engine.seq;
    if (!ctx.$('#lm-settings[open]')) {
        await lmBase(ctx);
        const sample = hasData(ctx) ? null : await ctx.fetchSample(dataName);
        if (step !== ctx.engine.seq) return;
        await ctx.app.openLammpsSettings(sample);
    }
    // Closing the preview is always allowed, including during validation.
    await ctx.until(() => !ctx.$('#lm-settings[open]') || ctx.visible('#lm-apply:enabled')
        || ctx.$('#lm-alert')?.textContent, 30000);
}
// Keep the same live table through both edits. Verify the values that
// reached the trajectory, including after a cancel or an early Apply.
const lmMass='[aria-label="Type 3 mass"]';
const lmProps=['masses','types'].map(k=>'#lm-settings fieldset input[value="'+k+'"]');
function lmChecks(ctx) {
    const open=ctx.visible('#lm-settings'), atoms=ctx.app?.state.atoms;
    const index=k=>atoms?.lammps_types?.indexOf(String(k)) ?? -1;
    const label=k=>(open ? ctx.$(lmType(k))?.value : atoms?.labels?.[index(k)])?.trim();
    const a=label(2), b=label(3);
    const light=!!a && a!=='2';
    const heavy=!!b && b!=='3' && b!==a;
    const mass=open ? ctx.$(lmMass)?.valueAsNumber : atoms?.masses?.[index(3)];
    const props=open ? lmProps.every(sel=>ctx.$(sel)?.checked)
        : hasData(ctx) && [2,3].every(k=>atoms?.chemical_symbols?.[index(k)]==='O');
    return [light,heavy && mass===500,light && heavy && mass===500 && props && !open];
}
function lmTarget(ctx) {
    if (!ctx.visible('#lm-settings')) return null;
    const [light,heavy]=lmChecks(ctx);
    if (!light) return lmType(2);
    if (ctx.$(lmMass)?.valueAsNumber!==500) return lmMass;
    if (!heavy) return lmType(3);
    return lmProps.find(sel=>!ctx.$(sel)?.checked) || '#lm-apply';
}
async function lmEdit(ctx) {
    await lmTable(ctx);
    const dialog=ctx.$('#lm-settings[open]');
    if (!dialog) return;
    const align=()=>dialog.style.setProperty('--lm-guide-space',
        Math.max(12,414-ctx.frame.getBoundingClientRect().left)+'px');
    align();
    dialog.classList.add('lm-guided');
    const observer=new ResizeObserver(align);
    observer.observe(ctx.frame);
    const cleanup=()=>{observer.disconnect();dialog.classList.remove('lm-guided');};
    ctx.mem.cleanup=cleanup;
    dialog.addEventListener('close',cleanup,{once:true});
    focusLabel(ctx);
}
function focusLabel(ctx) {
    const field=ctx.$(lmTarget(ctx));
    if (field?.matches('input:not([type=checkbox])')) {
        field.focus({preventScroll:true});
        field.select();
    }
}
async function lmDemo(ctx) {
    await lmTable(ctx);
    if (!ctx.visible('#lm-settings')) return;
    for (const sel of lmProps) if (!ctx.$(sel).checked) {
        await ctx.click(sel);
        await ctx.until(()=>ctx.visible('#lm-apply:enabled'));
    }
    for (const [n,name] of [[2,'O_light'],[3,'O_heavy']]) await ctx.setValue(lmType(n),name);
    if (ctx.$(lmMass).valueAsNumber!==500) await ctx.setValue(lmMass,'500');
    await lmSave(ctx);
}
async function lmSave(ctx) {
    if (!ctx.$('#lm-settings[open]')) await lmTable(ctx);
    if (!ctx.$('#lm-apply:enabled')) return;
    await ctx.click('#lm-apply');
    await ctx.until(()=>!ctx.$('#lm-settings[open]') || ctx.$('#lm-alert')?.textContent,30000);
}
async function lmAttached(ctx) {
    if (!hasData(ctx)) {
        await lmTable(ctx);
        if (!ctx.$('#lm-settings[open]')) return;
        for (const [id,name] of [[2,'O_light'],[3,'O_heavy']]) {
            if (ctx.$(lmType(id))?.value === String(id)) await ctx.setValue(lmType(id),name);
        }
        await lmSave(ctx);
    } else ctx.$('#lm-cancel')?.click();
    ctx.route('rdf');
}
const partial=ctx=>ctx.app?.state.rdfResult?.group_by==='type' && ctx.app.state.rdfResult.frame_count===11;
async function lmRdf(ctx){
    for(const [id,val] of Object.entries({group:'type',scope:'all',norm:'lammps',cutoff:'5.79',bins:'58','pair-mode':'all'}))
        await ctx.setValue('#rdf-'+id,val);
    if(!ctx.$('#rdf-cn').checked)await ctx.click('#rdf-cn');
    await ctx.click('#btn-rdf-calculate');
    await ctx.until(()=>partial(ctx),30000);
}
const lmExport=ctx=>ctx.visible('#btn-analysis-floating-export')?'#btn-analysis-floating-export':'#btn-analysis-export';
const ionData=ctx=>ctx.app?.msdInspector?.data;
// The plot can stay open while the fit is being recomputed on Back.
const msdActionKey = ctx => {
    const label = ctx.$('#msd-open')?.textContent.trim();
    const update = 'Update MSD from current frame';
    return label === update || label === tr(update) ? update : 'Open MSD plot';
};
const msdAction = (ctx, particle = '') => controlName(msdActionKey(ctx), particle);
const chlorideCurve=ctx=>ionData(ctx)?.label==='Cl' && ionData(ctx)?.atom_count===256;
async function moltenSalt(ctx){
    await ctx.sample('molten-NaCl.traj',{mode:'view'});
    ctx.inspector(true);
    ctx.route('displacement');
    await ctx.until(()=>ctx.$('#msd-label')?.options.length);
}
async function chloride(ctx){
    await ctx.setValue('#msd-scope','label');
    await ctx.setValue('#msd-label','Cl');
}
async function ionPlot(ctx){
    await ctx.click('#msd-open');
    await ctx.until(()=>chlorideCurve(ctx),40000);
}
async function ionReady(ctx){
    await moltenSalt(ctx);
    if(!chlorideCurve(ctx)){await chloride(ctx);await ionPlot(ctx);}
}
async function fitIons(ctx){
    if (!ctx.$('#msd-enable-fit').checked) await ctx.click('#msd-enable-fit');
    await ctx.setValue('#msd-start',3);await ctx.setValue('#msd-end',21);
    await ctx.until(()=>ionData(ctx)?.fit?.start===3 && ionData(ctx)?.fit?.end===21,30000);
}
const ionAllow=['#inspector-pane','#msd-plot'];

export const LESSONS = [
    /* ------------------------------------------------- 1. View & camera */
    {
        id: 'view', group: 'basics', title: L('View & camera', '보기와 카메라'), short: L('View', '보기'),
        lead: L('Look at Cu₂O on Cu(111) from above and from the side.', 'Cu(111) 위에 놓인 Cu₂O를 위에서 보고 옆에서도 봅니다.'),
        intro: L(['Find a surface site and zoom in', 'Line up the view with an axis and select atoms'],
            ['표면의 한 자리를 찾아 확대하기', '축 방향에서 보고 원자 선택하기']),
        sampleNote: L('a Cu₂O film on a Cu(111) slab', 'Cu(111) 슬래브 위의 Cu₂O 박막'),
        steps: [
            {
                id: 'rotate', title: L('Rotate the view', '표면을 옆에서 보기'), wide: true,
                body: L(ctx => withMouse(ctx, { wheel: true }, '<p>Press the <b>scroll wheel</b> and drag until you can see the copper layers beneath the oxide.</p>'),
                    ctx => withMouse(ctx, { wheel: true }, '<p><b>마우스 휠</b>을 누른 채 드래그하세요. 산화물 아래에 구리 층이 보일 때까지 시점을 돌려 보세요.</p>')),
                shortcut: L(() => `Trackpad: two-finger swipe · Keyboard: ${kbd('←')} ${kbd('→')} ${kbd('↑')} ${kbd('↓')} orbit`,
                    () => `트랙패드: 두 손가락으로 쓸기 · 키보드: ${kbd('←')} ${kbd('→')} ${kbd('↑')} ${kbd('↓')} 회전`),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false,
                setup: async ctx => {
                    await cu2oBase(ctx);
                    if (fresh(ctx)) await ctx.apply({ camera: { axis: '+Z', fit: 'structure' } }).catch(() => {});
                    ctx.mem.cam = camParts(ctx.app);
                    ctx.focusViewport();
                },
                done: ctx => {
                    const a = ctx.mem.cam, b = camParts(ctx.app);
                    return a && b && a.q.angleTo(b.q) > 0.35;
                },
                doneText: L('From the side you can see which atoms sit above the surface.', '옆에서 보면 표면 위로 어떤 원자가 튀어나와 있는지 구분하기 쉽습니다.'),
                showMe: ctx => ctx.orbit(),
            },
            {
                id: 'zoom', title: L('Zoom in on an atom', '확대/축소: 휠 스크롤'), wide: true,
                body: L(ctx => withMouse(ctx, { scroll: true }, '<p>Point at a surface atom and scroll toward it. Reverse the scroll to bring the whole slab back into view.</p>'),
                    ctx => withMouse(ctx, { scroll: true }, '<p>표면의 원자 하나에 마우스를 대고 휠을 굴려 확대해 보세요. 반대로 굴리면 다시 작아집니다.</p>')),
                shortcut: L(() => `Trackpad: pinch · ${kbd('Ctrl')} + scroll also zooms`, () => `트랙패드: 두 손가락 오므리기/벌리기 · ${kbd('Ctrl')} + 스크롤도 확대/축소`),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false,
                setup: async ctx => { await cu2oBase(ctx); ctx.mem.cam = camParts(ctx.app); ctx.focusViewport(); },
                done: ctx => {
                    const a = ctx.mem.cam, b = camParts(ctx.app);
                    return a && b && (Math.abs(b.dist / a.dist - 1) > 0.18 || Math.abs(b.zoom / a.zoom - 1) > 0.18);
                },
                doneText: L('To inspect another site, move the pointer there before you scroll.', '다른 자리를 확대하려면 먼저 그 위로 커서를 옮기세요.'),
                showMe: async ctx => { await ctx.point({viewport:true},ctx.lang === 'ko' ? '휠 스크롤' : 'Scroll',false); ctx.focusViewport(); await ctx.wheel(-240, 6); },
            },
            {
                id: 'pan', title: L('Pan across the structure', '이동: 오른쪽 드래그'), wide: true,
                body: L(ctx => withMouse(ctx, { right: true }, '<p>Drag with the <b>right mouse button</b> to bring the atom to the center. You can also hold <b>Shift</b> and drag with the scroll wheel.</p>'),
                    ctx => withMouse(ctx, { right: true }, '<p><b>마우스 오른쪽 버튼</b>을 누른 채 드래그해 원자를 화면 가운데로 옮겨 보세요. <b>Shift</b>를 누른 채 휠 버튼으로 드래그해도 됩니다.</p>')),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false,
                setup: async ctx => { await cu2oBase(ctx); ctx.mem.cam = camParts(ctx.app); ctx.focusViewport(); },
                done: ctx => {
                    const a = ctx.mem.cam, b = camParts(ctx.app);
                    return a && b && Math.hypot(...a.target.map((v, i) => v - b.target[i])) > 1.5;
                },
                doneText: L('Use pan to follow a row of atoms beyond the edge of the window.', '화면 밖으로 이어지는 원자 열도 이런 식으로 따라갈 수 있습니다.'),
                showMe: async ctx => {
                    await ctx.orbit(true);
                },
            },
            {
                id: 'view-keys', title: L('Look along an axis or a cell vector', '방향 바로 보기: X, Y, Z와 A, B, C'), wide: true,
                body: L(() => `<p>With the mouse over the viewport, press a key to look straight along an axis:</p>
                    <div class="vg-keys"><div>${kbd('X')} ${kbd('Y')} ${kbd('Z')}<span>Cartesian x, y, z axes</span></div><div>${kbd('A')} ${kbd('B')} ${kbd('C')}<span>Cell vectors a, b, c, even in a skewed cell</span></div></div>
                    <p>Press the same key again to look from the opposite side. Try two different keys, for example ${kbd('Z')} for the top view and ${kbd('X')} for a side view.</p>`,
                () => `<p>마우스를 뷰포트 위에 두고 키를 누르면 해당 축 방향으로 바로 봅니다.</p>
                    <div class="vg-keys"><div>${kbd('X')} ${kbd('Y')} ${kbd('Z')}<span>직교 좌표 x, y, z 축</span></div><div>${kbd('A')} ${kbd('B')} ${kbd('C')}<span>셀 벡터 a, b, c (기울어진 셀도 그대로)</span></div></div>
                    <p>같은 키를 한 번 더 누르면 반대쪽에서 봅니다. 서로 다른 키 두 개를 눌러 보세요. 예를 들어 ${kbd('Z')}는 위에서, ${kbd('X')}는 옆에서 보는 방향입니다.</p>`),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false, focusViewport: true, keys: true,
                setup: async ctx => {
                    await cu2oBase(ctx);
                    ctx.mem.seen = new Set();
                    ctx.mem.start = viewLabels(ctx).join();
                    ctx.focusViewport();
                },
                // Count distinct snapped poses: in this cell Z and c coincide,
                // so one key press must not count twice.
                done: ctx => {
                    const now = viewLabels(ctx).join();
                    if (now && now !== ctx.mem.start) ctx.mem.seen.add(now);
                    return ctx.mem.seen.size >= 2;
                },
                advice: ctx => (ctx.mem.seen?.size === 1 ? L('One direction done. Press another key, for example X after Z.', '한 방향을 봤습니다. 다른 키도 눌러 보세요. 예를 들어 Z 다음에 X.') : null),
                doneText: L('In a tilted cell, compare the views along Z and c.', '비스듬한 셀에서는 Z축과 c 벡터 방향에서 본 모습이 다를 수 있습니다.'),
                showMe: async ctx => {
                    ctx.focusViewport();
                    await ctx.point({viewport:true},'Z',false); await ctx.typeKeys('z',false); await ctx.sleep(700);
                    lessonsPoll(ctx);
                    await ctx.point({viewport:true},'X',false); await ctx.typeKeys('x',false); await ctx.sleep(500);
                    lessonsPoll(ctx);
                },
            },
            {
                id: 'select', title: L('Select atoms', '선택: 왼쪽 클릭'), wide: true,
                body: L(ctx => withMouse(ctx, { left: true }, '<p>Click an atom, then <b>Shift</b>-click a neighbor to add it. To select a group, drag a box around the atoms, starting in empty space.</p>'),
                    ctx => withMouse(ctx, { left: true }, '<p>원자 하나를 클릭하세요. 하나 더 고르려면 <b>Shift</b>를 누른 채 클릭하세요. 여러 개를 한꺼번에 고를 때는 빈 곳에서 드래그해 원자들을 감싸세요.</p>')),
                shortcut: L(ctx => `${sc(ctx, 'A')} selects all · ${kbd(`${ctx.platform.mac ? '⌥' : 'Alt'}+A`)} clears`, ctx => `${sc(ctx, 'A')} 모두 선택 · ${kbd(`${ctx.platform.mac ? '⌥' : 'Alt'}+A`)} 선택 해제`),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false,
                setup: async ctx => { await cu2oBase(ctx); if (fresh(ctx)) ctx.select([]); ctx.mem.start = ctx.selected().join(); ctx.focusViewport(); },
                done: ctx => (ctx.app?.selectionCount?.() || 0) > 0 && ctx.selected().join() !== ctx.mem.start,
                doneText: L('Check the count at the bottom. Click an empty spot to clear the selection.', '아래 상태 표시줄에 선택한 원자 수가 나옵니다. 빈 곳을 클릭하면 선택이 풀립니다.'),
                showMe: async ctx => {
                    const atoms = ctx.app.state.atoms.positions;
                    const index = atoms.findIndex((_,i) => ctx.engine.projectAtoms([i],10).length);
                    await ctx.select([index]);
                },
            },
        ],
    },

    /* -------------------------------------------------- 2. Appearance */
    {
        id: 'appearance', group: 'basics', title: L('Atom appearance & labels', '원자 모양과 레이블'), short: L('Appearance', '모양'),
        lead: L('Which Cu atoms belong to the substrate? Give them a separate label to make the interface easier to see.', '산화물에도 기판에도 Cu가 있습니다. 기판 쪽 Cu에만 이름을 붙이면 두 층을 구분하기 쉽습니다.'),
        intro: L(['Select the lower two Cu layers', 'Use Cu_sub to change their material and size', 'Pick out the oxygen sites'],
            ['아래쪽 Cu 두 층 선택하기', 'Cu_sub의 재질과 크기 바꾸기', 'O만 한꺼번에 선택하기']),
        sampleNote: L('a Cu₂O film on a Cu(111) slab, seen from the side', '옆에서 본 Cu(111) 슬래브 위의 Cu₂O 박막'),
        steps: [
            {
                id: 'select-substrate', title: L('Select the Cu(111) substrate', 'Cu(111) 기판 선택하기'),
                body: L(() => `<p>The oxide and the slab both contain Cu. Start the box in empty space and drag around the bottom two layers. Use Shift and drag again to add any sites you missed.</p>`,
                    () => `<p>산화물과 기판에 모두 Cu가 있습니다. 빈 곳에서 드래그해 아래쪽 두 층만 감싸세요. 빠진 원자는 Shift를 누른 채 한 번 더 드래그해서 추가합니다.</p>`),
                target: { atoms: ctx => substrate(ctx.app), pad: 18 }, allow: { viewport: true }, scrim: 'light', label: L('Box-select these layers', '이 층들을 영역 선택'),
                needs: [SIDE_NEED],
                setup: async ctx => {
                    await cu2oBase(ctx);
                    if (fresh(ctx)) { await setLighting(ctx, 'studio-shadow'); await sideView(ctx); ctx.select([]); }
                    ctx.inspector(true); ctx.route('appearance');
                    ctx.focusViewport();
                },
                advice: ctx => {
                    const sel = ctx.selected(), sub = new Set(substrate(ctx.app));
                    const extra = sel.filter(i => !sub.has(i)).length;
                    if (!sel.length || extra <= sel.length * 0.1) return null;
                    return L(`${extra} of the ${sel.length} selected atoms belong to the Cu₂O film above. Draw the box only around the bottom layers.`,
                        `선택한 원자 ${sel.length}개 중 ${extra}개가 위쪽 Cu₂O 박막입니다. 맨 아래 층만 감싸도록 다시 그려 보세요.`);
                },
                done: ctx => {
                    const sel = ctx.selected(), sub = new Set(substrate(ctx.app));
                    const hit = sel.filter(i => sub.has(i));
                    if (hit.length < 8 || hit.length < sel.length * 0.9) return false;
                    ctx.lmem.group = hit;
                    return true;
                },
                doneText: L('Check the top edge of the selection for stray oxygen atoms.', '선택 영역 위쪽에 O 원자가 섞여 있지 않은지 확인하세요.'),
                showMe: async ctx => ctx.select(substrate(ctx.app)),
            },
            {
                id: 'label', title: L('Give the substrate its own label', '기판에 별도 레이블 붙이기'), wide: true,
                body: L(() => `<p>Enter <b>Cu_sub</b> in ${controlName('Label')} and press <kbd>Enter</kbd>. You can also click the suggestion above the field.</p><p>The label gives the substrate its own appearance and bond settings. It still exports as Cu.</p>`,
                    () => `<p>${controlName('Label')}에 <b>Cu_sub</b>를 입력하고 <kbd>Enter</kbd>를 누르세요. 입력란 위의 추천값을 눌러도 됩니다.</p><p>Cu_sub는 기판의 색이나 결합선을 따로 지정할 때 쓰는 이름입니다. POSCAR에 기록되는 원소는 Cu입니다.</p>`),
                shortcut: L(ctx => `Shortcut: ${sc(ctx, 'P', true)} jumps here and edits the selected labels`, ctx => `단축키: ${sc(ctx, 'P', true)}로 이곳으로 이동해 선택한 원자의 레이블 편집`),
                target: '#selected-atom-label', allow: '#inspector-pane',
                suggest: { target: '#selected-atom-label', value: 'Cu_sub' },
                setup: async ctx => {
                    await cu2oBase(ctx);
                    const group = styleGroup(ctx);
                    if (!ctx.selected().length) ctx.select(group);
                    ctx.mem.group = ctx.selected().length ? ctx.selected() : group;
                    if (!ctx.routeIs('appearance')) ctx.route('appearance');
                    await ctx.until(() => ctx.visible('#selected-atom-label'), 4000).catch(() => {});
                },
                needs: [{
                    ok: ctx => ctx.selected().length > 0,
                    text: L('No atoms are selected, so there is nothing to label.', '선택한 원자가 없어서 레이블을 붙일 대상이 없습니다.'),
                    fixLabel: L('Select the substrate again', '기판 다시 선택'),
                    fix: ctx => { ctx.select(ctx.mem.group?.length ? ctx.mem.group : substrate(ctx.app)); },
                }],
                done: ctx => {
                    const app = ctx.app, group = ctx.mem.group || [];
                    if (!group.length) return false;
                    const labels = new Set(group.map(i => labelOf(app, i)));
                    const [label] = labels;
                    if (labels.size !== 1 || label === elementOf(app, group[0])) return false;
                    ctx.lmem.group = group; ctx.lmem.label = label;
                    return true;
                },
                doneText: L('Use Cu_sub to change the substrate independently of Cu in the oxide.', '이제 Cu_sub를 고르면 산화물 속 Cu를 제외하고 기판만 편집할 수 있습니다.'),
                showMe: async ctx => { await ctx.setValue('#selected-atom-label','Cu_sub'); },
            },
            {
                id: 'material', title: L('Change the material', '재질 바꾸기'),
                body: L(() => `<p>Choose ${controlName('Metal')} under ${controlName('Material')} for Cu_sub. Compare the highlights on the substrate with those on the surface Cu.</p>`,
                    () => `<p>Cu_sub의 ${controlName('Material')}에서 ${controlName('Metal', '을')} 고르세요. 기판과 산화물에 있는 Cu가 빛을 어떻게 반사하는지 비교해 보세요.</p>`),
                target: '#selected-atom-material', allow: '#inspector-pane',
                setup: async ctx => {
                    await cu2oBase(ctx);
                    const group = styleGroup(ctx);
                    if (group.length && group.every(i => elementOf(ctx.app,i)==='Cu' && labelOf(ctx.app,i)==='Cu')) {
                        await ctx.apply({ operation: { name: 'set-visual-label', indices: group, label: 'Cu_sub' } });
                        ctx.lmem.group = group;
                    }
                    if (!ctx.selected().length) ctx.select(styleGroup(ctx));
                    if (!ctx.routeIs('appearance')) ctx.route('appearance');
                },
                needs: [{
                    ok: ctx => { const g = ctx.lmem.group || ctx.selected(); return g.length && labelOf(ctx.app, g[0]) !== elementOf(ctx.app, g[0]); },
                    text: L('These atoms still carry the Cu label, so the material would change every Cu atom, the film included.', '이 원자들은 아직 Cu 레이블이라서, 재질을 바꾸면 박막을 포함한 모든 Cu 원자가 바뀝니다.'),
                    fixLabel: L('Label them Cu_sub', 'Cu_sub 레이블 붙이기'),
                    fix: async ctx => {
                        const g = ctx.lmem.group?.length ? ctx.lmem.group : substrate(ctx.app);
                        await ctx.apply({ operation: { name: 'set-visual-label', indices: g, label: 'Cu_sub' } });
                        ctx.lmem.group = g; ctx.select(g);
                    },
                }, {
                    ok: ctx => ctx.selected().length > 0,
                    text: L('No atoms are selected.', '선택한 원자가 없습니다.'),
                    fixLabel: L('Select Cu_sub', 'Cu_sub 선택'),
                    fix: ctx => ctx.select(styleGroup(ctx)),
                }],
                done: ctx => {
                    const app = ctx.app, i = (ctx.lmem.group || ctx.selected())[0];
                    return i !== undefined && (app.atomMaterialPreset?.(i) === 'metal' || app.state.display.labelMaterials?.[labelOf(app, i)] === 'metal');
                },
                doneText: L('Rotate the slab a little to catch the highlights on the lower layers.', '기판을 살짝 돌리면 아래쪽 Cu 원자에 비치는 반사광이 잘 보입니다.'),
                showMe: async ctx => ctx.setValue('#selected-atom-material', 'metal'),
            },
            {
                id: 'radius', title: L('Increase the radius for this label', '원자 크게 만들기'),
                body: L(() => `<p>Drag ${controlName('Radius scale')} to the right. Watch the lower two layers. The size slider at the top of the panel would affect every label.</p>`,
                    () => `<p>${controlName('Radius scale')} 슬라이더를 오른쪽으로 옮기면서 아래 두 층을 보세요. 전체 원자의 크기를 바꾸려면 패널 맨 위의 슬라이더를 씁니다.</p>`),
                target: '#selected-atom-radius-scale', also: ['#selected-atom-radius-scale-number'], allow: '#inspector-pane',
                setup: async ctx => {
                    await cu2oBase(ctx);
                    if (fresh(ctx) && ctx.app.state.atoms.symbols[substrate(ctx.app)[0]] === 'Cu') {
                        await ctx.apply({ operation: { name: 'set-visual-label', indices: substrate(ctx.app), label: 'Cu_sub' } });
                        ctx.lmem.group = substrate(ctx.app);
                    }
                    if (!ctx.selected().length) ctx.select(styleGroup(ctx));
                    if (!ctx.routeIs('appearance')) ctx.route('appearance');
                    await ctx.until(() => ctx.$('#selected-atom-radius-scale'), 3000).catch(() => {});
                    ctx.mem.radius = Number(ctx.$('#selected-atom-radius-scale-number')?.value || ctx.$('#selected-atom-radius-scale')?.value || 1);
                },
                needs: [{
                    ok: ctx => ctx.selected().length > 0,
                    text: L('No atoms are selected.', '선택한 원자가 없습니다.'),
                    fixLabel: L('Select Cu_sub', 'Cu_sub 선택'),
                    fix: ctx => ctx.select(styleGroup(ctx)),
                }],
                done: ctx => {
                    const now = Number(ctx.$('#selected-atom-radius-scale-number')?.value || ctx.$('#selected-atom-radius-scale')?.value || 0);
                    return Math.abs(now - (ctx.mem.radius || 1)) > 0.1;
                },
                doneText: L('Compare a Cu atom in the substrate with one in the oxide.', '기판과 산화물에서 Cu 원자 하나씩을 골라 크기를 비교해 보세요.'),
                showMe: async ctx => ctx.setValue('#selected-atom-radius-scale-number', '1.45'),
            },
            {
                id: 'label-table', title:L('Select all oxygen atoms','산소 원자 한 번에 선택하기'),
                body: L(() => `<p>Find <b>O</b> in ${controlName('Per-label appearance')}. Check ${controlName('Select')} in that row to pick out the oxygen sites across the surface.</p>`,
                    () => `<p>${controlName('Per-label appearance')} 표에서 <b>O</b> 행을 찾으세요. 그 행의 ${controlName('Select')} 칸에 체크하면 표면의 산소 원자를 한 번에 고를 수 있습니다.</p>`),
                target:oxygenSelect, also:ctx=>ctx.$(oxygenSelect)?.closest('summary'),allow:'#inspector-pane',scrim:'light',
                doneText: L('The outlines pick out the oxygen sites, including the ones behind Cu.', 'Cu 뒤에 가린 O도 함께 선택됩니다.'),
                done:ctx=>ctx.$(oxygenSelect)?.checked===true,
                observe:true,
                showMe:ctx=>ctx.click(oxygenSelect),
                setup: async ctx => {
                    await cu2oBase(ctx);
                    if (fresh(ctx) && ctx.app.state.atoms.symbols[substrate(ctx.app)[0]] === 'Cu') await ctx.apply({ operation: { name: 'set-visual-label', indices: substrate(ctx.app), label: 'Cu_sub' } });
                    ctx.select([]);
                    if (!ctx.routeIs('appearance')) ctx.route('appearance');
                },
            },
        ],
    },

    /* -------------------------------------------------- 3. Edit structure */
    {
        id: 'edit', group: 'basics', title: L('Edit structure: move, rotate, scale', '구조 편집: 이동, 회전, 크기 조절'), short: L('Edit', '편집'),
        lead: L('Move one ring of ferrocene, then rotate it about two different points.', 'ferrocene의 위쪽 고리를 옮기고, 회전 중심을 바꿔 가며 돌려 봅니다.'),
        intro: L(['Select the ten atoms in one ring', 'Compare rotations about the ring center and Fe', 'Adjust the spacing within the ring'],
            ['고리에 속한 원자 10개 고르기', '고리 중심과 Fe를 기준으로 각각 돌리기', '고리 안의 원자 간격 조절하기']),
        sampleNote: L('ferrocene, Fe(C₅H₅)₂', '페로센, Fe(C₅H₅)₂'),
        steps: [
            {
                id: 'edit-mode', title: ctx => editing(ctx) ? L('Select the upper ring', '위쪽 고리 선택하기') : L('Enable editing', '구조 편집 켜기'),
                phase: editing,
                body: ctx => editing(ctx)
                    ? L('<p>Drag a box around the <b>upper ring</b> of ferrocene. Include all five carbon and five hydrogen atoms.</p>',
                        '<p>페로센의 <b>위쪽 고리</b>를 드래그로 감싸세요. 탄소 5개와 수소 5개를 모두 선택하면 됩니다.</p>')
                    : L(() => `<p>Click ${ui('Edit structure')} above the molecule so you can move the ring.</p>`,
                        () => `<p>고리를 옮길 수 있도록 분자 위쪽의 ${ui('Edit structure')} 버튼을 누르세요.</p>`),
                target: ctx => editing(ctx) ? ringTarget : editSwitch,
                allow: {viewport:true}, scrim:'light', needs:[SIDE_NEED],
                setup: async ctx => {
                    const resume = editing(ctx) && hasFerrocene(ctx.app);
                    await ctx.sample(SAMPLES.ferrocene, { mode: resume ? 'edit' : 'view' });
                    await sideView(ctx);
                    ctx.app.activateViewportTool('select');
                    ctx.select([]);
                },
                done: ctx => editing(ctx) && ringSelected(ctx),
                doneText: L('The selection should contain ten atoms. Leave Fe out for now.', '상태 표시줄에 C 5개와 H 5개가 보이면 됩니다. Fe는 잠시 뒤에 선택합니다.'),
                showMe: async ctx => {
                    await enableEditing(ctx);
                    await ctx.select(ferroceneRing(ctx.app));
                },
            },
            {
                id: 'grab', title:L('Move the ring', '고리 옮기기'), wide:true,
                body: L(() => `<p>Press <kbd>G</kbd> and move the ring a little to one side. Click to place it, or press <kbd>Esc</kbd> to cancel.</p><p class="vg-muted"><b>Tip</b> · After G, press X, Y or Z to move along one axis. For a 0.5 Å shift along Z, use G → Z → 0.5 → Enter.</p>`,
                    () => `<p><kbd>G</kbd>를 누르고 마우스로 고리를 옆으로 조금 옮겨 보세요. 원하는 곳에서 클릭하면 고정되고 <kbd>Esc</kbd>를 누르면 제자리로 돌아갑니다.</p><p class="vg-muted"><b>팁</b> · G 다음에 X, Y, Z 중 하나를 누르면 그 축을 따라 움직입니다. Z축으로 0.5 Å 옮길 때는 G → Z → 0.5 → Enter를 누르세요.</p>`),
                target:ringTarget, also:['#tool-move'],
                allow:[{ viewport:true }, '#inspector-pane'], scrim:'none', arrow:false, focusViewport: true, keys: true,
                needs: [EDIT_NEED, {
                    ok: ctx => ringSelected(ctx),
                    text: L('Select all ten atoms of the top ring only.', '위쪽 고리의 원자 열 개만 선택하세요.'),
                    fixLabel: L('Select the ring', '고리 선택'),
                    fix: ctx => ctx.select(ferroceneRing(ctx.app)),
                }],
                setup: async ctx => {
                    await ctx.sample(SAMPLES.ferrocene, { mode: 'edit' });
                    if (fresh(ctx)) await sideView(ctx);
                    if (fresh(ctx) || !ctx.selected().length) ctx.select(ferroceneRing(ctx.app));
                },
                done: ctx => ringTransformed(ctx,'MOVE'),
                waiting: L('G → move → click', 'G → 이동 → 클릭'),
                doneText: L(ctx => `Use ${sc(ctx, "Z")} to undo the move.`, ctx => `원래 자리로 되돌리려면 ${sc(ctx, "Z")}를 누르세요.`),
                showMe: ctx => transformDemo(ctx, 'g'),
            },
            {
                id: 'rotate', title: L('Rotate the ring about its center', '고리 중심을 기준으로 회전하기'), wide: true,
                body: L(() => `<p>Press <kbd>R</kbd> and move the pointer around the ring. Click to keep the angle or press <kbd>Esc</kbd> to cancel.</p><p class="vg-muted"><b>Tip</b> · The default pivot, ${controlName('Selection centroid')}, is the average position of the ten selected atoms, right at the center of the ring.</p><p class="vg-muted">For a clearer view of the rotation, press <kbd>Z</kbd> to look down on the ring, then press <kbd>R</kbd> and move the pointer.</p>`,
                    () => `<p><kbd>R</kbd>을 누르고 고리 주위로 마우스를 둥글게 움직이세요. 원하는 각도에서 클릭하면 회전이 확정됩니다. <kbd>Esc</kbd>로 취소할 수 있습니다.</p><p class="vg-muted"><b>팁</b> · 기본 회전 중심은 ${controlName('Selection centroid')}입니다. 지금은 선택한 원자 10개의 평균 위치, 즉 고리 한가운데입니다.</p><p class="vg-muted"><kbd>Z</kbd>를 눌러 고리를 위에서 내려다보세요. 이 시점에서 <kbd>R</kbd>을 누르고 마우스를 움직이면 고리가 도는 모습이 더 잘 보입니다.</p>`),
                target:ringTarget, also:['#tool-rotate'],
                allow:[{ viewport:true }, '#inspector-pane'], scrim:'none', arrow:false, focusViewport: true, keys: true,
                needs: [EDIT_NEED, RING_CENTROID_NEED],
                setup: async ctx => {
                    await ctx.sample(SAMPLES.ferrocene, { mode: 'edit' });
                    if (fresh(ctx)) await sideView(ctx);
                    if (!ringSelected(ctx)) ctx.select(ferroceneRing(ctx.app));
                    ctx.setValue('#rotate-pivot', 'selection');
                },
                done: ctx => ringTransformed(ctx, 'ROTATE', 'selection'),
                waiting: L('R → move in an arc → click', 'R → 원을 그리듯 이동 → 클릭'),
                doneText: L('Follow one H atom around the center of the ring. Next, try a pivot outside the ring.', '고리 한가운데는 그대로 두고 H 원자가 그 주위를 돕니다. 이번에는 Fe를 중심으로 돌려 봅니다.'),
                showMe: ctx => transformDemo(ctx, 'r'),
            },
            {
                id: 'rotate-active', title: L('Rotate the ring around Fe', '철 원자를 중심으로 고리 돌리기'),
                phase: pivotPhase, protect:[ringTarget,ironTarget],
                body: ctx => ({
                    pivot: L(() => `<p>Under <b>${tr('Pivot')}</b>, choose <b>${tr('Active atom (last selected)')}</b>. The last atom you select will be the pivot. Press <kbd>Esc</kbd> once to use shortcuts in the viewport again.</p>`,
                        () => `<p>오른쪽 <b>${tr('Pivot')}</b>에서 <b>${tr('Active atom (last selected)')}</b> 항목을 고르세요. 이제 마지막으로 고른 원자가 회전 중심이 됩니다. <kbd>Esc</kbd>를 한 번 누르면 다시 단축키를 쓸 수 있습니다.</p>`),
                    ring: L('<p>Box-select only the ten atoms in the upper ring again. You will add Fe last.</p>',
                        '<p>위쪽 고리의 원자 10개만 다시 드래그로 감싸세요. 철 원자는 마지막에 추가로 선택합니다.</p>'),
                    iron: L('<p>Keep the ring selected. Hold <kbd>Shift</kbd> and click the <b>iron atom</b> between the rings.</p>',
                        '<p>고리를 선택한 상태에서 <kbd>Shift</kbd>를 누른 채 두 고리 사이의 <b>철 원자</b>를 클릭하세요.</p>'),
                    rotate: L('<p>Press <kbd>R</kbd> and move the pointer in an arc. Watch the ring swing around Fe. Click when you like the angle.</p><p class="vg-muted"><b>Tip</b> · To turn exactly 30° about Y, use R → Y → 30 → Enter.</p>',
                        '<p><kbd>R</kbd>을 누르고 마우스를 둥글게 움직여 보세요. 이번에는 고리가 Fe 주위를 돕니다. 원하는 각도에서 클릭하세요.</p><p class="vg-muted"><b>팁</b> · Y축으로 정확히 30° 돌리려면 R → Y → 30 → Enter를 누르세요.</p>'),
                })[pivotPhase(ctx)],
                target: ctx => ({pivot:'#rotate-pivot', ring:ringTarget, iron:ironTarget, rotate:ringTarget})[pivotPhase(ctx)],
                also:ctx => pivotPhase(ctx)==='rotate' ? ['#tool-rotate', ironTarget] : [],
                allow:[{viewport:true}, '#inspector-pane'], scrim:'light', keys:true, focusViewport:true,
                needs:[EDIT_NEED],
                setup:async ctx => {
                    await ctx.sample(SAMPLES.ferrocene, { mode:'edit' });
                    // A top view hides the iron behind the two rings.
                    await sideView(ctx);
                    if (!ringSelected(ctx)) ctx.select(ferroceneRing(ctx.app));
                    ctx.route('transform');
                    ctx.setValue('#rotate-pivot','selection');
                    ctx.mem.fe = [...ctx.app.state.atoms.positions[ironIndex(ctx.app)]];
                },
                done:ctx => {
                    const fe = ctx.app.state.atoms.positions[ironIndex(ctx.app)];
                    const ironStayed = fe?.every((v,k)=>Math.abs(v-ctx.mem.fe[k])<1e-5);
                    return ironStayed && ringThenIron(ctx) && ringTransformed(ctx,'ROTATE','active');
                },
                doneText: L('This time the center of the ring traces an arc around Fe.', '이번에는 고리의 중심도 Fe 주위로 원호를 그립니다.'),
                showMe:async ctx => {
                    if (pivotPhase(ctx)==='pivot') await ctx.setValue('#rotate-pivot','active');
                    if (pivotPhase(ctx)==='ring') await ctx.select(ferroceneRing(ctx.app));
                    if (!ringThenIron(ctx)) {
                        await ctx.point(ironTarget,'Shift');
                        ctx.app.applySelectionAction({references:[ironIndex(ctx.app)], mode:'toggle', origin:'semantic'});
                        await ctx.sleep(500);
                    }
                    await transformDemo(ctx,'r',true);
                },
            },
            {
                id: 'scale', also:['#tool-scale'], title: L('Change the spacing between atoms', '마우스로 원자 사이 간격 조절하기'),
                body: L(() => `<p>With just the ring selected, press <kbd>S</kbd>. Move the pointer away from the center, then back toward it. Click when the spacing looks right.</p><p class="vg-muted"><b>Tip</b> · S → 1.1 → Enter increases the spacing by 10%.</p>`,
                    () => `<p>고리만 선택한 상태에서 <kbd>S</kbd>를 누르세요. 마우스를 고리 중심에서 멀리 옮겼다가 다시 가까이 가져오면서 원자 간격을 조절하세요. 클릭하면 확정됩니다.</p><p class="vg-muted"><b>팁</b> · 간격을 10% 늘릴 때는 S → 1.1 → Enter를 누르세요.</p>`),
                target: { atoms: ctx => ferroceneRing(ctx.app), pad: 16 }, allow: { viewport: true },
                scrim: 'none', arrow: false, focusViewport: true, keys: true,
                needs: [EDIT_NEED, RING_CENTROID_NEED],
                setup: async ctx => {
                    await ctx.sample(SAMPLES.ferrocene, { mode:'edit' });
                    if (fresh(ctx)) await sideView(ctx);
                    ctx.select(ferroceneRing(ctx.app));
                    ctx.setValue('#rotate-pivot','selection');
                },
                done: ctx => ringTransformed(ctx,'SCALE','selection'),
                doneText: L('Check a C–C bond against the corresponding bond in the lower ring.', '위아래 고리에서 같은 위치의 C–C 결합 길이를 비교해 보세요.'),
                showMe: ctx => transformDemo(ctx, 's'),
            },
        ],
    },

    /* Files and tabs */
    {
        id: 'open', group: 'basics', title: L('Files, tabs & playback', '파일 열기와 탭, 재생'), short: L('Open files', '파일 열기'),
        lead: L('Open a molecule in one tab and a C₆₀ trajectory in another.', '한 탭에는 분자 하나를, 다른 탭에는 C₆₀의 변화 과정을 엽니다.'),
        intro: L(['Open ferrocene.traj', 'Read eight XYZ files as a single trajectory', 'Copy a frame for editing'],
            ['ferrocene.traj 열기', 'XYZ 파일 여덟 개를 한 궤적으로 읽기', '편집할 프레임만 새 탭에 복사하기']),
        steps: [
            {
                id: 'drag-one', place:'corner', corner:'top-right', title: L('Open a file in a tab', '탭에 파일 열기'),
                phase: ctx => ferroceneReady(ctx) ? 'confirm' : hasFerrocene(ctx.app) ? 'opened' : 'drag',
                body: ctx => ferroceneReady(ctx)
                    ? L(`<p>Click ${ui('Open')} to load <b>ferrocene.traj</b> into the empty tab. The format is detected automatically.</p>`,
                        `<p>형식은 자동으로 인식합니다. ${ui('Open')}을 누르면 빈 탭에 <b>ferrocene.traj</b>가 열립니다.</p>`)
                    : hasFerrocene(ctx.app)
                    ? L('<p>Leave ferrocene open. Click <b>Next</b> to load the C₆₀ trajectory in a second tab.</p>',
                        '<p>탭마다 구조와 시점을 따로 관리할 수 있습니다. <b>다음</b>을 누르면 두 번째 탭에 C₆₀를 여는 방법을 안내합니다.</p>')
                    : L('<p>Drag <b>ferrocene.traj</b> from the sample window onto the viewport. A document opens in the empty tab.</p>',
                        '<p>왼쪽 예제 창에서 <b>ferrocene.traj</b>를 뷰포트로 끌어 놓으세요. 위쪽의 빈 탭에 첫 구조를 열어 보겠습니다.</p>'),
                shortcut: ctx => sc(ctx, 'O'),
                target: ctx => ferroceneReady(ctx) ? '#open-file-confirm' : hasFerrocene(ctx.app) ? {top:'#document-tabs'} :
                    ctx.engine.explorer?.rowRect(SAMPLES.ferrocene) && { rect: ctx.engine.explorer.rowRect(SAMPLES.ferrocene) },
                allow: ctx => ctx.modalOpen() ? '#modal-container .modal' : [{ viewport: true }],
                setup: async ctx => {
                    ctx.closeModal();
                    if (ferroceneTab(ctx)) return useFerrocene(ctx);
                    await ctx.engine.ensureBlank();
                    // Reserve the right column for this instruction before the
                    // file dialog appears. Keep all reader controls visible.
                    const layout = ctx.doc.createElement('style');
                    layout.textContent = `@media (min-width: 810px) {
                        #modal-container .modal:has(#open-file-confirm) {
                            justify-self: start;
                            width: clamp(410px, 100vw - 430px, 520px);
                            margin-inline-start: max(0px, (100vw - 980px) / 2);
                        }
                    }`;
                    ctx.doc.head.append(layout);
                    ctx.mem.readerLayout = layout;
                    ctx.explorer({
                        files: EXPLORER_FILES,
                        accept(names) {
                            if (names.length === 1 && names[0] === SAMPLES.ferrocene) return true;
                            ctx.toast(L('Start with ferrocene.traj only.', '먼저 ferrocene.traj 하나만 끌어 놓으세요.'));
                            return false;
                        },
                        onSettled() { if (hasFerrocene(ctx.app)) { ctx.lmem.ferroceneTab = ctx.ws.activeSessionId; ctx.closeExplorer(); } },
                    });
                },

                leave: ctx => ctx.mem.readerLayout?.remove(),
                done: ctx => !ctx.modalOpen() && hasFerrocene(ctx.app),
                doneText: L('Keep this tab open while you load the eight C₆₀ files.', '이 탭을 열어 둔 채 C₆₀ 파일 여덟 개를 불러옵니다.'),

                showMe: async ctx => {
                    if (!ferroceneReady(ctx) && !ctx.engine.explorer?.pending) await ctx.dragFiles([SAMPLES.ferrocene]);
                    await ctx.until(() => ferroceneReady(ctx) || hasFerrocene(ctx.app), 10000);
                    if (ferroceneReady(ctx)) await ctx.click('#open-file-confirm');
                    await ctx.until(() => hasFerrocene(ctx.app), 10000);
                },
            },
            {
                id: 'drag-many', title: L('Open a trajectory and switch tabs', '새 탭에 트래젝토리 열고 탭 전환하기'),
                phase: moviePhase,
                body: ctx => {
                    switch (moviePhase(ctx)) {
                        case 'opened': return L(
                            '<p>All eight C₆₀ frames are in the new tab. <b>Click another tab</b> to switch documents.</p><p>Use <b>+</b> for an empty tab. Next, we’ll return to C₆₀ for playback.</p>',
                            '<p>새 탭에 C₆₀ 프레임 8개가 열렸습니다. 위쪽에서 <b>다른 탭을 클릭</b>해 앞서 연 분자를 다시 보세요.</p><p><b>+</b>를 누르면 빈 탭이 열립니다. 다음 단계에서는 C₆₀ 탭으로 돌아와 재생합니다.</p>');
                        case 'choose':
                        case 'confirm': return L(
                            `<p>Select ${ui('One trajectory')}, check the order <b>01 → 08</b>, then click ${ui('Open trajectory')}.</p><p class="vg-muted">This opens one new tab. ${ui('Append to current tab')} adds frames to the existing document. ${ui('Separate tabs')} would open eight documents.</p>`,
                            `<p>${ui('One trajectory')}를 선택하고 <b>01 → 08</b> 순서를 확인한 뒤 ${ui('Open trajectory')}를 누르세요.</p><p class="vg-muted">새 탭에 파일 하나당 한 프레임이 생깁니다. ${ui('Append to current tab')}을 고르면 현재 문서 뒤에 이어 붙습니다. ${ui('Separate tabs')}을 선택하면 문서가 8개 열립니다.</p>`);
                        case 'opening': return L('<p>Opening the C₆₀ snapshots…</p>', '<p>C₆₀ 구조를 불러오는 중입니다…</p>');
                        default: return L(
                            `<p>Click <b>C60_relax_01.xyz</b>, then <b>Shift</b>+click <b>C60_relax_08.xyz</b>.</p><p>Drag the eight files onto the viewport. Choose ${ui('One trajectory')} to open them in a new tab and keep ferrocene in its original tab.</p>`,
                            `<p><b>C60_relax_01.xyz</b>를 클릭한 뒤 <b>Shift</b>를 누른 채 <b>C60_relax_08.xyz</b>를 클릭하세요.</p><p>페로센은 현재 탭에 두고 C₆₀는 새 탭에 열겠습니다. 선택한 파일들을 뷰포트에 끌어 놓고 ${ui('One trajectory')}를 선택하면 새 탭에서 구조 최적화 과정을 재생할 수 있습니다.</p>`);
                    }
                },
                target: movieTarget,
                shortcut: ctx => movieReady(ctx) ? kbd(ctx.platform.mac ? '⌘+Option+← / →' : 'Ctrl+Alt+← / →') + ' · ' + sc(ctx,'1–9') : '',
                allow: ctx => ctx.modalOpen() ? ['#modal-container .modal'] : [{ viewport: true }],

                setup: startMovieDrop,
                leave: ctx => {
                    if (ctx.visible('#open-batch-confirm')) ctx.click('#open-batch-cancel');
                    else if (ctx.visible('#open-batch-stop')) ctx.click('#open-batch-stop');
                },
                advice: ctx => {
                    if (moviePhase(ctx) !== 'drag') return null;
                    if (ctx.mem.appended) return L('The frames were appended here. Drag again and choose One trajectory to open a second tab.', '현재 탭 뒤에 프레임을 추가했습니다. 다시 끌어 놓고 One trajectory를 선택하면 새 탭에 열립니다.');
                    if (ctx.mem.retry) return L(`Drag the files again and choose ${ui('One trajectory')}.`, `파일을 다시 끌어 놓고 ${ui('One trajectory')}를 선택하세요.`);
                    const selected = ctx.engine.explorer?.selected() || [];
                    if (selected.some(name => !MOVIE.includes(name))) return L('Select only the C60 files.', 'C60 파일만 선택하세요.');
                    const n = selected.length;
                    if (n && n < MOVIE.length) return L(`${n} of 8 selected. Select the full range from 01 to 08.`, `8개 중 ${n}개를 선택했습니다. 01부터 08까지 선택하세요.`);
                },

                done: ctx => movieReady(ctx) && ctx.ws.activeSessionId !== ctx.lmem.movieTab && ctx.ws.tabs.has(ctx.ws.activeSessionId),
                doneText: L('Use the tab names to switch between the molecule and the trajectory.', '탭 이름을 누르면 두 구조를 번갈아 볼 수 있습니다.'),
                showMe: demonstrateMovie,
            },
            {
                id: 'play', title: L('Play the movie', '동영상 재생하기'),
                body: L(() => `<p>Press ▶ below the C₆₀ structure. The compressed cage expands over eight frames. Pause and drag the slider back to the frame where the change looks largest.</p><p class="vg-muted">Click Repeat ${loopIcon} to watch the motion again without stopping at the last frame.</p>`,
                    () => `<p>C₆₀ 아래의 ▶를 누르세요. 여덟 프레임에 걸쳐 눌려 있던 분자가 펴집니다. 재생을 멈추고 슬라이더를 움직여 모양이 가장 많이 달라지는 구간을 찾아보세요.</p><p class="vg-muted">마지막 프레임에서 처음으로 돌아가려면 반복 재생 ${loopIcon} 버튼을 켜세요.</p>`),
                shortcut: ctx => {
                    const modifier = ctx.platform.mac ? 'Option' : 'Alt';
                    const arrows = kbd(modifier + '+←') + ' / ' + kbd(modifier + '+→');
                    return L(`${kbd('Space')} play or pause · ${arrows} step one frame`,
                        `${kbd('Space')} 재생/일시 정지 · ${arrows} 한 프레임 이동`);
                },
                target: '#btn-play', also: ['#frame-slider', '#btn-playback-loop'], allow: ['#trajectory-panel', { viewport: true }], scrim: 'light', place: 'corner', corner: 'right',
                setup: useMovie,
                done: ctx => movieActive(ctx) && Boolean(ctx.app?.state?.trajectoryTimer),
                observe: true,
                doneText: L('Pause on a frame you want to edit separately.', '따로 편집하고 싶은 프레임에서 재생을 멈추세요.'),
                showMe: async ctx => {
                    if (!movieActive(ctx)) await useMovie(ctx);
                    if (!ctx.app?.state?.trajectoryTimer) await ctx.click('#btn-play');
                },
            },
            {
                id: 'copy', title:L('Edit a single frame in a new tab','프레임 하나만 새 탭에서 편집하기'),
                setup:async ctx=>{await useMovie(ctx);ctx.mem.source=ctx.ws.activeSessionId;},
                target:'#frame-slider',allow:['#trajectory-panel',{viewport:true}],scrim:'light',
                body: L(() => `<p>Right-click a timeline marker and choose ${controlName('Copy frame … to new tab')}. The number in the menu tells you which frame you picked.</p><p>To copy the frame you are looking at, right-click the viewport instead.</p>`,
                    () => `<p>타임라인에서 원하는 프레임의 점을 오른쪽 클릭하고 ${controlName('Copy frame … to new tab', '을')} 선택하세요. 메뉴에 표시된 숫자가 복사할 프레임 번호입니다.</p><p>지금 보고 있는 구조를 그대로 복사하려면 뷰포트에서 오른쪽 클릭하세요.</p>`),
                doneText: L('You can add or remove atoms in the copy without changing the trajectory.', '새 탭에서는 원본 궤적을 유지한 채 원자를 추가하거나 지울 수 있습니다.'),
                done:ctx=>ctx.ws.activeSessionId!==ctx.mem.source && hasMovie(tabApp(ctx,ctx.mem.source))
                    && ctx.app?.loadedFrameCount()===1 && ctx.app.state.atoms.positions.length===60,
                showMe:async ctx=>{
                    const rail=ctx.$('#frame-slider');
                    await ctx.point(rail);
                    const r=rail.getBoundingClientRect();
                    rail.dispatchEvent(new ctx.win.MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:r.left+r.width/2,clientY:r.top+r.height/2}));
                    await ctx.click('[data-command="copy-frame"]');
                    await ctx.until(()=>ctx.ws.activeSessionId!==ctx.mem.source); await ctx.ready();
                },
            },
        ],
    },

    /* -------------------------------------------------- 5. Save & export */
    {
        id: 'export', group: 'basics', title: L('Lighting, rendering & saving', '조명, 렌더링, 저장'), short: L('Export', '내보내기'),
        lead: L('Set up a figure of the oxide surface. You can inspect the structure from another angle without losing the shot.', '산화물 표면을 그림으로 저장합니다. 원하는 구도를 잡은 뒤 다른 각도에서도 구조를 살펴봅니다.'),
        intro: L(['Aim the light and frame the slab', 'Compare two ways to set the image scale', 'Choose an image, project or HTML file'],
            ['빛의 방향과 카메라 구도 맞추기', '이미지 배율을 정하는 두 방식 비교하기', '그림, 프로젝트, HTML 중 저장 형식 고르기']),
        sampleNote: L('the Cu₂O/Cu(111) slab with the substrate already labelled Cu_sub', '기판에 Cu_sub 레이블을 미리 붙인 Cu₂O/Cu(111) 슬래브'),
        steps: [
            {
                id: 'sun-shadow', title: L('Show the Sun and its target', '태양광 켜고 방향 핸들 표시하기'),
                phase: lightPhase,
                body: ctx => {
                    const k = ['open','renderer','handles','ready'].indexOf(lightPhase(ctx));
                    const list = rows => `<ol class="vg-checklist">${rows.map((text,i)=>`<li ${i<k?'data-complete':i===k?'aria-current="step"':''}><b>${i<k?'✓':i+1}</b><span>${text}</span></li>`).join('')}</ol>`;
                    return L(list(['Click the shaded sphere above the viewport.',`Set ${ui('Renderer')} to ${ui('Sun + Soft Shadow')}.`,`Turn on ${ui('Direction handles')}.`]),
                        list(['뷰포트 위 구 모양 아이콘을 누르세요.',`${ui('Renderer')}에서 ${ui('Sun + Soft Shadow')}를 고르세요.`,`${ui('Direction handles')}를 켜세요.`]));
                },
                target: ctx => ({ open:'#btn-lighting-toggle', renderer:'#lighting-mode', handles:'#chk-sun-gizmo' })[lightPhase(ctx)],
                allow: ['#lighting-card', {viewport:true}], scrim:'light', observe:true,
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    await ctx.apply({display:{lightingMode:'modeling', sunGizmo:false,
                        sunPosition:[14,2,16], sunTarget:[6,10,9]}});
                    ctx.app.syncLightingControls(ctx.app.state.display,{force:true});
                    ctx.closePopovers();
                },
                done: ctx => lightPhase(ctx) === 'ready',
                onComplete: ctx => ctx.closePopovers(),
                doneText: L('The line runs from the Sun to the teal target.', '광원에서 청록색 마름모 쪽으로 빛이 비칩니다.'),
                showMe: async ctx => {
                    if (!lightingCardOpen(ctx)) await ctx.click('#btn-lighting-toggle');
                    if (lightingMode(ctx) !== 'studio-shadow') await ctx.setValue('#lighting-mode', 'studio-shadow');
                    if (!ctx.app.state.display.sunGizmo) await ctx.click('#chk-sun-gizmo');
                },
            },
            {
                id: 'sun-move', title: L('Aim the Sun', '태양광 방향 바꾸기'),
                phase: ctx => ctx.app?.state.sunSelected || 'pick',
                body: ctx => ctx.app?.state.sunSelected
                    ? L('<p>Press <kbd>R</kbd> and move the pointer to turn the light around its source. Click to confirm and watch the shadows move.</p><p>Select the teal diamond and press <kbd>G</kbd> to move the target and change the direction. Select the Sun and press <kbd>G</kbd> to move both handles together, keeping the direction.</p>',
                        '<p><kbd>R</kbd>을 누르고 마우스를 움직여 빛의 방향을 돌리세요. 클릭해서 확정한 뒤 그림자가 어떻게 달라졌는지 살펴보세요.</p><p>청록색 다이아몬드(목표점)를 선택하고 <kbd>G</kbd>로 옮기면 빛이 향하는 방향이 달라집니다. 해 모양(광원)을 선택하고 <kbd>G</kbd>를 누르면 두 점이 함께 이동해 방향은 유지됩니다.</p>')
                    : L('<p>The Sun icon marks the light source. Select the <b>teal diamond</b> at the other end of the line to aim the light.</p>',
                        '<p>해 모양은 광원이고, 선 끝의 청록색 다이아몬드는 빛이 향하는 목표점입니다. 다이아몬드를 클릭하세요.</p>'),
                target: ctx => ctx.app?.state.sunSelected ? {viewport:true} : sunTarget(ctx),
                allow: [{viewport:true},'#tool-move','#tool-rotate'], scrim:'none', observe:true,
                needs:[SUN_NEED],
                shortcut: L('G move · R rotate · Esc cancel. You can also drag with the Move or Rotate tool.', 'G 이동 · R 회전 · Esc 취소. 왼쪽 이동 또는 회전 도구를 선택해 드래그해도 됩니다.'),
                setup: async ctx => {
                    const app = await cu2oStyled(ctx);
                    if (fresh(ctx)) {
                        await sideView(ctx);
                        await ctx.apply({display:{sunPosition:[14,2,16],sunTarget:[6,10,9]}});
                        app.syncLightingControls(app.state.display,{force:true});
                    }
                    await setLighting(ctx,'studio-shadow');
                    if (!app.state.display.sunGizmo) ctx.click('#chk-sun-gizmo');
                    ctx.closePopovers();
                    app.setSunSelected(false);
                    ctx.mem.start = lightPose(ctx);
                },
                done: ctx => ctx.app.transform.mode === 'IDLE' && lightPose(ctx).some((v,i) => Math.abs(v-ctx.mem.start[i]) > 1e-5),
                doneText: L('Check which side of the atoms falls into shadow.', '각 원자의 어느 쪽에 그림자가 생겼는지 보세요.'),
                showMe: async ctx => {
                    if (!ctx.app.state.sunSelected) {
                        await ctx.point(sunTarget(ctx));
                        ctx.app.setSunSelected('target');
                    }
                    await ctx.click('#tool-rotate');
                    await ctx.dragTool({viewport:true},'z',-100,-92);
                },
            },
            {
                id: 'camera-view', title: L('Look through the render camera', '렌더 카메라로 보기'),
                body: L(() => `<p>Click the camera icon above the viewport. Check where the bright rectangle cuts across the slab. Its edges mark the limits of the image.</p>`,
                    () => `<p>뷰포트 위의 카메라 아이콘을 누르세요. 밝은 사각형이 slab의 어느 부분까지 감싸는지 보세요. 그 안이 이미지에 담깁니다.</p>`),
                target: '#btn-render-area-from-view',
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    if (ctx.app.state.display.sunGizmo) ctx.click('#chk-sun-gizmo');
                    if (fresh(ctx) && ctx.app.state.exportPreviewEnabled) ctx.app.setRenderAreaVisible?.(false);
                },
                done: ctx => Boolean(ctx.app?.state?.exportPreviewEnabled && ctx.app.cameraViewActive),
                doneText: L('Anything outside the frame will be cropped from the image.', '테두리 밖에 있는 원자는 이미지에서 잘립니다.'),
                showMe: async ctx => ctx.click('#btn-render-area-from-view'),
            },
            {
                id: 'frame-shot', title: L('Find the camera frame from the side', '옆에서 카메라 구도 확인하기'), wide: true,
                phase: ctx => (ctx.app?.cameraViewActive ? 'in' : 'out'),
                body: L(ctx => ctx.app?.cameraViewActive === false && ctx.mem.left
                    ? `<p>The outline marks the plane of the saved image. Look at which atoms fall in front of it and which lie behind it.</p><p>Click the camera button again to look through it.</p>`
                    : `<p>Drag with the middle mouse button to orbit. Watch the outline of the render plane as the structure turns. The saved camera stays in place.</p>`,
                ctx => ctx.app?.cameraViewActive === false && ctx.mem.left
                    ? `<p>테두리가 그려진 평면이 <b>렌더 영역</b>입니다. 이 평면 앞뒤에 어떤 원자들이 놓여 있는지 살펴보세요.</p><p>카메라 버튼을 다시 눌러 카메라 시점으로 돌아가세요.</p>`
                    : `<p>마우스 휠 버튼을 누른 채 드래그해 시점을 돌려 보세요. 렌더 영역의 테두리가 보입니다. 화면을 돌려도 저장할 이미지의 구도는 그대로입니다.</p>`),
                target: ctx => (ctx.mem.left ? '#btn-render-area-from-view' : { viewport: true, inset: 8 }), also: ['#export-preview-frame'],
                allow: { viewport: true }, scrim: 'none', place: 'corner', corner: 'right',
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    if (ctx.app.state.exportPreviewFollowViewport) ctx.app.setRenderCameraNavigation(false);
                    if (!ctx.app.cameraViewActive) ctx.click('#btn-render-area-from-view');
                    // Reserve enough space for the output rectangle's full diagonal.
                    // Only the viewing zoom changes. The saved camera and export
                    // dimensions must be identical after returning to camera view.
                    const app = ctx.app, renderer = app.renderer;
                    const {width, height, options} = renderer.exportPreview;
                    const rect = renderer.exportPreviewRect(width, height,
                        renderer.exportCameraSetup(width, height, options));
                    const size = renderer.containerSize();
                    const fit = .74 * Math.min(size.width, size.height) / Math.hypot(rect.width, rect.height);
                    if (fit > 0 && fit < 1 && app.cameraViewPose) {
                        renderer.camera.zoom *= fit;
                        renderer.camera.updateProjectionMatrix();
                        renderer.camera.updateMatrixWorld(true);
                        app.cameraViewPose.zoom = renderer.camera.zoom;
                        app.renderAreaPreviousView = app.currentCameraForExport();
                        app.syncImageExportPreview();
                        renderer.requestRender();
                    }
                    ctx.mem.left = false;
                    ctx.focusViewport();
                },
                done: ctx => {
                    if (ctx.app?.state?.exportPreviewEnabled && !ctx.app.cameraViewActive) ctx.mem.left = true;
                    return ctx.mem.left && ctx.app?.cameraViewActive;
                },
                doneText: L('You can inspect the back of the slab and still return to this shot.', '구조 뒷면을 살펴본 뒤에도 카메라 아이콘을 누르면 이 구도로 돌아옵니다.'),
                showMe: async ctx => {
                    if (ctx.app.cameraViewActive) await ctx.orbit();
                    await ctx.until(()=>!ctx.app.cameraViewActive,4000);
                    ctx.mem.left=true;
                    await ctx.sleep(850);
                    await ctx.click('#btn-render-area-from-view');
                },
            },
            {
                id: 'camera-lock', title: L('Make the camera follow your view', '내 시점을 따라 카메라 움직이기'), wide: true,
                body: ctx => !ctx.routeIs('export')
                    ? L(`<p>Click ${ui('Export…')} above the viewport to open the render camera settings.</p>`,`<p>뷰포트 위 ${ui('Export…')}를 눌러 렌더 카메라 설정을 여세요.</p>`)
                    : L(() => `<p>The camera has kept its world position and orientation so far. Now make it follow your view.</p>
                    <ul><li>${ui('Lock camera to viewport')}: while it is on, navigating moves the render camera itself. The frame stays on screen and follows you.</li>
                    <li>${ui('Align camera to current view')}: one click copies your current view into the camera.</li></ul>
                    <p>Turn on <b>${tr('Lock camera to viewport')}</b>, then rotate or zoom a little.</p>`,
                () => `<p>앞에서는 화면을 돌려도 카메라의 좌표와 방향이 그대로였습니다. 이번에는 카메라가 내 시점을 따라 움직이도록 해 봅니다.</p>
                    <ul><li>${ui('Lock camera to viewport')}: 켜져 있는 동안에는 화면을 움직이면 렌더 카메라 자체가 움직입니다. 테두리가 화면에 그대로 따라옵니다.</li>
                    <li>${ui('Align camera to current view')}: 한 번 누르면 현재 시점이 카메라로 복사됩니다.</li></ul>
                    <p><b>${tr('Lock camera to viewport')}</b>${pk(tr('Lock camera to viewport'), '를')} 켠 다음 조금 회전하거나 확대/축소해 보세요.</p>`),
                phase: ctx => ctx.routeIs('export') ? String(Boolean(ctx.app?.state?.exportPreviewFollowViewport)) : 'closed',
                target: ctx => !ctx.routeIs('export') ? '#editor-render' : (ctx.app?.state?.exportPreviewFollowViewport ? { viewport: true, inset: 8 } : '#btn-camera-lock-viewport'),
                also: ctx => (ctx.app?.state?.exportPreviewFollowViewport ? ['#export-preview-frame'] : ['#btn-render-area-align-view']),
                allow: ['#inspector-pane', { viewport: true }], scrim: 'light',
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    if (fresh(ctx)) {
                        if (!ctx.app.state.exportPreviewEnabled) ctx.click('#btn-render-area-from-view');
                        if (ctx.app.state.exportPreviewFollowViewport) ctx.click('#btn-camera-lock-viewport');
                    }
                    ctx.route('appearance');
                    ctx.mem.cam = null;
                },
                done: ctx => {
                    const app = ctx.app;
                    if (!app?.state?.exportPreviewFollowViewport) { ctx.mem.cam = null; return false; }
                    const sig = camSig(app);
                    if (!ctx.mem.cam) { ctx.mem.cam = sig; return false; }
                    return sig !== ctx.mem.cam;
                },
                advice: ctx => (ctx.app?.state?.exportPreviewFollowViewport && ctx.mem.cam && camSig(ctx.app) === ctx.mem.cam
                    ? L('Locked. Now rotate or zoom: the frame and the camera move together.', '잠갔습니다. 이제 회전하거나 확대/축소해 보세요. 테두리와 카메라가 함께 움직입니다.') : null),
                doneText: L('Once the composition looks right, turn off the lock to keep it.', '마음에 드는 구도에서 잠금을 풀면 카메라가 그 자리에 남습니다.'),
                showMe: async ctx => {
                    if (!ctx.routeIs('export')) await ctx.click('#editor-render');
                    if (!ctx.app.state.exportPreviewFollowViewport) await ctx.click('#btn-camera-lock-viewport');
                    await ctx.sleep(300); ctx.mem.cam = camSig(ctx.app);
                    await ctx.orbit();
                },
            },
            {
                id: 'framing', title: L('Framing: viewport or physical scale', '구도 기준: 뷰포트 또는 물리적 배율'), wide: true,
                body: L(() => `<p>Zoom once with the camera locked to the viewport. Under ${controlName('Framing')}, switch from ${controlName('Viewport')} to ${controlName('Physical scale')} and zoom again.</p><p>${controlName('Viewport')} keeps the crop when you change resolution. ${controlName('Physical scale')} keeps the number of pixels per ångström fixed, which is useful for comparing two structures side by side.</p>`,
                    () => `<p>카메라를 뷰포트에 고정한 채 한 번 확대해 보세요. ${controlName('Framing')}에서 ${controlName('Viewport')} 대신 ${controlName('Physical scale', '을')} 고르고 다시 확대하세요.</p><p>첫 설정은 해상도를 바꿔도 같은 영역을 담습니다. 두 번째 설정은 1 Å을 그리는 픽셀 수가 일정해서 두 구조를 같은 배율로 비교할 때 좋습니다.</p>`),
                target: '#renderer-framing-mode', also: ['#renderer-pixels-per-angstrom', '#image-width'], allow: ['#inspector-pane', { viewport: true }], scrim: 'light',
                needs: [routeNeed('export', { en: 'Render ▸ Renderer', ko: '렌더 ▸ 렌더러' })],
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    if (!ctx.routeIs('export')) ctx.route('export');
                    if (fresh(ctx)) {
                        if (!ctx.app.state.exportPreviewEnabled) ctx.click('#btn-render-area-from-view');
                        if (!ctx.app.state.exportPreviewFollowViewport) ctx.app.setRenderCameraNavigation(true);
                        if (ctx.$('#renderer-framing-mode')?.value !== 'viewport') ctx.setValue('#renderer-framing-mode', 'viewport');
                    }
                },
                done: ctx => ctx.$('#renderer-framing-mode')?.value === 'physical',
                observe: true,
                doneText: L('At a fixed scale, a wider image fits more of the structure.', '배율을 고정하고 이미지 폭을 늘리면 양옆에 원자가 더 들어갑니다.'),
                showMe: async ctx => {
                    await ctx.setValue('#renderer-framing-mode', 'physical'); await ctx.sleep(500);
                    const w = ctx.$('#image-width'); if (w) { await ctx.setValue(w, String(Math.round(Number(w.value || 1920) * 1.3))); }
                },
            },
            {
                id: 'export-image', title:L('Render → Image', 'Render에서 Image 열기'),
                phase: ctx => [ctx.routeIs('render-image'), ctx.visible('#inspector-tool-menu'), ctx.modalOpen()].join(),
                body: ctx => ctx.modalOpen()
                    ? L('<p>Review size, format and background. Export the image or cancel to continue.</p>', '<p>크기와 파일 형식, 배경을 확인한 뒤 내보내거나 취소하세요.</p>')
                    : ctx.routeIs('render-image') ? L(`<p>Click ${ui('Export image…')}.</p>`,`<p>오른쪽의 ${ui('Export image…')} 버튼을 누르세요.</p>`)
                    : L(`<p>Under ${ui('Render')}, open the tool menu at the top of the right panel and choose ${ui('Image')}.</p>`,`<p>오른쪽 ${ui('Render')} 패널 맨 위의 도구 이름을 누르고 목록에서 ${ui('Image')} 항목을 선택하세요.</p>`),
                target: ctx => ctx.modalOpen() ? '#modal-export-image' : ctx.routeIs('render-image') ? '#btn-export-image' :
                    ctx.visible('#inspector-tool-menu') ? '#inspector-tool-menu [data-editor-route="render-image"]' : '#inspector-tool-trigger',
                allow:['#inspector-pane','#modal-content','#inspector-tool-menu'],
                setup: async ctx => {
                    await cu2oStyled(ctx);
                    if (!ctx.app.state.exportPreviewEnabled) ctx.click('#btn-render-area-from-view');
                    ctx.route('export');
                    await ctx.until(() => ctx.visible('#inspector-tool-trigger'));
                    if (ctx.visible('#inspector-tool-menu')) ctx.click('#inspector-tool-trigger');
                },
                doneText: L('Reopen Image to make another render from the same camera.', '같은 구도로 다시 렌더링하려면 이미지 메뉴를 여세요.'),
                done: ctx => {
                    if (ctx.modalOpen() && ctx.$('#modal-export-image')) ctx.mem.saw = true;
                    return (ctx.mem.saw || !!ctx.mem.exported) && !ctx.modalOpen();
                },
                showMe: async ctx => {
                    if (!ctx.modalOpen()) {
                        if (!ctx.routeIs('render-image')) {
                            if (!ctx.visible('#inspector-tool-menu')) await ctx.click('#inspector-tool-trigger');
                            await ctx.sleep(450);
                            await ctx.click('#inspector-tool-menu [data-editor-route="render-image"]');
                            await ctx.sleep(600);
                        }
                        await ctx.click('#btn-export-image');
                    }
                    await ctx.until(() => ctx.modalOpen(),5000);
                    ctx.mem.saw = true;
                    await ctx.sleep(1600);
                    await ctx.click('#modal-close');
                },
            },
            {
                id: 'vase-html', title: L('Save a project or a structure', '프로젝트 저장과 계산용 구조 구분하기'), wide: true,
                phase: ctx => String(ctx.visible('#html-export-confirm')),
                body: L(() => `<p>Click ${controlName('Save')} above the viewport. Check the filename as you toggle the interactive viewer. Save or cancel to close the dialog.</p><p>For a calculation, export the coordinates separately. In POSCAR the Cu_sub sites appear as Cu.</p>`,
                    () => `<p>위쪽 ${controlName('Save', '를')} 누르고 인터랙티브 뷰어 옵션을 켰다 끄면서 확장자가 어떻게 바뀌는지 보세요. 저장하거나 취소해 창을 닫으세요.</p><p>계산에 쓸 좌표는 따로 내보냅니다. POSCAR에서 Cu_sub는 Cu로 기록됩니다.</p>`),
                target: ctx => (ctx.visible('#html-export-confirm') ? '#project-include-interactive-viewer' : '#editor-save'),
                also: ctx => (ctx.visible('#html-export-confirm') ? ['#html-export-confirm'] : []),
                allow: ['#modal-content'],
                setup: async ctx => { await cu2oStyled(ctx); ctx.mem.saw = false; },
                done: ctx => {
                    if (ctx.visible('#html-export-confirm')) ctx.mem.saw = true;
                    return (ctx.mem.saw || !!ctx.mem.exported) && !ctx.modalOpen();
                },
                waiting: L('Open Save, look at the .vase / .html switch, then Save or Cancel.', '저장을 열고 .vase / .html 스위치를 확인한 뒤 저장하거나 취소하세요.'),
                doneText: L('Use a .vase file to resume editing, or share an interactive .html file.', '나중에 편집할 프로젝트는 .vase로, 브라우저에서 돌려 볼 자료는 .html로 저장하세요.'),
                showMe: async ctx => {
                    await ctx.click('#editor-save');
                    await ctx.until(() => ctx.visible('#html-export-confirm'), 5000);
                    ctx.mem.saw = true;
                    const toggle = ctx.$('#project-include-interactive-viewer');
                    if (toggle) { for (let i = 0; i < 2; i++) { await ctx.sleep(800); await ctx.click(toggle); } }
                    await ctx.sleep(1000);
                    await ctx.click('#html-export-cancel');
                },
            },
        ],
    },

    /* ============================================== Advanced tools ====== */
    {
        id: 'bonds', group: 'advanced', title: L('Bonds', '결합'), short: L('Bonds', '결합'),
        lead: L('Isolate the Cu–O network in the oxide layer.', '산화물에서 Cu와 O가 어떻게 연결되는지 살펴봅니다.'),
        intro: L(['Draw contacts within a cutoff', 'Hide Cu–Cu connections and compare bond styles'],
            ['cutoff 안에 있는 원자 잇기', 'Cu–Cu를 숨기고 결합선 모양 바꾸기']),
        sampleNote: L('the Cu₂O/Cu(111) slab', 'Cu₂O/Cu(111) 슬래브'),
        steps: [
            {
                id: 'show', title: L('Show bonds', '결합 표시하기'),
                phase: ctx => [ctx.routeIs('bonding'),ctx.visible('#inspector-tool-menu')].join(),
                body: ctx => ctx.routeIs('bonding')
                    ? L(`<p>Turn on ${ui('Show Bonds')}.</p>`,`<p>${ui('Show Bonds')}를 켜세요.</p>`)
                    : L(`<p>Open the tool list under ${ui('Style')} and choose ${ui('Bonds')}.</p>`,`<p>${ui('Style')} 아래 도구 목록을 열고 ${ui('Bonds')}를 선택하세요.</p>`),
                shortcut: ctx => sc(ctx, 'B'),
                target: ctx => ctx.routeIs('bonding') ? '#chk-bonds' : routeButton(ctx,'bonding'),
                allow:['#inspector-tool-menu','#inspector-pane'],
                setup: async ctx => {
                    await cu2oBase(ctx);
                    await ctx.apply({display:{showBonds:false}});
                    ctx.route('appearance');
                },
                doneText: L('The cutoff sets the longest contact drawn for each pair.', '각 원소 쌍의 cutoff보다 먼 원자 사이에는 선이 생기지 않습니다.'),
                done: ctx => ctx.routeIs('bonding') && ctx.$('#chk-bonds')?.checked === true,
                showMe: async ctx => {
                    await demonstrateRoute(ctx,'bonding');
                    await ctx.click('#chk-bonds');
                },
            },
            {
                id: 'pairs', title: L('Set a bond cutoff for each label pair', '원소 쌍별 결합'), wide: true,
                body: L(() => `<p>In the pair table, clear the checkbox for <b>Cu–Cu</b>. Leave <b>Cu–O</b> on.</p><p>Each row has its own cutoff. You can also set a separate cutoff for a label such as Cu_sub.</p>`,
                    () => `<p>원자 쌍 목록에서 <b>Cu–Cu</b>의 체크만 풀고 <b>Cu–O</b>는 켜 두세요.</p><p>각 행에서 선을 그릴 최대 거리(cutoff)를 정합니다. Cu_sub처럼 따로 붙인 레이블에도 다른 기준을 줄 수 있습니다.</p>`),
                target: ctx => ctx.$('.pairwise-bond-row[data-pair-key="Cu-Cu"]') || '#pairwise-bond-list', also: ['#pairwise-bond-list'], allow: '#inspector-pane',
                needs: [{
                    ok: ctx => ctx.$('#chk-bonds')?.checked === true,
                    text: L('Bonds are hidden.', '결합이 숨겨져 있습니다.'), fixLabel: L('Show bonds', '결합 표시'),
                    fix: ctx => ctx.apply({ display: { showBonds: true } }),
                }],
                setup: async ctx => {
                    await cu2oBase(ctx);
                    if (!ctx.$('#chk-bonds')?.checked) await ctx.apply({ display: { showBonds: true } });
                    if (!ctx.routeIs('bonding')) ctx.route('bonding');
                    const box = ctx.$('.pairwise-bond-row[data-pair-key="Cu-Cu"] .pairwise-bond-enabled');
                    if (box && !box.checked) box.click();
                },
                done: ctx => ctx.$('.pairwise-bond-row[data-pair-key="Cu-Cu"] .pairwise-bond-enabled')?.checked === false,
                doneText: L('Follow the Cu–O links across the oxide layer.', '산화물 층을 따라 Cu와 O가 어떻게 이어지는지 보세요.'),
                showMe: async ctx => ctx.click('.pairwise-bond-row[data-pair-key="Cu-Cu"] .pairwise-bond-enabled'),
            },
            {
                id: 'style', title:L('Compare bond shapes','결합 모양 비교하기'),
                body: L(() => `<p>Under ${controlName('Style')}, switch between ${controlName('Cylinder')} and ${controlName('Flat ribbon')}. Look along a Cu–O bond that crosses the surface.</p>`,
                    () => `<p>${controlName('Style')}에서 ${controlName('Cylinder', '와')} ${controlName('Flat ribbon', '을')} 번갈아 고르세요. 표면을 가로지르는 Cu–O 결합선을 비교해 보세요.</p>`),
                target: '#bond-style', also: ['#bond-thickness', '#bond-cutoff'], allow: '#inspector-pane', scrim: 'light',
                setup: async ctx => { await cu2oBase(ctx); if (fresh(ctx)) await ctx.apply({ display: { showBonds: true } }).catch(() => {}); if (!ctx.routeIs('bonding')) ctx.route('bonding'); ctx.mem.shape=ctx.$('#bond-style').value; },
                doneText: L('Orbit the structure to see the difference in the bond profiles.', '구조를 돌려 옆에서 보면 두 표현의 차이가 잘 드러납니다.'),
                done:ctx => ctx.mem.shape && ctx.$('#bond-style')?.value !== ctx.mem.shape,
                showMe:ctx => ctx.setValue('#bond-style',ctx.mem.shape==='flat'?'cylinder':'flat'),
            },
        ],
    },
    {
        id: 'supercell', group: 'advanced', title: L('Supercell & replica selection', '슈퍼셀과 복제본 선택'), short: L('Supercell', '슈퍼셀'),
        lead: L('Four copies of the surface can represent one cell or four independently editable regions.', '화면에 같은 표면이 네 번 보일 때 원자 하나를 옮기면 몇 군데가 바뀔까요?'),
        intro: L(['Repeat the cell along a and b', 'Compare selection in View and Edit', 'Make the supercell editable'],
            ['a와 b 방향으로 셀 반복하기', '보기와 편집 모드에서 같은 원자 선택하기', '반복한 구조를 새 셀로 만들기']),
        sampleNote: L('the Cu₂O/Cu(111) slab, seen from the top', '위에서 본 Cu₂O/Cu(111) 슬래브'),
        steps: [
            {
                id: 'repeat', title: L('Preview a 2 × 2 × 1 supercell', '2 × 2 × 1 슈퍼셀 미리 보기'),
                body: L(() => `<p>Set the repeat counts to <b>2, 2, 1</b>. This doubles the surface along a and b while keeping one slab along c.</p>`,
                    () => `<p>반복 횟수를 왼쪽부터 <b>2, 2, 1</b>로 정하세요. 표면은 a와 b 방향으로 두 배씩 넓어지고 c 방향에는 slab이 하나만 남습니다.</p>`),
                shortcut: L(ctx => `Shortcut: ${sc(ctx, 'B', true)}`, ctx => `단축키: ${sc(ctx, 'B', true)}`),
                target: '.supercell-row .num-group', allow: '#inspector-pane',
                setup: async ctx => {
                    await cu2oBase(ctx, { mode: 'view' });
                    if (fresh(ctx)) {
                        await ctx.apply({ display: { supercell: [1, 1, 1] } }).catch(() => {});
                        await ctx.apply({ camera: { axis: '+Z', fit: 'structure' } }).catch(() => {});
                        ctx.select([]);
                    }
                    ctx.route('cell-replication');
                },
                done: ctx => { const s = ctx.app?.state?.display?.supercell || []; return s[0] === 2 && s[1] === 2 && s[2] === 1; },
                doneText: L('The preview contains four tiles. The file still describes one cell.', '지금은 원래 셀 하나를 화면에 네 번 표시한 상태입니다.'),
                showMe: async ctx => {
                    await ctx.setValue('#super-x', '2');
                    await ctx.setValue('#super-y', '2');
                },
            },
            {
                id: 'view-pick', title: L('Select one periodic image', '보기 전용: 복제본은 각각의 원자'), wide: true,
                body: L(() => `<p>In ${controlName('View only')}, pick a corner atom in any one of the four cells. Look for its outline in the other three cells.</p>`,
                    () => `<p>${controlName('View only')} 모드에서 셀 하나를 골라 모서리 근처의 원자를 클릭하세요. 다른 세 곳에도 선택 표시가 생기는지 보세요.</p>`),
                target: { viewport: true, inset: 8 }, scrim: 'none', place: 'corner', corner: 'right', arrow: false,
                needs: [{
                    ok: ctx => ctx.app?.state?.vizOnly === true,
                    text: L(() => `This step is about ${tr('View only')}.`, () => `이 단계는 ${tr('View only')} 모드에 관한 것입니다.`),
                    fixLabel: L(() => tr('View only'), () => tr('View only')), fix: ctx => ctx.mode('view'),
                }, {
                    ok: ctx => (ctx.app?.state?.display?.supercell || [1])[0] >= 2,
                    text: L('The cell is not repeated.', '셀이 반복되어 있지 않습니다.'), fixLabel: L('Repeat 2 × 2', '2 × 2로 반복'),
                    fix: ctx => ctx.apply({ display: { supercell: [2, 2, 1] } }),
                }],
                setup: async ctx => {
                    await cu2oBase(ctx, { mode: 'view' });
                    if (fresh(ctx) || !(ctx.app.state.display.supercell?.[0] >= 2)) {
                        await ctx.apply({ display: { supercell: [2, 2, 1] } });
                        await ctx.apply({ camera: { axis: '+Z', fit: 'structure' } });
                    }
                    ctx.select([]); ctx.focusViewport();
                },
                done: ctx => (ctx.app?.state?.replicaSelected?.size || 0) > 0,
                doneText: L('Use this mode to measure a distance across a cell boundary.', '셀 경계를 가로지르는 거리는 이 모드에서 양쪽 원자를 직접 짚어 재면 됩니다.'),
                showMe: async ctx => {
                    const ref = {index:200, cellOffset:[1,1,0]};
                    await ctx.point({atoms:[{...ref,kind:'replica'}]});
                    await ctx.apply({ selection: { clear: true, references: [ref] } });
                },
            },
            {
                id: 'edit-pick', title: L('Select an atom in Edit mode','편집 모드에서 같은 원자 찾기'),
                phase: editing,
                body: ctx => !editing(ctx)
                    ? L(() => `<p>Click ${ui('Edit structure')} to compare how selection works when you edit the original cell.</p>`,
                        () => `<p>${ui('Edit structure')} 버튼을 누르세요. 편집할 때 복제본을 선택하면 무엇이 달라지는지 확인해 보겠습니다.</p>`)
                    : L('<p>Click an atom in any copy. The original and all its images light up together. Moving the original moves all its images.</p>',
                        '<p>복제본의 원자 하나를 클릭하세요. 원본과 모든 복제본에 표시가 함께 생깁니다. 원본을 옮기면 복제본도 같이 움직입니다.</p>'),
                target: ctx => editing(ctx) ? {viewport:true,inset:8} : editSwitch,
                allow:{viewport:true}, scrim:'none', place:'corner', corner:'right',
                setup:async ctx => {
                    await cu2oBase(ctx,{mode:'view'});
                    if (fresh(ctx)) await ctx.apply({display:{supercell:[2,2,1]}, camera:{axis:'+Z',fit:'structure'}});
                    ctx.select([]);
                    ctx.focusViewport();
                },
                done:ctx => editing(ctx) && ctx.app.state.selected?.size > 0,
                doneText: L('Moving this atom would move all four images together.', '한 곳을 옮기면 나머지 세 곳도 따라 움직입니다.'),
                showMe:async ctx => {
                    await enableEditing(ctx);
                    const index = ctx.app.state.atoms.positions.findIndex((_,i) => ctx.engine.projectAtoms([i],10).length);
                    await ctx.select([index]);
                },
            },
            {
                id: 'make-real', title:L('Make the repeated cell editable','반복 미리보기를 실제 셀로 만들기'),
                body: L(() => `<p>Click ${controlName('Set Supercell as Cell')}. Check the atom count before you try selecting the same site again.</p>`,
                    () => `<p>${controlName('Set Supercell as Cell', '을')} 누르세요. 원자 수가 몇 개로 바뀌었는지 보고 아까 고른 자리를 다시 클릭해 보세요.</p>`),
                target:'#btn-set-supercell',allow:'#inspector-pane',scrim:'light',observe:true,
                setup:async ctx=>{
                    const app=await ctx.sample(SAMPLES.cu2o,{mode:'edit',fresh:fresh(ctx)});
                    ctx.mem.baseCount=app.state.atoms.positions.length;
                    await ctx.apply({display:{supercell:[2,2,1]}});
                    ctx.route('cell-replication');
                },
                done:ctx=>ctx.app.state.atoms.positions.length===4*ctx.mem.baseCount && ctx.app.state.display.supercell.every(n=>n===1),
                // Do not reuse the enlarged sample if the learner goes back.
                onComplete:ctx=>ctx.engine.samples.delete(ctx.app.sessionId),
                doneText: L(ctx => `Each of the ${ctx.mem.baseCount*4} sites now has its own index.`, ctx => `이제 원자 ${ctx.mem.baseCount*4}개에 각각 인덱스가 부여됩니다.`),
                showMe:async ctx=>{
                    await ctx.click('#btn-set-supercell');
                    await ctx.until(()=>ctx.app.state.atoms.positions.length===ctx.mem.baseCount*4);
                },
            },
        ],
    },
    {
        id: 'overlay', group: 'advanced', title: L('Several structures in one viewport', '한 뷰포트에 여러 구조'), short: L('Overlay', '오버레이'),
        lead: L('Place the saved CO structure over Cu(111) to check its adsorption site.', 'Cu(111) 위에 CO 구조를 겹쳐 흡착 자리를 확인합니다.'),
        intro: L(['Load a .vase file as an overlay', 'Hide and restore the adsorbate'],
            ['.vase 파일을 overlay로 불러오기', '흡착 분자만 숨겼다가 다시 표시하기']),
        sampleNote: L('a clean Cu(111) slab and a CO molecule saved as .vase', '깨끗한 Cu(111) 슬래브와 .vase로 저장한 CO 분자'),
        steps: [
            {
                id: 'drop-vase', title: L('Add CO as an overlay', 'CO를 오버레이로 추가하기'), wide:true,
                phase: ctx => ctx.visible('#overlay-confirm') ? 'offset' : ctx.modalOpen() ? 'choose' : 'drop',
                body: ctx => ctx.visible('#overlay-confirm')
                    ? L(`<p>The suggested offset puts CO beside the slab. Replace <b>X, Y and Z with 0</b> to use its saved adsorption site, then click ${ui('Add as Overlay')}.</p>`,
                        `<p>처음 표시되는 값은 두 구조를 나란히 놓기 위한 자동 오프셋입니다. 저장된 흡착 위치를 사용하려면 <b>X, Y, Z에 각각 0을 입력</b>하고 ${ui('Add as Overlay')} 버튼을 누르세요.</p>`)
                    : ctx.modalOpen() ? L(() => `<p>Select ${controlName('Add as Overlay')} and confirm to set the offset.</p>`,() => `<p>${controlName('Add as Overlay', '를')} 선택하고 확인 버튼을 눌러 위치를 설정하세요.</p>`)
                    : L(() => `<p>Drop <b>CO_adsorbate.vase</b> onto the slab and choose ${controlName('Add as Overlay')}.</p>`, () => `<p><b>CO_adsorbate.vase</b>를 슬래브 위에 끌어 놓은 뒤 ${controlName('Add as Overlay', '를')} 선택하세요.</p>`),
                target: ctx => ctx.visible('#overlay-confirm') ? '.overlay-offsets' : ctx.modalOpen() ? ctx.$('input[value="overlay"]')?.closest('label') || '#modal-content'
                    : ctx.engine.explorer?.rowRect('CO_adsorbate.vase') ? { rect:ctx.engine.explorer.rowRect('CO_adsorbate.vase') } : null,
                also: ctx => ctx.visible('#overlay-confirm') ? ['#overlay-confirm'] : ['#open-file-confirm'],
                allow: ['#modal-content',{ viewport:true }],
                setup: async ctx => {
                    ctx.closeModal();
                    await ctx.sample(SAMPLES.slab, { mode: 'view', fresh: overlayCount(ctx) > 0 });
                    await sideView(ctx);
                    ctx.explorer({ files: [{ name: 'CO_adsorbate.vase', type: 'v_ase project', size: 1330 }, { name: 'Cu111_slab.traj', type: 'ASE trajectory', size: 7650 }] });
                },
                done: ctx => overlayCount(ctx) > 0 && !ctx.modalOpen(),
                doneText: L('Find CO in the Overlays list. Its atoms belong to the second file.', '왼쪽 목록에서 CO를 따로 숨길 수 있습니다. Cu와 CO는 각각의 파일에 속합니다.'),
                showMe: async ctx => {
                    if (!ctx.modalOpen()) await ctx.dragFiles(['CO_adsorbate.vase']);
                    await ctx.until(() => ctx.modalOpen(),6000);
                    if (!ctx.visible('#overlay-confirm')) {
                        const radio = ctx.$('input[value="overlay"]');
                        if (radio) await ctx.click(radio.closest('label') || radio);
                        await ctx.click(ctx.visible('#open-file-confirm') ? '#open-file-confirm' : '#open-batch-confirm');
                        await ctx.until(() => ctx.visible('#overlay-confirm') || overlayCount(ctx) > 0,8000);
                    }
                    if (overlayCount(ctx)) return;
                    for (const input of ctx.doc.querySelectorAll('.overlay-offsets input')) {
                        if (Number(input.value)) await ctx.setValue(input,'0');
                    }
                    await ctx.click('#overlay-confirm');
                },
            },
            {
                id: 'scene', title:L('Hide the CO overlay','CO 원자만 숨기고 다시 표시하기'),
                phase:ctx=>ctx.mem.hidden,
                body:ctx=>ctx.mem.hidden
                    ? L('<p>Click the same eye again to bring CO back. The Cu slab is unchanged. Bonds and the unit cell also have separate switches.</p>',
                        '<p>같은 눈 아이콘을 다시 눌러 CO를 표시하세요. 기판은 그대로입니다. 결합과 셀도 따로 켜고 끌 수 있습니다.</p>')
                    : L(() => `<p>Under ${controlName('Overlays → CO_adsorbate.vase')}, click the eye beside ${controlName('Atoms')}. Watch which atoms disappear.</p>`,
                        () => `<p>왼쪽 ${controlName('Overlays → CO_adsorbate.vase')} 아래 ${controlName('Atoms')} 행의 눈 아이콘을 누르세요. 어떤 원자가 사라지는지 확인하세요.</p>`),
                target:{top:overlayAtomEye},allow:{top:'#workspace-scene-navigator'},scrim:'light',observe:true,
                doneText: L('Toggle the eye to compare the adsorption site with and without CO.', '눈 아이콘을 눌러 CO가 있을 때와 없을 때의 흡착 자리를 비교해 보세요.'),
                done:ctx=>{
                    const row=ctx.app?.structureOverlays?.()[0];
                    if (!row) return false;
                    if (row.display.showAtoms===false) ctx.mem.hidden=true;
                    return ctx.mem.hidden && row.display.showAtoms!==false;
                },
                showMe:async ctx=>{
                    if (!ctx.mem.hidden) {
                        await ctx.click(document.querySelector(overlayAtomEye));
                        await ctx.until(()=>ctx.mem.hidden);
                        await ctx.sleep(550);
                    }
                    await ctx.click(document.querySelector(overlayAtomEye));
                },
                setup: async ctx => {
                    ctx.closeExplorer();
                    if (overlayCount(ctx) === 0) {
                        ctx.closeModal();
                        const app = await ctx.sample(SAMPLES.slab, { mode: 'view', fresh: true });
                        const file = await ctx.fetchSample('CO_adsorbate.vase');
                        // Resolves only after the offset dialog is confirmed.
                        const added = Promise.resolve(app.addStructureOverlay?.(file)).catch(() => {});
                        await ctx.until(() => ctx.visible('#overlay-confirm'), 6000);
                        for (const input of ctx.doc.querySelectorAll('.overlay-offsets input')) {
                            input.value = '0';
                            input.dispatchEvent(new ctx.win.Event('input', {bubbles:true}));
                        }
                        ctx.click('#overlay-confirm');
                        await Promise.race([added, ctx.sleep(6000)]);
                    }
                    ctx.ws.setNavigatorCollapsed?.(false, false);
                    await ctx.until(()=>document.querySelector(overlayAtomEye),6000);
                    document.querySelector('#workspace-scene-list .scene-overlays').open=true;
                    document.querySelector('#workspace-scene-list [data-scene-id^="structure:"] .scene-disclosure[aria-expanded="false"]')?.click();
                    document.querySelector(overlayAtomEye).scrollIntoView({block:'nearest'});
                },
            },
        ],
    },
    {
        id: 'rdf', group: 'advanced', title: L('RDF graph', 'RDF 그래프'), short: 'RDF',
        lead: L('How far apart are neighboring atoms in Cu–Zr glass?', 'Cu–Zr 금속 유리에서 가장 가까운 이웃은 어느 정도 떨어져 있을까요?'),
        intro: L(['Plot the radial distribution function (RDF)', 'Place the graph beside the structure'],
            ['방사 분포 함수(RDF) 그리기', '그래프를 구조 옆으로 옮기기']),
        sampleNote: L('a 900-atom CuZr metallic glass', '원자 900개짜리 CuZr 금속 유리'),
        steps: [
            {
                id: 'calculate', title: L('Calculate the RDF', 'RDF 계산하기'),
                phase: ctx => [ctx.doc?.body.dataset.workbench,ctx.routeIs('rdf'),ctx.visible('#inspector-tool-menu')].join(),
                body: ctx => ctx.doc?.body.dataset.workbench !== 'analyze'
                    ? L(`<p>Click ${ui('Analyze')} above the right panel.</p>`,`<p>오른쪽 패널 위 ${ui('Analyze')}를 누르세요.</p>`)
                    : ctx.routeIs('rdf') ? L(`<p>Check cutoff, bins and pair, then click ${ui('Calculate & Plot')}.</p>`,
                        `<p>컷오프, 구간 수, 원소 쌍을 확인하고 ${ui('Calculate & Plot')}을 누르세요.</p>`)
                    : L('<p>Choose Radial / Pair Distribution from the tool list.</p>','<p>도구 목록에서 Radial / Pair Distribution을 고르세요.</p>'),
                target: ctx => ctx.doc?.body.dataset.workbench !== 'analyze' ? '#workbench-tabs [data-workbench="analyze"]'
                    : ctx.routeIs('rdf') ? '#btn-rdf-calculate' : routeButton(ctx,'rdf'),
                allow:['#inspector-pane','#inspector-tool-menu'],
                setup: async ctx => { await ctx.sample(SAMPLES.glass, { mode:'view' }); ctx.route('appearance'); },
                done: ctx => ctx.routeIs('rdf') && Boolean(ctx.app?.state?.rdfResult),
                doneText: L('Read the position of the first peak to estimate the nearest-neighbor distance.', '첫 번째 피크의 가로축 값을 읽으면 가장 가까운 이웃까지의 거리를 가늠할 수 있습니다.'),
                showMe: async ctx => {
                    if (ctx.doc.body.dataset.workbench !== 'analyze') await ctx.click('#workbench-tabs [data-workbench="analyze"]');
                    await demonstrateRoute(ctx,'rdf');
                    await ctx.click('#btn-rdf-calculate');
                },
            },
            {
                id: 'float', title: L('Move the graph into the viewport', '그래프를 뷰포트로 옮기기'),
                body: L(() => `<p>Click ${controlName('Move graph to viewport')}. Drag the title bar to place the RDF next to the glass. Drag a corner to resize it before exporting the figure.</p>`,
                    () => `<p>${controlName('Move graph to viewport', '를')} 누르세요. 그래프 제목을 끌어 Cu–Zr 구조 옆에 놓고 모서리를 잡아 크기를 맞추세요.</p>`),
                target: '#btn-analysis-float', allow: ['#analysis-drawer', '#analysis-floating'],
                setup: async ctx => {
                    await ctx.sample(SAMPLES.glass, { mode: 'view' });
                    if (!ctx.app.state.rdfResult) { ctx.route('rdf'); await ctx.apply({ operation: { name: 'calculate-rdf', cutoff: 8, bins: 300, pairMode: 'all' } }); }
                    if (fresh(ctx)) await ctx.apply({ display: { analysisPlots: { rdf: { placement: 'drawer' } } } }).catch(() => {});
                    await ctx.until(() => ctx.visible('#btn-analysis-float') || ctx.visible('#analysis-floating'), 6000).catch(() => {});
                },
                done: ctx => ctx.app?.state?.display?.analysisPlots?.rdf?.placement === 'viewport' && ctx.visible('#analysis-floating'),
                doneText: L('Move the plot clear of the atoms you want to show in the exported image.', '이미지를 내보낼 때 필요한 원자가 가려지지 않도록 그래프를 옮기세요.'),
                observe:true,
                showMe: async ctx => ctx.click('#btn-analysis-float'),
            },
        ],
    },
    {
        id: 'lammps', group: 'advanced',short:'LAMMPS',title:L('From a LAMMPS dump to a partial RDF','LAMMPS dump에서 부분 RDF까지'),
        lead:L('Which oxygen atoms carry the extra mass?', '질량을 달리 설정한 산소는 어느 type일까요?'),
        intro:L(['Attach a data file by atom ID','Compare neighbors by atom type'],['Atom ID로 data 파일 연결하기','Atom type별 이웃 비교하기']),
        sampleNote:L('a synthetic 11-frame trajectory and its data file','예제용 11프레임 궤적과 data 파일'),
        steps:[
            {
                id: 'open',title:L('Open the dump on its own','Dump만 열어 보기'),
                body:L('<p>Drag <b>sample.lammpstrj</b> into the viewport. Choose Read from file and View, then click Open.</p>','<p><b>sample.lammpstrj</b>를 뷰포트로 끌어오세요. Read from file과 View를 고르고 Open을 누르세요.</p>'),
                setup:async ctx=>{ctx.closeModal();await ctx.engine.ensureBlank();lmFile(ctx,dumpName);},
                target:ctx=>fileTarget(ctx,dumpName),allow:lmAllow,scrim:'light',done:dumpReady,
                doneText:L('The dump lists three type IDs. We still need their elements and the length unit.','숫자 1, 2, 3은 type ID입니다. 원소와 길이 단위는 아직 알 수 없습니다.'),
                showMe:ctx=>dropSample(ctx,dumpName)
            },
            {
                id: 'units',title:L('Set the simulation units','시뮬레이션 단위 지정하기'),
                body:L('<p>The input for this example says <b>units metal</b>. Choose metal in the RDF panel and click Apply. For your own dump, check the input script first.</p>','<p>예제 계산의 입력 파일에 <b>units metal</b>이 있습니다. RDF 패널에서 metal을 고르고 Apply를 누르세요. 다른 궤적을 분석할 때는 해당 계산의 입력 파일을 먼저 확인하세요.</p>'),
                setup:ctx=>lmBase(ctx,false),allow:lmAllow,target:ctx=>ctx.$('#rdf-lm-unit')?.value==='metal'?'#rdf-lm-apply':'#rdf-lm-unit',
                done:ctx=>!ctx.app?.lammpsUnitsTask && lmMeta(ctx).lammps_units==='metal',showMe:lmUnit,
                doneText:L('Distances are now in ångströms. The total RDF needs no element names.','이제 거리 단위는 Å입니다. 전체 RDF는 원소를 몰라도 계산할 수 있습니다.')
            },
            {
                id: 'attach',title:L('Drop the companion data file','Data 파일 연결하기'),
                body:L('<p>Drag <b>system.data</b> onto the structure. Choose Attach LAMMPS data and continue to the preview.</p>','<p>열어 둔 구조 위로 <b>system.data</b>를 끌어오세요. Attach LAMMPS data를 선택하고 Continue를 눌러 두 파일을 대조하세요.</p>'),
                setup:async ctx=>{await lmBase(ctx);if(!ctx.$('#lm-settings'))lmFile(ctx,dataName);},
                target:ctx=>ctx.visible('#lm-settings')?'#lm-validation':fileTarget(ctx,dataName),allow:lmAllow,scrim:'light',
                done:ctx=>ctx.visible('#lm-apply:enabled'),showMe:ctx=>dropSample(ctx,dataName),
                doneText:L('All 128 IDs match. Positions and cell vectors still come from each dump frame.','원자 128개의 ID가 모두 일치합니다. 좌표와 셀은 각 프레임의 값을 그대로 씁니다.')
            },
            {
                id:'types',title:L('Label both oxygen types','두 산소 type에 이름 붙이기'),
                setup:lmEdit,leave:ctx=>ctx.mem.cleanup?.(),allow:['#lm-settings'],target:lmTarget,
                phase:ctx=>lmChecks(ctx).join(),
                body:ctx=>{
                    const checks=lmChecks(ctx), current=checks.indexOf(false);
                    const items=ko(ctx) ? [
                        'Type 2의 Label <b>2</b>를 <b>O_light</b>로 바꾸세요.',
                        'Type 3은 <b>500 u</b>를 유지하고 Label을 <b>O_heavy</b>로 바꾸세요.',
                        '원자 질량과 유형·원소를 선택하고 <b>11개 프레임에 적용</b>을 누르세요.'
                    ] : [
                        'Replace <b>2</b> in the Type 2 Label field with <b>O_light</b>.',
                        'Keep Type 3 at <b>500 u</b> and change its Label to <b>O_heavy</b>.',
                        'Check <b>Atomic masses</b> and <b>Atom types and elements</b>, then click <b>Apply to all 11 frames</b>.'
                    ];
                    const source=ko(ctx)?'원본(Source) 열을 보세요. Masses 주석에 따르면 Type 2와 3은 모두 산소입니다.'
                        :'Source shows Masses comment. Both oxygen assignments come from comments in the data file.';
                    return `<p>${source}</p><ol class="vg-checklist">${items.map((item,i)=>
                        `<li ${checks[i]?'data-complete':current===i?'aria-current="step"':''}><b>${checks[i]?'✓':i+1}</b><span>${item}</span></li>`).join('')}</ol>`;
                },
                needs:[{ok:ctx=>ctx.visible('#lm-settings')||lmChecks(ctx)[2],
                    text:L('Reopen the table to finish the checklist.','설정창을 다시 열어 남은 항목을 확인하세요.'),
                    fixLabel:L('Reopen','다시 열기'),fix:lmEdit}],
                done:ctx=>lmChecks(ctx)[2],showMe:lmDemo,
                doneText:L('All 11 frames now use the new labels. The type IDs are unchanged.','11개 프레임에 새 Label을 적용했습니다. 원본 type ID는 그대로입니다.')
            },
            {
                id: 'partial',title:L('Separate the two oxygen types','산소 두 종류의 RDF 비교하기'),
                body:L('<p>Choose <b>Atom type</b> and <b>All frames</b>, then Calculate &amp; Plot. To compare with the example rerun, use LAMMPS normalization, 5.79 Å, 58 bins and coordination numbers.</p>','<p><b>Atom type</b>과 <b>All frames</b>를 고르고 Calculate &amp; Plot을 누르세요. 예제의 LAMMPS 결과와 대조하려면 LAMMPS 정규화, 5.79 Å, 58 bins를 쓰고 배위수를 켜세요.</p>'),
                setup:lmAttached,allow:lmAllow,target:ctx=>ctx.$('#rdf-group')?.value!=='type'?'#rdf-group':ctx.$('#rdf-scope')?.value!=='all'?'#rdf-scope':'#btn-rdf-calculate',
                done:partial,showMe:lmRdf,doneText:L('Compare 1|2 with 1|3. Each frame contributes equally even as the box expands.','1|2와 1|3을 비교해 보세요. 셀이 커져도 각 프레임이 평균에 기여하는 비중은 같습니다.')
            },
            {
                id: 'export',title:L('Save the pair curves','원자 쌍별 데이터 저장하기'),
                body:L('<p>Click the download icon on the graph to save the curves as CSV. Show me prepares the CSV in memory so you can inspect it before saving.</p>','<p>그래프의 다운로드 아이콘을 누르면 곡선별 데이터를 CSV로 저장할 수 있습니다. 시연에서는 파일을 쓰기 전에 CSV 내용을 미리 보여 줍니다.</p>'),
                setup:async ctx=>{await lmAttached(ctx);if(!partial(ctx))await lmRdf(ctx);ctx.mem.before=ctx.app.lastRdfExport;},
                target:lmExport,allow:['#btn-analysis-export','#btn-analysis-floating-export','#analysis-floating'],
                done:ctx=>!!ctx.mem.exported||!!ctx.mem.csv||ctx.app?.lastRdfExport!==ctx.mem.before,
                doneText:L('The first column is the bin center. Read coordination at the outer edge of that bin.','첫 열은 각 구간의 중심 거리입니다. 배위수는 그 구간의 바깥쪽 경계까지 센 값입니다.'),
                showMe:async ctx=>{
                    const blob=await ctx.app.api.exportRdfCsv(ctx.app.rdfOptions());
                    const rows=(await blob.text()).trim().split('\n');
                    if(rows.length<2)throw Error('Missing pair data');
                    ctx.mem.csv=true;ctx.app.toast(rows[0].slice(0,100),'info');await ctx.sleep(850);
                }
            }
        ]
    },

    {
        id: 'planar', group: 'advanced', title: L('Planar average of a grid', '격자 데이터의 평면 평균'), short: L('Planar avg', '평면 평균'),
        lead: L('Find the vacuum region in the potential profile of Cu(111).', 'Cu(111)의 전위 곡선에서 진공 영역을 찾습니다.'),
        intro: L(['Average LOCPOT parallel to the surface', 'Match a point on the graph to a height in the cell'],
            ['표면과 평행한 면마다 LOCPOT 평균 내기', '그래프의 한 점이 셀에서 어느 높이인지 찾기']),
        sampleNote: L('a Cu(111) slab with its electrostatic potential (LOCPOT)', '정전기 퍼텐셜(LOCPOT)이 있는 Cu(111) 슬래브'),
        steps: [
            {
                id: 'axis', title:L('Read a potential profile through the slab','슬래브를 가로지르는 전위 읽기'),
                phase:profilePhase, narrow:true,
                place:'corner',corner:'top-right',
                target:ctx=>({open:'#volume-open-average',axis:'#density-graph-axis',loading:'#density-graph-plot',probe:plotArea})[profilePhase(ctx)],
                protect:ctx=>profilePhase(ctx)==='probe' ? ['#density-graph-plot', {atoms:[2,3],pad:30}] : [],
                scrim:'light',
                allow:['#inspector-pane','#density-dock','.density-floating'],
                body:ctx=>!profileOpen(ctx)
                    ? L(() => `<p>Under <b>${tr('Planar average')}</b>, click <b>${tr('Open planar average')}</b> to plot the Cu(111) potential.</p>`,
                        () => `<p>오른쪽 <b>${tr('Planar average')}</b>에서 <b>${tr('Open planar average')}</b> 버튼을 눌러 Cu(111)의 전위 그래프를 여세요.</p>`)
                    : profilePhase(ctx)==='axis'
                        ? L(() => `<p>Set ${controlName('Normal')} to <b>c* · (001)</b> to average over planes parallel to the surface.</p>`,
                            () => `<p>표면과 평행한 평면에서 평균을 구하려면 ${controlName('Normal', '을')} <b>c* · (001)</b>로 바꾸세요.</p>`)
                        : L(() => `<p>Move across the graph. The black line and the turquoise plane show the same height above the slab.</p><p>To average the vacuum potential, choose the shared interval in ${controlName('Vacuum level → Region')}. The two amber bands form one interval across the periodic boundary.</p>`,
                            () => `<p>그래프에서 마우스를 좌우로 움직여 보세요. 검은 세로선과 셀의 청록색 단면이 같은 높이를 가리킵니다.</p><p>진공 준위를 보려면 ${controlName('Vacuum level → Region')}에서 공유 구간을 선택하세요. 두 황색 띠는 주기 경계를 넘어 하나로 이어집니다.</p>`),
                setup:async ctx=>{
                    await ctx.sample(SAMPLES.locpot,{mode:'view',fresh:true});
                    makeProfileRoom(ctx);
                    ctx.route('volumetric',{focus:'#volume-open-average'});
                    if (!ctx.visible('#volume-open-average')) ctx.click('#volume-tool-tab-planes');
                    ctx.$('#average-category').open=true;
                },
                leave:ctx=>{ profileGraph(ctx)?.clearProbe(); ctx.mem.restoreNav?.(); },
                done:ctx=>profilePhase(ctx)==='probe' && Boolean(profileGraph(ctx).probe || profileGraph(ctx).visibleReferences().length),
                doneText: L('The broad, flat part of the curve lies in the vacuum gap.', '곡선이 길게 평평해지는 곳이 진공 영역입니다.'),
                observe:true,
                showMe:async ctx=>{
                    if (!profileOpen(ctx)) await ctx.click('#volume-open-average');
                    await ctx.until(()=>profileOpen(ctx));
                    if (profilePhase(ctx)==='axis') await useValue(ctx,'#density-graph-axis','2');
                    await ctx.until(()=>profilePhase(ctx)==='probe' && ctx.visible(plotArea));
                    for (const x of [.52,.82]) {
                        await ctx.point(plotArea,'',false,x,.4);
                        const area = ctx.$(plotArea);
                        const box = area.getBoundingClientRect();
                        area.dispatchEvent(new ctx.doc.defaultView.PointerEvent('pointermove',{
                            bubbles:true,clientX:box.left+x*box.width,clientY:box.top+.4*box.height,
                        }));
                        await ctx.sleep(800);
                    }
                    profileGraph(ctx)?.clearProbe();
                },
            },
            {
                id: 'place', title: L('Move the potential plot into the viewport', '뷰포트에 놓기'),
                body: L(() => `<p>Choose ${controlName('Move graph into viewport')}. Move the pointer across the curve and click to pin a height. To remove the marker, point at the line and click −.</p>`,
                    () => `<p>${controlName('Move graph into viewport', '를')} 누른 뒤 곡선을 따라 커서를 움직이세요. 원하는 높이에서 클릭하면 선이 고정됩니다. 표시한 선에 마우스를 올려 −를 누르면 지울 수 있습니다.</p>`),
                target: '#density-placement', allow: ['#density-dock', '.density-floating', '#inspector-pane'],
                narrow:true, place:'corner', corner:'top-right', protect:['#density-graph-plot',{atoms:[2,3],pad:30}],
                leave:ctx=>ctx.mem.restoreNav?.(),
                setup: async ctx => {
                    await ctx.sample(SAMPLES.locpot, { mode: 'view' });
                    makeProfileRoom(ctx);
                    if (ctx.app.state.display.volumetricProfile?.plot?.open !== true) {
                        ctx.route('volumetric'); ctx.click('#volume-open-average');
                        await ctx.until(() => ctx.app.state.display.volumetricProfile?.plot?.open, 6000).catch(() => {});
                    }
                },
                done: ctx => ctx.app?.state?.display?.volumetricProfile?.plot?.placement === 'viewport',
                doneText: L('Point at the curve to locate the corresponding plane in the slab.', '곡선 위로 커서를 움직이면 그 높이에 해당하는 면이 구조 위에 표시됩니다.'),
                showMe: async ctx => ctx.click('#density-placement'),
            },
        ],
    },
    {
        id: 'cdd', group: 'advanced', title: L('Charge density difference', '전하 밀도 차이'), short: 'Δn',
        lead: L('Where does electron density build up when CO binds to Cu?', 'Cu에 CO가 흡착하면 전자 밀도가 어디에서 늘어날까요?'),
        intro: L(['Identify the three CHGCAR files', 'Subtract the slab and molecule densities', 'Cut a section through C and O'],
            ['CHGCAR 파일 세 개 구분하기', 'Cu slab과 CO의 전자 밀도 빼기', 'C와 O를 지나는 단면 그리기']),
        sampleNote: L('CO adsorbed on Cu', 'Cu에 흡착한 CO'),
        steps: [
            densityChecklist(),
            {
                id: 'calculate', title:L('Subtract the two fragment densities','세 전자 밀도의 차이 계산하기'),
                phase:ctx=>[ctx.visible('#volume-difference-terms'), signReady(ctx), differenceReady(ctx)].join(),
                body:ctx=>differenceReady(ctx)
                    ? L('<p>Δn is the total electron density minus the isolated slab and molecule densities. Positive values show electron accumulation. Negative values show depletion.</p>',
                        '<p>전체 전자 밀도에서 기판과 분자의 밀도를 뺀 값이 Δn입니다. 양수는 전자가 늘어난 곳, 음수는 줄어든 곳입니다.</p>')
                    : !ctx.visible('#volume-difference-terms')
                    ? L(() => `<p>Open ${controlName('Combine')} under ${controlName('Volumetric data')}.</p>`,() => `<p>${controlName('Volumetric data')}에서 ${controlName('Combine', '을')} 누르세요.</p>`)
                    : !signReady(ctx)
                    ? L(() => `<p>Set <b>CO on Cu</b> to ${controlName('+ Add')} and both <b>Cu slab</b> and <b>CO molecule</b> to ${controlName('− Subtract')}. Set each scale to 1 and exclude any other datasets.</p>`,
                        () => `<p><b>CO on Cu</b>는 ${controlName('+ Add')}, <b>Cu slab</b>과 <b>CO molecule</b>은 ${controlName('− Subtract', '를')} 고르세요. 배율은 모두 1로 두고 다른 데이터는 제외하세요.</p>`)
                    : L(() => `<p>Check <b>CO on Cu − Cu slab − CO molecule</b>, then click ${ui('Combine datasets')}.</p>`,
                        () => `<p><b>CO on Cu − Cu slab − CO molecule</b> 식을 확인하고 ${ui('Combine datasets')} 버튼을 누르세요.</p>`),
                target:ctx=>differenceReady(ctx) ? null : !ctx.visible('#volume-difference-terms')
                    ? '#volume-tool-tab-difference' : signReady(ctx) ? '#btn-volume-difference' : '#volume-difference-terms',
                also:['#volume-combination-expression'],allow:'#inspector-pane',
                setup:async ctx=>{
                    if (!fresh(ctx)) return densitySetup(ctx,3);
                    await openCombine(ctx);
                    if (!signReady(ctx)) await setSigns(ctx,false);
                },
                doneText: L('Positive Δn marks electron accumulation. Negative Δn marks depletion.', 'Δn이 양수인 곳에서는 전자 밀도가 늘었고, 음수인 곳에서는 줄었습니다.'),
                done:differenceReady,
                showMe:async ctx => {
                    if (!ctx.visible('#volume-difference-terms')) await ctx.click('#volume-tool-tab-difference');
                    if (!signReady(ctx)) await setSigns(ctx,true);
                    await ctx.click('#btn-volume-difference');
                    await ctx.until(() => differenceReady(ctx),30000);
                }
            },
            {
                id: 'isosurface', title:L('Compare the two signs of Δn','Δn의 양·음 등밀도면 비교하기'),
                body: L(() => `<p>Move the <b>Isovalue</b> slider and release it. Which lobes near C and O remain visible when you raise the threshold?</p>`,
                    () => `<p><b>Isovalue</b> 슬라이더를 조금씩 올리면서 C와 O 주변을 보세요. 어느 쪽에 등가면이 더 오래 남나요?</p>`),
                target:'#volume-level-slider', also:['#volume-level'], allow:'#inspector-pane',scrim:'light',
                setup: async ctx => {
                    await densitySetup(ctx,3);
                    if (!differenceReady(ctx)) {
                        await openCombine(ctx); await setSigns(ctx,false); ctx.click('#btn-volume-difference');
                        await ctx.until(() => differenceReady(ctx),30000);
                    }
                    ctx.click('#volume-tool-tab-surface');
                    await ctx.until(()=>ctx.visible('#volume-level-slider'));
                    ctx.mem.initialLevel = ctx.$('#volume-level-slider').value;
                },
                doneText: L('A higher threshold isolates the largest changes near the adsorption site.', '문턱값을 높이면 흡착 자리 근처에서 변화가 큰 영역만 남습니다.'),
                done:ctx=>ctx.visible('#volume-level-slider') && ctx.$('#volume-level-slider').value!==ctx.mem.initialLevel,
                observe:true,
                showMe:async ctx=>{
                    const slider = ctx.$('#volume-level-slider');
                    const a=Number(slider.min), b=Number(slider.max);
                    await ctx.setValue(slider,String(a+(b-a)*(Number(slider.value)>(a+b)*.5 ? .30 : .62)));
                },
            },
            {
                id: 'slice', title:L('Inspect a 2D slice of Δn','2D 단면에서 전하 밀도 차이 읽기'),
                setup:async ctx=>{
                    await densitySetup(ctx,3);
                    if(!differenceReady(ctx)){
                        await openCombine(ctx); await setSigns(ctx,false); ctx.click('#btn-volume-difference');
                        await ctx.until(()=>differenceReady(ctx),30000);
                    }
                    ctx.route('volumetric');
                    ctx.$('#slice-category').open=true;
                },
                body: L(() => `<p>Click ${controlName('Add Plane')} and select <b>(100)</b>. In the structure, click <b>C</b> and ${kbd('Shift')}-click <b>O</b>, then click ${controlName('Fit offset to selected atoms')}. If necessary, click ${controlName('Open 2D slice plot')}.</p><p>The plane keeps its (100) direction and moves to the two atoms. Positive and negative contours show where adsorption increased or reduced the electron density.</p>`,
                    () => `<p>${controlName('Add Plane', '을')} 누르고 <b>(100)</b>을 고르세요. 구조에서 <b>C</b>를 클릭하고 ${kbd('Shift')}를 누른 채 <b>O</b>를 클릭한 뒤 ${controlName('Fit offset to selected atoms', '을')} 누릅니다. 그래프가 닫혀 있으면 ${controlName('Open 2D slice plot', '을')} 누르세요.</p><p>(100) 방향은 그대로 두고 평면만 두 원자가 있는 곳으로 옮겨집니다. 등고선의 부호를 보고 흡착한 뒤 전자 밀도가 늘어난 곳과 줄어든 곳을 구분하세요.</p>`),
                target:ctx=>!ctx.visible('#volume-plane-editor')?'#btn-volume-plane-add':
                    !is100(ctx.app.densityGraph.selectedPlane())?'[data-density-plane-axis="0"]':
                    !atCarbon(ctx,ctx.app.densityGraph.selectedPlane().offsetAngstrom)?(adsorbateSelected(ctx)?'#volume-plane-fit-offset':{atoms:adsorbate(ctx),pad:8}):
                    ctx.$('#volume-open-section').getAttribute('aria-pressed')!=='true'?'#volume-open-section':null,
                allow:['#inspector-pane',{viewport:true}],scrim:'light',
                doneText: L('Compare the region between Cu and C with the region along the C–O bond.', 'Cu와 C 사이에서 보이는 색을 C–O 결합을 따라 나타나는 색과 비교해 보세요.'),
                done:throughCO,
                showMe:async ctx=>{
                    if(!ctx.visible('#volume-plane-editor'))await ctx.click('#btn-volume-plane-add');
                    await ctx.click('[data-density-plane-axis="0"]');
                    const atoms=adsorbate(ctx);
                    await ctx.point({atoms:atoms.slice(0,1),pad:5});
                    await ctx.select(atoms.slice(0,1));
                    await ctx.point({atoms:atoms.slice(1),pad:5});
                    await ctx.select(atoms);
                    await ctx.click('#volume-plane-fit-offset');
                    if(ctx.$('#volume-open-section').getAttribute('aria-pressed')!=='true')await ctx.click('#volume-open-section');
                    await ctx.until(()=>throughCO(ctx),30000);
                },
            },
        ],
    },
    {
        id: 'create', group: 'advanced', title:L('Place atoms and molecules in a cell','셀 안에 원자와 분자 배치하기'), short:L('Placement','원자·분자 배치'),
        lead: L('Try placing water in a cell. Then confine O atoms to a strip above Cu(111).', '셀 안에 물을 넣은 뒤, 이번에는 Cu(111) 표면 위에만 O를 놓아 봅니다.'),
        intro: L(['Place He by coordinates and water by count', 'Combine Allow and Reject regions', 'Inspect a trial and keep the final arrangement'],
            ['좌표로 He를 넣고 개수로 물 분자 넣기', 'Allow와 Reject로 배치 영역 정하기', '계산 과정을 되짚고 최종 배치 남기기']),
        steps:[
            {
                id: 'single', ...insertPractice,title:L('Place a single He atom','좌표로 He 원자 넣기'),
                setup:async ctx=>{await ctx.sample(SAMPLES.ferrocene,{mode:'edit',fresh:true});ctx.inspector(true);},
                target:ctx=>!ctx.visible('#add-atoms-tab-single')?'#tool-add':!ctx.visible('#add-atoms-pane-single')?'#add-atoms-tab-single'
                    : ctx.$('#create-atom-type').value!=='He'?'#create-atom-type':Number(ctx.$('#create-atom-z').value)!==4?'#create-atom-z':'#btn-create-atom-add',
                body: L(() => `<p>Click the atom with a plus sign on the left and choose ${controlName('Single')}. Pick <b>He</b>, keep X and Y and set Z to <b>4 Å</b>. Click ${controlName('Add atom')}.</p><p>These are Cartesian coordinates in ångströms.</p>`,
                    () => `<p>왼쪽에서 +가 붙은 원자 아이콘을 눌러 ${controlName('Single', '을')} 여세요. <b>He</b>를 고르고 Z만 <b>4 Å</b>으로 바꾼 뒤 ${controlName('Add atom', '을')} 누르세요.</p><p>여기서는 Å 단위의 직교 좌표를 씁니다.</p>`),
                doneText: L('Undo removes the He atom. Batch placement has a separate preview.', 'He를 빼려면 실행을 취소하세요. 여러 원자를 한꺼번에 넣을 때는 배치를 먼저 미리 볼 수 있습니다.'),
                done:ctx=>ctx.app.state.atoms.chemical_symbols.includes('He'),
                showMe:async ctx=>{
                    if(!ctx.visible('#add-atoms-tab-single')) await ctx.click('#tool-add');
                    if(!ctx.visible('#add-atoms-pane-single')) await ctx.click('#add-atoms-tab-single');
                    await useValue(ctx,'#create-atom-type','He');await useValue(ctx,'#create-atom-z',4);
                    await ctx.click('#btn-create-atom-add');
                },
            },
            {
                id: 'water', ...insertPractice,title:L('Place 20 water molecules throughout the cell','셀 전체에 물 분자 20개 배치하기'),
                setup:async ctx=>{await ctx.sample(SAMPLES.slab,{mode:'edit',fresh:true});ctx.inspector(true);},
                target:ctx=>!ctx.visible('#add-atoms-tab-batch')?'#tool-add':!batch(ctx)?'#add-atoms-tab-batch'
                    :!ctx.visible('.add-molecule-entry-count')?'#add-atoms-content-molecules'
                    :Number(ctx.$('.add-molecule-entry-count').value)!==20?'.add-molecule-entry-count':'#btn-add-atoms-scatter',
                body: L(() => `<p>Choose ${controlName('Batch → Molecules → Count')}. Enter <b>20</b> for H₂O. Scroll down and click ${controlName('Place molecules')}.</p><p>Leave the placement region empty for this trial so water can reach the whole cell.</p>`,
                    () => `<p>${controlName('Batch → Molecules → Count')}에서 H₂O를 <b>20</b>개로 지정하세요. 이번에는 영역을 정하지 말고 아래로 스크롤해서 ${controlName('Place molecules', '를')} 누르세요. 셀 안 어디까지 물이 들어가는지 볼 수 있습니다.</p>`),
                doneText: L('Look between the Cu layers. The whole cell was available to water.', 'Cu 층 사이에도 물이 들어갔는지 보세요. 아직은 셀 전체가 배치 대상입니다.'),
                done:ctx=>inserted(ctx)&&addition(ctx).last_content_kind==='molecules',
                showMe:async ctx=>{
                    await chooseBatch(ctx);if(!ctx.visible('.add-molecule-entry-count'))await ctx.click('#add-atoms-content-molecules');
                    await ctx.click('#add-molecules-quantity-count');
                    await ctx.until(()=>ctx.$('.add-molecule-entry-name option[value="H2O"]'));
                    await useValue(ctx,'.add-molecule-entry-name','H2O');await useValue(ctx,'.add-molecule-entry-count',20);
                    await ctx.click('#btn-add-atoms-scatter');
                },
            },
            {
                id: 'cancel', ...insertPractice,title:L('Discard this trial','시험 배치 취소하기'),
                setup:async ctx=>{
                    if(ctx.direction==='forward' && addition(ctx)?.last_content_kind==='molecules')return;
                    await ctx.sample(SAMPLES.slab,{mode:'edit',fresh:true});
                    await chooseBatch(ctx);await ctx.click('#add-atoms-content-molecules');
                    await ctx.until(()=>ctx.$('.add-molecule-entry-name option[value="H2O"]'));
                    await useValue(ctx,'.add-molecule-entry-count',20);await ctx.click('#btn-add-atoms-scatter');
                    await ctx.until(()=>inserted(ctx));
                },
                target:'#btn-add-atoms-cancel',also:['#active-add-session-controls'],
                body: L(() => `<p>Look for water between the copper layers. Click ${controlName('Cancel')} to try again with the space above the surface marked out.</p>`,
                    () => `<p>Cu 층 사이까지 물이 들어갔는지 살펴본 뒤 ${controlName('Cancel', '을')} 누르세요. 이번에는 표면 위에만 원자를 놓을 수 있도록 영역을 정합니다.</p>`),
                doneText: L('Use the space above the top Cu layer for the next batch.', '이번에는 맨 위 Cu 층보다 높은 곳에만 원자를 넣습니다.'),
                done:ctx=>!addition(ctx)&&ctx.app.state.atoms.chemical_symbols.every(s=>s==='Cu'),showMe:ctx=>ctx.click('#btn-add-atoms-cancel'),
            },
            {
                id: 'batch', ...insertPractice, progressGroup:'insertion', title:L('Choose oxygen and its allowed region','산소 원자와 허용 영역 정하기'),
                setup:insertionSetup(0), phase:allowTarget, target:allowTarget,
                body:ctx=>{
                    const control = placementTarget(ctx);
                    if (!batch(ctx)) return L(() => `<p>Click the atom + tool on the left and choose ${controlName('Batch')}. Try placing 100 O atoms above the four layers of Cu. You can vary the count.</p>`,
                        () => `<p>Cu(111) slab이 네 층 보입니다. 왼쪽 <b>원자 +</b> 도구에서 ${controlName('Batch', '를')} 선택하세요. 표면 위에 산소 원자 100개를 넣어 봅니다. 개수는 바꿔도 됩니다.</p>`);
                    if (control) return L(() => `<p>Under ${controlName('Atoms')}, choose <b>O</b> in the first row and try <b>100</b> for Count. Use ${controlName('Random')} and ${controlName('Cell fractions')} with wrapping on. Set the region before pressing Place.</p>`,
                        () => `<p>${controlName('Atoms')} 첫 줄에서 원소를 <b>O</b>, 개수를 <b>100</b>으로 정해 보세요. ${controlName('Random', '과')} ${controlName('Cell fractions', '를')} 쓰고 주기 경계 연결을 켜세요. 배치하기 전에 영역부터 정합니다.</p>`);
                    if (!regionOf(ctx,'allow')) return L(() => `<p>Choose ${controlName('+ Allow')}. The edges follow the three lattice vectors, even when the cell is tilted. Without an Allow region the entire cell is available.</p>`,
                        () => `<p>${controlName('+ Allow', '를')} 누르세요. 기울어진 셀의 격자 벡터를 따라 영역이 생깁니다. 허용 영역이 없으면 셀 전체를 사용합니다.</p>`);
                    return L('<p>Leave <b>a</b> and <b>b</b> empty (None) to use the full cell width. Set <b>c min</b> to <b>0.65</b> and <b>c max</b> to <b>0.95</b>. The top Cu layer is at c ≈ 0.64. This keeps oxygen above the slab.</p>',
                        '<p><b>a, b</b>는 비워 두면(None) 셀 전체 폭을 씁니다. <b>c min</b>에 <b>0.65</b>, <b>c max</b>에 <b>0.95</b>를 입력하세요. 맨 위 Cu 층이 c ≈ 0.64이므로 이번에는 표면 위에만 산소가 들어갑니다.</p>');
                },
                doneText: L('The shaded band spans the full surface but stops above the Cu atoms.', '색칠한 띠가 표면을 가로지르고 아래쪽 경계는 Cu 원자보다 조금 위에 있습니다.'),
                done:ctx=>optionsReady(ctx)&&allowedReady(ctx),observe:true,
                showMe:async ctx=>{await oxygen(ctx);await allowSlab(ctx);},
            },
            {
                id: 'reject', ...insertPractice, progressGroup:'insertion', title:L('Exclude the center of the allowed region','가운데를 비워 두기'),
                setup:insertionSetup(2),target:ctx=>regionOf(ctx,'reject')?'#add-atoms-zmax':'#btn-add-atoms-reject-region',also:['#add-atoms-domain-volume'],
                body: L(() => `<p>Choose ${controlName('+ Reject')}. Set <b>c max</b> to <b>0.95</b> so the gap extends through the entire height available to O.</p><p>The software joins the Allow regions first, then cuts out the Reject regions.</p>`,
                    () => `<p>${controlName('+ Reject', '를')} 누르고 <b>c max</b>에 <b>0.95</b>를 입력하세요. 가운데 빈자리가 O를 넣을 영역의 맨 위까지 이어집니다.</p><p>Allow로 지정한 영역을 모두 합친 뒤 Reject 영역을 뺍니다.</p>`),
                doneText: L('Oxygen can occupy the two strips on either side of the gap.', '가운데를 비워 두고 양쪽 띠에만 O를 넣습니다.'),
                done:rejectedReady,showMe:excludeCenter,
            },
            {
                id: 'place', ...insertPractice, progressGroup:'insertion',title:L('Try a reproducible placement','같은 배치 다시 만들기'),
                setup:insertionSetup(3),target:ctx=>inserted(ctx)?'#add-atoms-status':ctx.$('#add-atoms-seed').value!=='2027'?'#add-atoms-seed'
                    :!ctx.$('#add-atoms-freeze-existing').checked?'#add-atoms-freeze-existing':!ctx.$('#add-atoms-constrain-domain').checked?'#add-atoms-constrain-domain':'#btn-add-atoms-scatter',
                body: L(() => `<p>Set the seed to <b>2027</b> to repeat this placement. Keep the original Cu atoms fixed and turn on ${controlName('Enforce Allow and Reject regions during relaxation')}. Click ${controlName('Place atoms')} once.</p>`,
                    () => `<p>같은 배치를 재현하려면 seed에 <b>2027</b>을 입력하세요. Cu는 고정한 채 ${controlName('Enforce Allow and Reject regions during relaxation', '을')} 켜고 ${controlName('Place atoms', '를')} 한 번 누르세요.</p>`),
                doneText: L('Look for close contacts in the red clusters. Relaxation will separate them.', '빨간 원자가 빽빽하게 모인 곳을 기억해 두세요. 다음 단계에서 간격이 어떻게 달라지는지 볼 수 있습니다.'),
                done:oxygenReady,showMe:stageOxygen,
            },
            {
                id: 'relax', ...insertPractice, progressGroup:'insertion',title:L('Set contact distances and relax','반발 거리 설정과 배치 완화'),
                setup:insertionSetup(4),
                phase:relaxTarget, target:relaxTarget,
                also:ctx=>relaxTarget(ctx)==='#btn-repulsion-set-all'?['#calc-cutoff-distance']:[],
                body:ctx=>{
                    if (runDone(ctx)) return L('<p>Compare the contacts before and after relaxation. Reaching the step limit alone does not establish convergence.</p>',
                        '<p>완화 전후에 원자가 겹친 곳을 비교해 보세요. 단계 수 제한으로 멈췄다면 최대 힘이 수렴 기준보다 작은지도 확인하세요.</p>');
                    if (addition(ctx)?.is_relaxing) return L(() => `<p>Watch the atoms separate. ${controlName('Stop')} interrupts the calculation and keeps the trial.</p>`,
                        () => `<p>가까운 원자들이 서로 밀려나는 모습을 확인하세요. ${controlName('Stop', '은')} 배치를 유지한 채 계산만 멈춥니다.</p>`);
                    if (!contactsApplied(ctx)) return L(() => `<p>Expand ${controlName('Calculator & contact distances')}. Select CPU and a thread count. Under ${controlName('Pair distances / Å')}, enter a positive distance and click ${controlName('Apply')} to set it for every pair.</p><p class="vg-muted"><b>Tip</b> · Try <b>3 Å</b> to see the atoms move apart clearly. Shorter distances give fewer pairs a repulsive force.</p>`,
                        () => `<p>${controlName('Calculator & contact distances')} 항목을 펼쳐 CPU와 스레드 수를 정하세요. ${controlName('Pair distances / Å')}에서 0보다 큰 거리를 입력한 다음 ${controlName('Apply', '로')} 모든 쌍에 적용하세요.</p><p class="vg-muted"><b>팁</b> · 원자들이 밀려나는 모습을 뚜렷하게 보려면 <b>3 Å</b>를 추천합니다. 설정한 거리보다 가까운 쌍에 반발력이 작용합니다.</p>`);
                    return L(() => `<p>Choose a step limit (try 150) and click ${controlName('Relax placed atoms')}. It can finish sooner if the largest force drops below fmax.</p>`,
                        () => `<p>${controlName('steps')}에 원하는 최대 단계 수(예시 150)를 입력하고 ${controlName('Relax placed atoms', '를')} 누르세요. 최대 힘이 fmax보다 작아지면 일찍 끝납니다.</p>`);
                },
                doneText: L('Repulsion helps remove overlaps. Use a suitable interatomic potential to study adsorption energies.', '반발력으로 원자 간 겹침을 줄였습니다. 흡착 에너지를 구할 때는 계에 맞는 포텐셜을 쓰세요.'),
                done:runDone,observe:true,
                showMe:async ctx=>{
                    if (!addition(ctx)?.is_relaxing && !contactsApplied(ctx)) await setContact(ctx);
                    await runContact(ctx);
                },
            },
            {
                id: 'review', ...insertPractice, progressGroup:'insertion', title:L('Inspect the placement frames','완화 전후 비교하기'),
                setup:insertionSetup(6),target:'#frame-slider',also:['#timeline-source-select'],
                body: L(() => `<p>Drag the orange slider to the first step, then press ▶. Watch a pair of O atoms that started close together.</p><p>Switch to the source track to see the input frames.</p>`,
                    () => `<p>주황색 슬라이더를 맨 앞으로 옮기고 ▶를 누르세요. 처음에 맞붙어 있던 O 원자 한 쌍을 따라가 보세요.</p><p>불러온 구조를 다시 보려면 원본 타임라인으로 전환합니다.</p>`),
                doneText: L('Follow a close pair through the first few steps of the run.', '처음에 가까이 붙어 있던 원자 두 개가 언제 떨어지는지 살펴보세요.'),
                done:ctx=>runDone(ctx)&&ctx.app.timelineFrameIndex('relax')!==ctx.mem.last,
                showMe:async ctx=>{await ctx.setValue('#frame-slider',0); await ctx.click('#btn-play');},
            },
            {
                id: 'finish', ...insertPractice, progressGroup:'insertion', title:L('Keep or discard the trial','결과를 반영하거나 되돌리기'),
                setup:insertionSetup(6),target:'#btn-add-atoms-finish',also:['#btn-add-atoms-cancel'],
                body: L(() => `<p>Click ${controlName('Finish')} to keep the last step. ${controlName('Cancel')} would restore the slab as it was before the first batch.</p>`,
                    () => `<p>마지막 배치를 남기려면 ${controlName('Finish', '를')} 누르세요. ${controlName('Cancel', '을')} 누르면 처음 원자를 넣기 전의 slab으로 돌아갑니다.</p>`),
                doneText: L('Finish keeps the last step, even if you were looking at an earlier frame.', '중간 프레임을 보고 있어도 최종 배치가 저장됩니다.'),
                done:ctx=>!addition(ctx)&&ctx.app.state.atoms.positions.length>=144,
                showMe:async ctx=>{await ctx.setValue('#frame-slider',ctx.app.relaxFrameCount()-1); await ctx.click('#btn-add-atoms-finish');},
            },
            {
                id: 'build', ...insertPractice, title:L('Build a crystal in an empty tab','빈 탭에 결정 만들기'),
                setup:async ctx=>{await ctx.engine.ensureBlank();await ctx.mode('edit');ctx.inspector(true);},
                target:ctx=>!ctx.visible('#add-atoms-tab-build')?'#tool-add':!ctx.visible('#ase-bulk-formula')?'#add-atoms-tab-build':'#btn-ase-bulk-build',
                also:['#ase-bulk-cell-mode'],
                body: L(() => `<p>In the empty tab, open the atom + tool and choose ${controlName('Build with ASE')}. Keep <b>Cu</b>, automatic structure selection and ${controlName('Cubic')}. Click ${controlName('Build Structure')}.</p><p>Use a separate tab for this operation because it replaces the open structure and its trajectory.</p>`,
                    () => `<p>빈 탭에서 +가 붙은 원자 아이콘을 누르고 ${controlName('Build with ASE', '를')} 고르세요. 원소는 <b>Cu</b>, 결정 구조는 자동으로 두고 ${controlName('Cubic', '을')} 선택한 뒤 ${controlName('Build Structure', '를')} 누릅니다.</p><p>이 작업은 열려 있는 구조와 궤적을 교체하므로 새 탭을 쓰는 편이 좋습니다.</p>`),
                doneText: L('The conventional fcc cell has four Cu atoms. A primitive cell would have one.', 'fcc Cu의 관용 단위 셀에는 원자가 4개, primitive cell에는 1개 들어갑니다.'),
                done:ctx=>ctx.app.state.atoms?.chemical_symbols?.join('')==='CuCuCuCu',
                showMe:async ctx=>{
                    if(!ctx.visible('#add-atoms-tab-build'))await ctx.click('#tool-add');
                    if(!ctx.visible('#ase-bulk-formula'))await ctx.click('#add-atoms-tab-build');
                    await useValue(ctx,'#ase-bulk-formula','Cu');await useValue(ctx,'#ase-bulk-structure','');
                    await useValue(ctx,'#ase-bulk-cell-mode','cubic');
                    await ctx.until(()=>!ctx.$('#btn-ase-bulk-build').disabled);
                    await ctx.click('#btn-ase-bulk-build');
                },
            },
            {
                id: 'timelines', ...insertPractice,title:L('Choose which timeline to play','두 타임라인 중 재생할 기록 고르기'),
                setup:prepareTimelines,target:'#timeline-source-select',also:['#secondary-trajectory-row'],
                place:'corner',corner:'top-left',
                body: L(() => `<p>This ferrocene file has two frames. A short Repulsion run starts at frame 1. Choose ${controlName('Source frames')} next to ▶.</p><p>Play follows the upper track. Switch back to ${controlName('Relaxation')} to replay the optimizer steps.</p>`,
                    () => `<p>ferrocene의 원본 프레임은 두 개입니다. 1번에서 반발력 계산을 시작했습니다. ▶ 옆 메뉴에서 ${controlName('Source frames', '를')} 고르세요.</p><p>▶는 위쪽 타임라인을 재생합니다. 계산 과정을 다시 보려면 ${controlName('Relaxation', '으로')} 돌아가세요.</p>`),
                doneText: L('The orange connector marks the input frame where the run began.', '주황색 연결선을 따라가면 어느 프레임에서 계산을 시작했는지 알 수 있습니다.'),
                done:ctx=>ctx.app.primaryTimelineSource()==='loaded'&&ctx.app.secondaryTimelineSource()==='relax',
                showMe:ctx=>ctx.setValue('#timeline-source-select','loaded'),
            },
            {
                id: 'restore', ...insertPractice,title:L('Return to the original frames','원본 프레임으로 돌아가기'),
                setup:async ctx=>{
                    if(!ctx.app?.state.relaxTrajectory?.active || ctx.direction!=='forward')await prepareTimelines(ctx);
                    ctx.route('scientific-tools');
                },
                allow:['#inspector-pane','#modal-content','#trajectory-panel'],
                target:ctx=>ctx.visible('#relax-exit-restore')?'#relax-exit-restore':'#btn-exit-relax-mode',
                body: L(() => `<p>Choose ${controlName('Exit Relaxation Mode → Restore Before Relaxation')}. This discards the trial. Switching tracks alone keeps the trial available.</p>`,
                    () => `<p>${controlName('Exit Relaxation Mode → Restore Before Relaxation', '을')} 선택해 계산 전으로 돌아가세요. 타임라인만 바꾸면 계산 결과는 남아 있습니다.</p>`),
                doneText: L('To edit one frame independently, copy its marker to a new tab.', '프레임 하나만 편집하려면 해당 점을 오른쪽 클릭해서 새 탭에 복사하세요.'),
                done:ctx=>!ctx.app.state.relaxTrajectory.active&&ctx.app.loadedFrameCount()===2,
                showMe:async ctx=>{
                    if(!ctx.visible('#relax-exit-restore'))await ctx.click('#btn-exit-relax-mode');
                    await ctx.click('#relax-exit-restore');
                },
            },
        ],
    },
    {
        id: 'displacement', group: 'advanced', title:L('Displacements between frames','프레임 간 변위 분석'),short:L('Displacements','변위'),
        lead: L('How far did each carbon move as the C₆₀ cage contracted?', 'C₆₀가 수축하는 동안 각 탄소 원자는 얼마나 움직였을까요?'),
        intro: L(['Inspect the last step from frame 7 to 8', 'Compare frame 8 with the initial structure'],
            ['7번과 8번 사이의 변위 보기', '첫 구조와 마지막 구조 비교하기']),
        steps:[
            {
                id: 'show',...insertPractice,title:L('Compare frames 7 and 8','7번에서 8번까지의 이동 보기'),
                setup:vectorSetup(0),
                target:ctx=>ctx.doc.body.dataset.workbench!=='analyze'?'#workbench-tabs [data-workbench="analyze"]'
                    :ctx.routeIs('displacement')?'#chk-displacement':routeButton(ctx,'displacement'),
                body: L(() => `<p>On frame 8, open ${controlName('Analyze → Displacements')} and turn on ${controlName('Show vectors')}.</p><p>With ${controlName('Previous frame')} selected, each vector runs from the position in frame 7 to the position in frame 8. Check the number of matched carbon atoms.</p>`,
                    () => `<p>8번 프레임에서 ${controlName('Analyze → Displacements', '를')} 열고 ${controlName('Show vectors', '를')} 켜세요.</p><p>${controlName('Previous frame')}을 기준으로 삼으면 7번에서 8번 사이에 탄소가 움직인 거리를 볼 수 있습니다. 두 프레임에서 몇 개의 원자를 짝지었는지 확인하세요.</p>`),
                doneText: L('All 60 sites match. Compare this last step with the motion since frame 1.', '탄소 원자 60개의 변위를 구했습니다. 다음에는 1번 프레임부터 얼마나 움직였는지 비교합니다.'),
                done:vectorReady,showMe:vectorOn,
            },
            {
                id: 'reference',...insertPractice,title:L('Use the first frame as reference','첫 프레임을 기준으로 바꾸기'),
                setup:vectorSetup(1),target:ctx=>ctx.$('#displacement-reference-mode').value!=='frame'?'#displacement-reference-mode'
                    :ctx.$('#displacement-reference-frame').value!=='1'?'#displacement-reference-frame':'#displacement-anchor',
                also:['#displacement-stats'],
                body: L(() => `<p>Keep frame 8 on screen. Under ${controlName('Reference')}, choose ${controlName('Specific frame')} and enter <b>1</b> in ${controlName('Frame')}. Set ${controlName('Arrow origin')} to ${controlName('Reference position')}.</p><p>Now compare the direction of <b>r₈ − r₁</b> on opposite sides of the cage.</p>`,
                    () => `<p>8번 프레임을 띄워 둔 채 ${controlName('Reference')}에서 ${controlName('Specific frame', '을')} 고르세요. ${controlName('Frame')}에 <b>1</b>을 입력하고 ${controlName('Arrow origin', '은')} ${controlName('Reference position', '으로')} 맞추세요.</p><p>C₆₀ 양쪽 끝에서 변위 벡터 <b>r₈ − r₁</b>이 각각 어느 쪽을 향하는지 보세요.</p>`),
                doneText: L('Atoms on opposite sides move toward the center of the cage.', '서로 마주 보는 탄소 원자들이 모두 C₆₀ 중심을 향해 움직였습니다.'),
                done:ctx=>vectorReady(ctx)&&vectors(ctx).reference_frame===0 && ctx.app.state.display.displacementAnchor==='reference',showMe:fixedReference,
            },
        ],
    },
    {
        id: 'msd', group: 'advanced',short:'MSD',title:L('Diffusion in molten NaCl','용융 NaCl에서 확산 살펴보기'),
        lead:L('How far do chloride ions move in 20 ps?', '20 ps 동안 염화 이온은 얼마나 이동할까요?'),
        intro:L(['Track the 256 chloride ions','Fit the rising part of the MSD curve'],['염화 이온 256개 추적하기','MSD 곡선의 기울기로 확산계수 구하기']),
        sampleNote:L('Molten NaCl near 1,200 K · 41 frames, 0.5 ps apart','약 1,200 K의 용융 NaCl · 0.5 ps 간격으로 저장한 41프레임'),
        steps:[
            {
                id:'ions',title:L('Follow the chloride ions','염화 이온만 추적하기'),
                body:L(() => `<p>Under ${controlName('MSD & diffusivity')}, set ${controlName('Atoms')} to ${controlName('By label')} and choose <b>Cl</b>. Keep ${controlName('Direction')} at XYZ for all three axes.</p>`,
                    () => `<p>${controlName('MSD & diffusivity')}에서 ${controlName('Atoms','를')} ${controlName('By label','로')} 바꾸고 <b>Cl</b>을 고르세요. 세 방향을 모두 보려면 ${controlName('Direction','은')} XYZ로 두세요.</p>`),
                setup:moltenSalt,allow:ionAllow,target:ctx=>ctx.$('#msd-scope')?.value!=='label'?'#msd-scope':'#msd-label',
                done:ctx=>ctx.$('#msd-scope')?.value==='label'&&ctx.$('#msd-label')?.value==='Cl',showMe:chloride,
                doneText:L('The average will include the same 256 chloride ions at every lag.','각 시간차에서 같은 염화 이온 256개의 변위를 평균합니다.')
            },
            {
                id:'curve',title:L('Read the rise in MSD','시간차에 따라 커지는 MSD 보기'),
                body:L(ctx => `<p>Keep ${controlName('All available')} and ${controlName('Unwrap steps (MIC)')}. Click ${msdAction(ctx)}. Follow the curve from 0 to 20 ps in 0.5 ps steps.</p>`,
                    ctx => `<p>${controlName('All available','과')} ${controlName('Unwrap steps (MIC)','를')} 유지한 채 ${msdAction(ctx,'를')} 누르세요. 시간차가 0.5 ps씩 늘어날 때마다 MSD가 어떻게 변하는지 살펴보세요.</p>`),
                setup:async ctx=>{await moltenSalt(ctx);await chloride(ctx);},allow:ionAllow,target:'#msd-open',
                phase:msdActionKey,done:chlorideCurve,showMe:ionPlot,
                doneText:L('The MSD grows from 0 to about 97 Å². MIC reconnects paths across the periodic boundaries.','20 ps에서 MSD는 약 97 Å²입니다. MIC는 주기 경계를 넘어간 원자의 이동을 이어 줍니다.')
            },
            {
                id:'fit',title:L('Estimate the diffusion coefficient','기울기로 확산계수 구하기'),
                body:L(() => `<p>Turn on ${controlName('Fit diffusivity')}. The fit starts with all 41 points. Try frames <b>3</b> through <b>21</b> for 1–10 ps. In 3D, divide the fitted slope by six to get D.</p>`,
                    () => `<p>${controlName('Fit diffusivity','를')} 켜면 41개 점이 모두 선택됩니다. ${controlName('From frame','을')} <b>3</b>, ${controlName('Through frame','을')} <b>21</b>로 바꾸면 1–10 ps 구간입니다. 3차원에서는 기울기를 6으로 나누면 확산계수 D가 됩니다.</p>`),
                setup:ionReady,allow:ionAllow,target:ctx=>ctx.$('#msd-enable-fit')?.checked?'#msd-start':'#msd-enable-fit',
                done:ctx=>!!ionData(ctx)?.fit,showMe:fitIons,
                doneText:L('Compare D across intervals. Save MSD as CSV includes the curve and fit.','피팅 구간을 옮겨 D를 비교해 보세요. CSV로 저장하면 MSD와 피팅 결과가 함께 담깁니다.')
            }
        ]
    },

    {
        id: 'measure', group: 'advanced', title:L('Distances, angles & dihedrals','거리와 각도, 이면각 측정'),short:L('Measure','측정'),
        lead: L('Trace one ring of ferrocene with the ruler.', 'ferrocene의 고리 하나를 따라 탄소 원자를 차례로 짚습니다.'),
        intro: L(['Measure a C–C–C angle', 'Add a fourth carbon to read the dihedral', 'Close the ring'],
            ['C–C–C 결합각 재기', '탄소 하나를 더 짚어 이면각 읽기', '첫 탄소로 돌아가 고리 닫기']),
        steps:[
            {
                id: 'angle', title:L('Measure a three-atom angle','원자 세 개로 내각 재기'),
                setup:measureSetup(0),allow:[{viewport:true},'#tool-measure'],scrim:'light',
                target:ctx=>ctx.app.measureToolArmed?{viewport:true}:'#tool-measure',phase:ctx=>pathPoints(ctx).length,
                body:ctx=>pathPoints(ctx).length>=2
                    ? L('<p>You have the first C–C distance. Click the next carbon along the ring to measure the angle at the second carbon. Click empty space to start over.</p>',
                        '<p>첫 C–C 결합 길이가 보입니다. 고리를 따라 탄소 하나를 더 클릭하면 두 번째 탄소의 결합각도 나옵니다. 다시 재려면 빈 곳을 클릭하세요.</p>')
                    : L('<p>Click the ruler, then click three neighboring carbon atoms in order. Start on the upper ring. The second atom is the vertex of the angle.</p>',
                        '<p>왼쪽의 자 아이콘을 누르세요. 위쪽 고리를 따라 이웃한 탄소 세 개를 차례로 클릭하세요. 두 번째 탄소가 각의 꼭짓점입니다.</p>'),
                doneText: L('Read the angle at the middle carbon, between the two marked distances.', '두 결합 길이 사이에 표시된 값이 가운데 탄소 원자의 결합각입니다.'),
                done:ctx=>pathPoints(ctx).length>=3,showMe:ctx=>demonstratePath(ctx,3),
            },
            {
                id: 'dihedral',title:L('Add a fourth point','네 번째 점으로 이면각 보기'),
                setup:measureSetup(3),target:{viewport:true},allow:['#tool-measure'],scrim:'light',
                body: L(() => `<p>Click the next carbon in the ring. Read the angle between the planes through atoms 1–2–3 and 2–3–4.</p><p>If three consecutive points lie on a straight line, they cannot define a plane.</p>`,
                    () => `<p>고리를 따라 네 번째 탄소를 클릭하세요. 1–2–3번과 2–3–4번 원자가 각각 만드는 두 평면 사이의 각도가 이면각입니다.</p><p>연속한 세 점이 일직선에 놓이면 평면을 정할 수 없습니다.</p>`),
                doneText: L('In this nearly flat ring, the two planes almost coincide.', '이 고리에서는 탄소 네 개가 거의 한 평면에 놓입니다.'),
                done:ctx=>pathPoints(ctx).length===4,showMe:ctx=>demonstratePath(ctx,4),
                advice:ctx=>pathPoints(ctx).length>4 ? L('Click empty space to clear the path, then pick four atoms.',
                    '빈 곳을 눌러 경로를 지우고 원자 네 개를 차례로 선택하세요.') : null,
            },
            {
                id: 'longer',title:L('Continue the path','다섯 번째 점과 그 이후'),
                setup:measureSetup(4),target:{viewport:true},allow:['#tool-measure','#tool-select'],scrim:'light',keys:true,
                body: L(() => `<p>Click the fifth carbon. With five points, the ruler lists successive bond lengths and angles. Go back to four points to read a dihedral. Press Esc to leave the ruler.</p>`,
                    () => `<p>다섯 번째 탄소를 클릭하세요. 다섯 점부터는 경로를 따라 각 결합의 길이와 각도가 나옵니다. 이면각은 네 점을 짚었을 때 읽습니다. Esc를 누르면 측정을 마칩니다.</p>`),
                doneText: L('Click the first carbon again to close the pentagon.', '첫 번째 탄소를 다시 클릭하면 오각형이 닫힙니다.'),
                done:ctx=>pathPoints(ctx).length>=5,showMe:ctx=>demonstratePath(ctx,5),
            },
        ],
    },
    {
        id: 'path', group: 'advanced',title:L('Prepare an initial path for NEB','NEB 초기 경로 준비하기'),short:L('Interpolation','구조 보간'),
        lead: L('Build a starting path for a Cu atom hopping between neighboring sites on Cu(111).', 'Cu(111)에서 흡착 원자가 옆자리로 이동하는 NEB 초기 경로를 만듭니다.'),
        intro: L(['Open both relaxed structures in a blank tab', 'Interpolate the Cu hop', 'Remove the intermediate images to try another spacing'],
            ['빈 탭에 최적화한 구조 두 개 열기', 'Cu의 이동 경로 보간하기', '양 끝만 남기고 중간 구조 지우기']),
        steps:[
            {
                id: 'endpoints',title:L('Load the optimized endpoints','최적화된 시작·종료 구조 열기'),
                phase:ctx=>ctx.modalOpen(),
                body: L(() => `<p>In the sample window, click <b>Cu_hop_01_start.traj</b> and Shift-click <b>Cu_hop_02_end.traj</b>. Drag both files into the empty tab.</p><p>Check that the start file comes first, then choose ${controlName('One trajectory → Open trajectory')}. The two structures place a Cu adatom at neighboring sites on Cu(111). Both were relaxed with EMT.</p>`,
                    () => `<p>예제 창에서 <b>Cu_hop_01_start.traj</b>를 클릭하고 Shift를 누른 채 <b>Cu_hop_02_end.traj</b>를 클릭하세요. 두 파일을 빈 탭으로 끌어 놓으세요.</p><p>start가 앞에 오는지 확인한 뒤 ${controlName('One trajectory → Open trajectory', '를')} 선택하세요. Cu(111)의 이웃한 두 흡착 자리에 Cu를 놓고 각각 EMT로 최적화한 구조입니다.</p>`),
                setup:async ctx=>{
                    ctx.closeModal();
                    await ctx.engine.ensureBlank();
                    const mem=ctx.mem;
                    ctx.explorer({
                        files:ENDPOINTS.map(name=>({name,type:'ASE trajectory',size:2912})),
                        accept(names){
                            return names.length===2 && ENDPOINTS.every(n=>names.includes(n));
                        },
                        async onSettled(){
                            if (mem !== ctx.mem) return;
                            const app=await ctx.ready();
                            if(mem!==ctx.mem || app.loadedFrameCount()!==2) return;
                            ctx.lmem.band=app.sessionId;
                            ctx.closeExplorer();
                        }
                    });
                },
                target:ctx=>{
                    if(ctx.modalOpen())return ctx.$(trajectoryOption)?.checked?'#open-batch-confirm':ctx.$(trajectoryOption)?.closest('label');
                    const a=ctx.engine.explorer?.rowRect(ENDPOINTS[0]), b=ctx.engine.explorer?.rowRect(ENDPOINTS[1]);
                    return a&&b?{rect:{...a,h:b.y+b.h-a.y}}:null;
                },
                allow:['#modal-container',{viewport:true}],scrim:'light',leave:ctx=>ctx.closeModal(),
                doneText: L('Switch between frames 1 and 2 to locate the Cu adatom that hops.', '1번과 2번 프레임을 번갈아 보며 자리를 옮긴 Cu 흡착 원자를 찾으세요.'),
                done:bandLoaded,
                showMe:async ctx=>{
                    if(!ctx.modalOpen())await ctx.dragFiles(ENDPOINTS);
                    await ctx.until(()=>ctx.visible('#open-batch-confirm'));
                    if(!ctx.$(trajectoryOption).checked)await ctx.click(ctx.$(trajectoryOption).closest('label'));
                    await ctx.click('#open-batch-confirm');
                    await ctx.until(()=>bandLoaded(ctx),15000);
                }
            },
            {
                id: 'interpolate',title:L('Fill the gap between frames','프레임 사이 보간하기'),
                phase:ctx=>ctx.app?.state.atoms?.metadata?.interpolated_frames?.length
                    || (ctx.modalOpen() ? 'dialog' : 'button'),
                body:ctx=>ctx.app?.state.atoms?.metadata?.interpolated_frames?.length
                    ? L('<p>Move the slider one frame at a time. Does the Cu adatom marked in teal pass too close to another atom?</p>','<p>슬라이더를 움직여 청록색으로 표시한 Cu 흡착 원자의 경로를 확인하세요. 중간에 다른 원자와 겹치는 곳이 있는지 살펴보세요.</p>')
                    : ctx.modalOpen() ? L(
                        ()=>`<p>The count includes the endpoints. Try <b>5</b> for three intermediate images, or choose another count. Leave the minimum image convention (MIC) off and click ${controlName('Interpolate')}.</p>`,
                        ()=>`<p>양 끝 구조까지 합쳐 몇 개의 구조를 만들지 정하세요. 예를 들어 <b>5</b>를 입력하면 두 구조 사이에 세 개가 생깁니다. 이번에는 MIC를 끈 채 ${controlName('Interpolate','를')} 누르세요.</p>`)
                    : L(()=>`<p>Click ${controlName('Interpolate frames')}. Use frames 1–2, 5 images per pair and leave MIC off. Select ${controlName('Interpolate')} to add three intermediate structures.</p><p>Atoms are paired by index. For a different order, right-click the source timeline and match indices first. The minimum image convention (MIC) uses the shortest periodic displacement for each pair.</p>`,
                    ()=>`<p>${controlName('Interpolate frames','를')} 누르세요. 1~2번 사이에 양 끝을 포함해 5개로 두고 MIC를 끈 채 ${controlName('Interpolate','를')} 누르면 중간 구조 3개가 생깁니다.</p><p>원자 순서가 다르면 먼저 원본 타임라인을 오른쪽 클릭해 인덱스를 맞추세요. MIC를 켜면 각 구간에서 주기 경계를 고려한 최단 경로를 씁니다.</p>`),
                target:ctx=>ctx.app?.state.atoms?.metadata?.interpolated_frames?.length ? '#frame-slider' : ctx.modalOpen()?'#modal-confirm-action':'#btn-interpolate-trajectory-frames',
                allow:['#trajectory-panel','#modal-container'],
                setup:ctx=>ensureBand(ctx,false),
                leave:ctx=>ctx.closeModal(),
                done:ctx=>ctx.app.state.atoms.metadata.interpolated_frames?.length>0 && !ctx.modalOpen(),
                doneText: L('Scrub through the teal rings to check for close contacts before running NEB in your calculation code.', '청록색 원을 따라가며 원자가 겹치는 구간을 찾으세요. 이렇게 만든 초기 경로로 외부 코드에서 NEB를 계산합니다.'),
                showMe:async ctx=>{
                    if (!ctx.modalOpen()) await ctx.click('#btn-interpolate-trajectory-frames');
                    await ctx.until(()=>ctx.visible('#frame-images'),6000);
                    await ctx.setValue('#frame-images','5');
                    await ctx.click('#modal-confirm-action');
                    await ctx.until(()=>ctx.app.loadedFrameCount()>2,10000);
                }
            },
            {
                id: 'trim', title:L('Remove a range of frames','프레임 구간 삭제하기'),
                phase:ctx=>ctx.modalOpen(),
                body:ctx=>{
                    const last=ctx.mem.trimEnd || 4;
                    return L(()=>`<p>Choose ${controlName('Delete frames')}. Set the first frame to 2 and the last to ${last}. Confirm to remove the intermediate images. Undo restores them.</p>`,
                        ()=>`<p>${controlName('Delete frames','를')} 열고 시작에 2, 끝에 ${last}${pk(String(last),'를')} 입력하세요. 삭제하면 중간 구조 ${last-1}개가 사라집니다. 실행 취소로 되돌릴 수 있습니다.</p>`);
                },
                target:ctx=>ctx.modalOpen()?'.frame-edit-fields':'#btn-delete-trajectory-frame',
                allow:['#trajectory-panel','#modal-container'],setup:async ctx=>{
                    await ensureBand(ctx,true);
                    ctx.mem.trimEnd=ctx.app.loadedFrameCount()-1;
                },leave:ctx=>ctx.closeModal(),
                done:ctx=>ctx.app.loadedFrameCount()===2 && !ctx.modalOpen() && !ctx.app.state.atoms.metadata.interpolated_frames?.length,
                doneText: L('You can now try a different number of images between the same endpoints.', '같은 두 구조 사이에 이번에는 다른 개수의 중간 구조를 넣어 보세요.'),
                showMe:async ctx=>{
                    if (!ctx.modalOpen()) await ctx.click('#btn-delete-trajectory-frame');
                    await ctx.until(()=>ctx.visible('#frame-range-start'),6000);
                    await ctx.setValue('#frame-range-start','2');
                    await ctx.setValue('#frame-range-end',String(ctx.mem.trimEnd));
                    await ctx.click('#modal-confirm-action');
                    await ctx.until(()=>ctx.app.loadedFrameCount()===2,10000);
                }
            },
        ],
    },
    {
        id: 'crystallinity', group: 'advanced', short:L('Local order','국소 질서'),
        title:L('Follow melting in copper','구리에서 용융 과정 살펴보기'),
        lead:L('Where does the crystal lose its order first?', '결정의 규칙적인 배열은 어디서부터 사라질까요?'),
        intro:L(['Map local bond order in Cu', 'Follow the interface across 40 ps'],
            ['원자별 결합 배향을 색으로 비교하기', '40 ps 동안 고체와 액체의 경계 따라가기']),
        sampleNote:L('1,024 Cu atoms · EMT · 41 frames at 1 ps intervals',
            'Cu 원자 1,024개 · EMT · 1 ps 간격으로 저장한 41프레임'),
        steps:[
            {
                id: 'map', title:L('Find the two interfaces','두 경계 찾기'),
                body:L('<p>Open <b>Analyze → Local crystallinity</b> and click <b>Current frame</b>. Compare the center of the cell with its ends.</p>',
                    '<p><b>Analyze → Local crystallinity</b>에서 <b>현재 프레임(Current frame)</b>을 누르세요. 셀 가운데와 양 끝의 색을 비교해 보세요.</p>'),
                tip:L('The middle of the slab was heated first. The two ends meet across the periodic boundary.',
                    '셀 가운데를 먼저 가열한 예제예요. 양 끝은 주기 경계를 넘어 서로 이어집니다.'),
                phase:ctx=>[ctx.doc?.body.dataset.workbench,ctx.routeIs('crystallinity'),ctx.visible('#inspector-tool-menu')].join(),
                target:ctx=>ctx.doc?.body.dataset.workbench!=='analyze'?'#workbench-tabs [data-workbench="analyze"]'
                    :ctx.routeIs('crystallinity')?'#lc-frame':routeButton(ctx,'crystallinity'),
                allow:['#inspector-pane','#inspector-tool-menu','#workbench-tabs'],
                setup:async ctx=>{await copperOrder(ctx,true);ctx.route('appearance');},
                done:ctx=>Boolean(ctx.app?.crystallinity?.current?.valid),
                doneText:L('Blue bands mark aligned environments. The orange center has less order.',
                    '파란 부분에서는 이웃 원자들의 결합 방향이 비슷합니다. 주황색으로 보이는 중앙은 배열이 더 불규칙해요.'),
                showMe:async ctx=>{
                    if(ctx.doc.body.dataset.workbench!=='analyze') await ctx.click('#workbench-tabs [data-workbench="analyze"]');
                    await demonstrateRoute(ctx,'crystallinity');
                    await ctx.click('#lc-frame');
                    await ctx.until(()=>ctx.app.crystallinity.current?.valid);
                },
            },
            {
                id: 'trace', title:L('Track the mean across frames','전체 프레임의 평균 비교하기'),
                body:L('<p>Click <b>Run trajectory</b>. The line follows the mean over all Cu atoms. The band covers the middle half of the atomic scores.</p>',
                    '<p><b>Run trajectory</b>를 누르세요. 선은 프레임마다 전체 Cu 원자에서 구한 평균이고, 음영은 원자별 점수의 25~75 백분위 구간입니다.</p>'),
                target:'#lc-run',allow:['#inspector-pane','#lc-floating'],
                setup:async ctx=>{
                    await copperOrder(ctx);ctx.route('crystallinity');
                    if(!ctx.app.crystallinity.current) await ctx.app.crystallinity.run();
                },
                done:ctx=>ctx.app?.crystallinity?.series?.length===41,
                doneText:L('The mean falls as the ordered regions shrink.', '규칙적으로 배열된 부분이 줄면서 평균도 내려갑니다.'),
                showMe:async ctx=>{await ctx.click('#lc-run');await ctx.until(()=>ctx.app.crystallinity.series.length===41,30000);},
            },
            {
                id: 'inspect', title:L('Compare the first and later frames','처음과 나중의 구조 비교하기'),
                body:L('<p>Drag along the mean curve. How does the distribution change as the blue regions shrink? Use <b>Frames CSV</b> for the curve or <b>Atoms CSV</b> for this frame.</p>',
                    '<p>평균 곡선을 따라 드래그하면서 아래 분포와 원자 색이 함께 바뀌는지 보세요. 파란 영역이 얼마나 줄었나요? <b>Frames CSV</b>로 전체 곡선을, <b>Atoms CSV</b>로 현재 프레임의 원자별 값을 저장할 수 있어요.</p>'),
                tip:L('Frame 1 is 0 ps. The target was 1,400 K. A drop in order alone cannot establish a melting point.',
                    '첫 프레임은 0 ps, 목표 온도는 1,400 K입니다. 이 곡선 하나만으로 평형 녹는점을 정할 수는 없어요.'),
                target:'#lc-plot',allow:['#inspector-pane','#lc-floating','#trajectory-panel'],arrow:false,
                protect:()=>({atoms:Array.from({length:32},(_,i)=>i*33),pad:16}),
                setup:async ctx=>{
                    await copperOrder(ctx);ctx.route('crystallinity');
                    if(ctx.app.crystallinity.series.length!==41) await ctx.app.crystallinity.run(true);
                    await ctx.app.loadFrame(0);
                },
                done:ctx=>ctx.app?.crystallinity?.current?.frame>0,
                doneText:L('Compare the map with atomic motion before assigning a phase.', '어떤 상태인지 판단할 때는 원자의 이동량도 함께 확인하세요.'),
                showMe:async ctx=>{
                    await ctx.point('#lc-plot','',true,.8,.5);
                    const el=ctx.$('#lc-plot'), rect=el.getBoundingClientRect();
                    el.dispatchEvent(new ctx.win.MouseEvent('click',{bubbles:true,clientX:rect.left+.8*rect.width}));
                    await ctx.until(()=>ctx.app.crystallinity.current?.frame>0);
                },
            },
        ],
    },
];

// Keep progress and deep links from before the two placement lessons merged.
export const LESSON_MENU = LESSONS.map(({id,title,group,steps}) => ({
    id,title,group,stepIds:steps.map(step => `${step.progressGroup || id}.${step.id}`)
}));
export const TUTORIAL_STEP_IDS = LESSON_MENU.flatMap(lesson => lesson.stepIds);

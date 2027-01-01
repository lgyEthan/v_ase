/* v_ase guided tutorial engine.
 *
 * Runs only in a dedicated tutorial workspace window. The overlay in the top
 * workspace document is purely visual: a light dim with cut-outs, rings and an
 * arrow. It never absorbs a click, a scroll or a key, so the user can try any
 * part of the editor at any time. Steps complete from the editor's real state,
 * checked on every user event and a short poll, so feedback is immediate.
 *
 * Steps never silently undo what the user did. A step's setup() only creates
 * the preconditions that are missing when the user arrives from the previous
 * step ("forward"); jumps and Back establish the full state. When the user's
 * own state differs from what a step expects, the card says so and offers a
 * one-click fix instead of resetting it.
 */
import { createExplorer } from './explorer.js?v=0.6.9-11';
import { tutorialLanguage, tutorialLanguagePreference, storeTutorialLanguagePreference, currentLanguage } from '../i18n.js?v=0.6.9-5';

const VERSION_TAG = 'guide-0.6.6-11';
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** Bilingual text: L('English', '한국어'). Either side may be a function of ctx. */
export const L = (en, ko) => ({ __l: true, en, ko: ko ?? en });

export async function fetchTutorialSample(name) {
    const response = await fetch(`/api/tutorial/assets/${encodeURIComponent(name)}`);
    if (!response.ok) throw new Error(`Sample ${name} is missing from this installation.`);
    // Chromium can fail while spooling a large fetch response to
    // its disk-backed Blob store, even after a successful HTTP 200.
    // These are bounded, bundled examples. Read one grid at a time.
    const bytes = await response.arrayBuffer();
    return new File([bytes], name, { type: 'application/octet-stream' });
}

const STRINGS = {
    en: {
        loading: 'Loading the sample…', preparing: 'Preparing this step…',
        waiting: '',
        read: '', done: 'Done',
        observe: 'Done',
        next: 'Next', prev: 'Back', finish: 'Finish', nextCat: 'Next category',
        showMe: 'Show me', doing: 'Doing it for you — watch the highlighted area…',
        prevCat: 'Previous category', skipCat: 'Skip category', skipAll: 'Skip tutorial',
        prevCatTip: 'Go to the previous category', skipCatTip: 'Skip the rest of this category', skipAllTip: 'Skip the whole tutorial',
        close: 'Close tutorial (progress is kept)', minimize: 'Minimize the guide', expand: 'Show the guide',
        step: (a, b) => `Step ${a}/${b}`, category: (a, b) => `Category ${a} of ${b}`,
        basics: 'Basics', advanced: 'Advanced',
        prepFail: msg => `Could not prepare this step: ${msg}`, retry: 'Retry',
        showFail: msg => `That did not work: ${msg}`,
        newCategory: 'New category', start: 'Start', preparingSample: 'Preparing the sample…',
        youWill: 'In this category', sample: 'Sample',
        fix: 'Do it for me', suggested: 'Suggested', fill: 'click to fill',
        stuck: 'Stuck? “Show me” does this step for you.',
        hud: (c, n, s, m) => `Tutorial · <b>Category ${c}/${n}</b> · Step ${s}/${m}`,
        nextHint: 'When you’re ready, select Next.',
        stepsTip: 'Choose a step in this category',
        langLabel: 'Tutorial language', langApp: name => `Auto · ${name}`,
        langTip: () => 'Language of the tutorial text. Names of buttons and menus always match the screen.',
        hudLabel: 'Tutorial progress',
        exit: 'Exit tutorial', hudCat: (i, t, done) => `Category ${i}: ${t}${done ? ', done' : ''}`,
        skipTitle: 'Skip the whole tutorial?',
        skipLead: 'Every category will be marked as finished. You can replay any category later — the next screen shows where.',
        keepGoing: 'Keep going',
        complete: 'Tutorial complete', skipped: 'Tutorial skipped', paused: 'Tutorial paused',
        completeLead: 'You have seen every category. Your progress is saved — when a new version adds steps, v_ase will offer only the new ones.',
        skippedLead: 'All categories are marked as finished. New steps in future versions will still be offered.',
        pausedLead: 'Continue tutorial returns to this step if it is unfinished, or to the next unvisited step.',
        basicsList: 'Basics', advancedList: 'Advanced tools',
        backToTutorial: 'Back to tutorial', closeWindow: 'Close tutorial window', explore: 'Keep exploring',
        exploreLead: 'The samples stay open. Try anything — this window is a practice copy.',
        exploreBar: 'Tutorial window · free exploration', tutorialMenu: 'Tutorial menu',
        replayDesktop: mac => `the <b>Tutorial</b> menu in the ${mac ? 'menu bar' : 'window menu bar'}`,
        replayWeb: 'the <b>⋯</b> document menu ▸ <b>Tutorial</b>',
        replay: where => `Replay the tutorial anytime from ${where}. Hover <b>Basics</b> or <b>Advanced tools</b> to jump straight into one category.`,
        menu: { file: 'File', edit: 'Edit', view: 'View', tutorial: 'Tutorial', help: 'Help', more: '⋯ Menu',
            cont: 'Continue tutorial', basics: 'Basics', adv: 'Advanced tools', restart: 'Restart from the beginning' },
    },
    ko: {
        loading: '예제를 불러오는 중…', preparing: '이 단계를 준비하는 중…',
        waiting: '',
        read: '', done: '완료',
        observe: '완료',
        next: '다음', prev: '이전', finish: '마치기', nextCat: '다음 카테고리',
        showMe: '시연 보기', doing: '대신 실행하는 중입니다. 강조된 곳을 보세요…',
        prevCat: '이전 카테고리', skipCat: '카테고리 건너뛰기', skipAll: '튜토리얼 건너뛰기',
        prevCatTip: '이전 카테고리로 이동', skipCatTip: '이 카테고리의 나머지 건너뛰기', skipAllTip: '튜토리얼 전체 건너뛰기',
        close: '튜토리얼 닫기 (진행 상황은 저장됩니다)', minimize: '안내 최소화', expand: '안내 보기',
        step: (a, b) => `${a}/${b}단계`, category: (a, b) => `카테고리 ${a}/${b}`,
        basics: '기본', advanced: '고급',
        prepFail: msg => `이 단계를 준비하지 못했습니다: ${msg}`, retry: '다시 시도',
        showFail: msg => `실행하지 못했습니다: ${msg}`,
        newCategory: '새 카테고리', start: '시작', preparingSample: '예제를 준비하는 중…',
        youWill: '이 카테고리에서 배울 내용', sample: '예제',
        fix: '대신 해 주기', suggested: '추천', fill: '클릭하면 입력',
        stuck: '막히셨나요? “시연 보기”가 이 단계를 대신 해 줍니다.',
        hud: (c, n, s, m) => `튜토리얼 · <b>카테고리 ${c}/${n}</b> · ${s}/${m}단계`,
        nextHint: '준비되면 다음을 누르세요.',
        stepsTip: '이 카테고리의 단계 고르기',
        langLabel: '튜토리얼 언어', langApp: name => `자동 · ${name}`,
        langTip: () => '튜토리얼 설명의 언어입니다. 버튼과 메뉴 이름은 항상 화면과 같습니다.',
        hudLabel: '튜토리얼 진행 상황',
        exit: '튜토리얼 종료', hudCat: (i, t, done) => `카테고리 ${i}: ${t}${done ? ', 완료' : ''}`,
        skipTitle: '튜토리얼 전체를 건너뛸까요?',
        skipLead: '모든 카테고리가 완료로 표시됩니다. 원하는 카테고리는 나중에 언제든 다시 볼 수 있으며, 다음 화면에서 위치를 알려 드립니다.',
        keepGoing: '계속하기',
        complete: '튜토리얼 완료', skipped: '튜토리얼을 건너뛰었습니다', paused: '튜토리얼 일시 정지',
        completeLead: '모든 카테고리를 살펴보았습니다. 진행 상황이 저장되며, 새 버전에서 단계가 추가되면 새 단계만 안내합니다.',
        skippedLead: '모든 카테고리가 완료로 표시되었습니다. 이후 버전에서 추가되는 단계는 계속 안내합니다.',
        pausedLead: '“튜토리얼 계속하기”를 누르면 진행 중인 단계로 돌아갑니다. 이미 마쳤다면 아직 보지 않은 단계에서 이어집니다.',
        basicsList: '기본', advancedList: '고급 도구',
        backToTutorial: '튜토리얼로 돌아가기', closeWindow: '튜토리얼 창 닫기', explore: '자유롭게 둘러보기',
        exploreLead: '예제는 그대로 열려 있습니다. 무엇이든 시험해 보세요. 이 창은 연습용 사본입니다.',
        exploreBar: '튜토리얼 창 · 자유 탐색', tutorialMenu: '튜토리얼 메뉴',
        replayDesktop: mac => `${mac ? '메뉴 막대' : '창 메뉴 막대'}의 <b>튜토리얼</b> 메뉴`,
        replayWeb: '<b>⋯</b> 문서 메뉴 ▸ <b>튜토리얼</b>',
        replay: where => `${where}에서 언제든 튜토리얼을 다시 볼 수 있습니다. <b>기본</b> 또는 <b>고급 도구</b>에 마우스를 올리면 원하는 카테고리로 바로 이동합니다.`,
        menu: { file: '파일', edit: '편집', view: '보기', tutorial: '튜토리얼', help: '도움말', more: '⋯ 메뉴',
            cont: '튜토리얼 계속', basics: '기본', adv: '고급 도구', restart: '처음부터 다시 시작' },
    },
};

const ICON = {
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    min: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 12h12"/></svg>',
    prev: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>',
    next: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>',
    skip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 18 7-6-7-6zM13 18l7-6-7-6z"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m19 18-7-6 7-6zM11 18l-7-6 7-6z"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5 10 17 19 7"/></svg>',
    flag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4h11l-1.5 4L16 12H5"/></svg>',
    guide: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.4M12 17h.01"/></svg>',
};
const ARROW_SVG = `<svg viewBox="0 0 64 64"><g class="vg-arrow-body"><path d="M6 26h30V12l24 20-24 20V38H6z" fill="#3d7bff" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></g></svg>`;
const HAND_SVG = `<svg viewBox="0 0 34 40" width="34" height="40"><path d="M3 2 3 30 10 23 15 35 20 33 15 21 25 21Z" fill="#fff" stroke="#111" stroke-width="2" stroke-linejoin="round"/></svg><i class="vg-ripple"></i>`;

/** A mouse drawing with the buttons a step teaches highlighted. */
export function mouseSvg({ left = false, wheel = false, right = false, scroll = false } = {}) {
    const on = '#3d7bff', off = 'rgba(128,136,150,.18)';
    return `<svg viewBox="0 0 74 106" aria-hidden="true">
        <rect x="3" y="3" width="68" height="100" rx="34" fill="none" stroke="currentColor" stroke-opacity=".5" stroke-width="3"/>
        <path d="M37 4v38H4.5C6 20 19 5 37 4z" fill="${left ? on : off}"/>
        <path d="M37 4v38h32.5C68 20 55 5 37 4z" fill="${right ? on : off}"/>
        <rect x="31" y="14" width="12" height="22" rx="6" fill="${wheel || scroll ? on : 'var(--vg-card)'}" stroke="currentColor" stroke-opacity=".55" stroke-width="2"/>
        ${scroll ? '<path d="M37 48v14m-5-5 5 5 5-5M37 6v-3" stroke="#3d7bff" stroke-width="2.5" fill="none" stroke-linecap="round"/>' : ''}
        <path d="M4 42h66" stroke="currentColor" stroke-opacity=".35" stroke-width="2"/>
    </svg>`;
}

function platformInfo() {
    const raw = `${navigator.userAgentData?.platform || ''} ${navigator.platform || ''} ${navigator.userAgent || ''}`.toLowerCase();
    const mac = /mac|iphone|ipad/.test(raw);
    return { mac, name: mac ? 'mac' : (/win/.test(raw) ? 'windows' : 'linux'), mod: mac ? '⌘' : 'Ctrl', alt: mac ? '⌥' : 'Alt', shift: mac ? '⇧' : 'Shift' };
}

function roundedRect({ x, y, w, h }, r) {
    r = Math.max(0, Math.min(r, w / 2, h / 2));
    return `M${x + r} ${y}H${x + w - r}A${r} ${r} 0 0 1 ${x + w} ${y + r}V${y + h - r}A${r} ${r} 0 0 1 ${x + w - r} ${y + h}H${x + r}A${r} ${r} 0 0 1 ${x} ${y + h - r}V${y + r}A${r} ${r} 0 0 1 ${x + r} ${y}Z`;
}
const inflate = (rect, pad) => ({ x: rect.x - pad, y: rect.y - pad, w: rect.w + 2 * pad, h: rect.h + 2 * pad });
// An even-odd clip path re-dims the area where two holes overlap, so
// overlapping holes are merged into their bounding box first.
function mergeHoles(rects) {
    const list = rects.map(r => ({ ...r }));
    let merged = true;
    while (merged) {
        merged = false;
        outer: for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
            const a = list[i], b = list[j];
            if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h) {
                const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
                list[i] = { x, y, w: Math.max(a.x + a.w, b.x + b.w) - x, h: Math.max(a.y + a.h, b.y + b.h) - y };
                list.splice(j, 1);
                merged = true;
                break outer;
            }
        }
    }
    return list;
}
const overlap = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
const inside = (p, r) => p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h;
const round = r => r && ({ x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.w), h: Math.round(r.h) });

/* Floating layers of the editor. A target covered by one of them is not shown
   as a target, and the coach card keeps clear of them. */
const LAYER_SELECTOR = '#lm-settings, #modal-container, #lighting-card, #inspector-tool-menu, .context-menu, [role="menu"], [role="listbox"], .tool-search-popover, #analysis-floating';
const PLOTS = ['#msd-plot', '.analysis-floating:not([hidden])', '#density-graph', '.trajectory-energy-overlay:not([hidden])'];
const OBSTACLES = [
    '#modal-container:not(.hidden) .modal', '#lm-settings[open]', '#volume-import[open]', '#lighting-card:not(.hidden)', '#inspector-tool-menu:not([hidden])',
    '#viewport-context-menu:not([hidden])', '.context-menu:not([hidden])', '#editor-menu-bar details[open] > :not(summary)', '.tool-search-popover:not([hidden])',
];
const KICK_EVENTS = ['input', 'change', 'click', 'pointerup', 'keyup', 'dragend', 'drop'];

export class TutorialEngine {
    constructor({ workspace, lessons, progress, desktop = false, onClose = null }) {
        this.ws = workspace;
        this.lessons = lessons;
        this.desktop = desktop;
        this.onClose = onClose;
        this.platform = platformInfo();
        this.lang = tutorialLanguage();
        this.seen = new Set([...(progress?.completed || []), ...(progress?.skipped || [])]);
        this.completedNow = new Set(progress?.completed || []);
        this.lastStep = progress?.last_step;
        this.li = 0; this.si = 0; this.seq = 0;
        this.state = 'idle';
        this.lastLayout = '';
        this.stepDone = false;
        this.pollAt = 0;
        this.samples = new Map();
        this.explorer = null;
        this.collapsed = false;
        this.exploreUntil = 0;
        this.mem = {};
        this.lmem = {};
        this.ctx = this.createContext();
        this.build();
        // Tutorial text follows its own language setting ("same as the
        // interface" by default). UI names inside it always match the screen.
        const relabel = () => {
            const lang = tutorialLanguage();
            const uiChanged = this.uiLang !== currentLanguage();
            this.uiLang = currentLanguage();
            if (lang === this.lang && !uiChanged) return;
            this.lang = lang;
            this.rerender();
        };
        this.uiLang = currentLanguage();
        window.addEventListener('v_ase-language-change', relabel);
        window.addEventListener('v_ase-tutorial-language-change', relabel);
    }

    /* ---------- text ---------- */
    t(key, ...args) {
        const table = STRINGS[this.lang] || STRINGS.en;
        const value = table[key] ?? STRINGS.en[key];
        return typeof value === 'function' ? value(...args) : value;
    }
    /** Resolve lesson content: functions of ctx and L() pairs, nested. */
    val(value, depth = 0) {
        if (depth > 4 || value == null) return value;
        if (typeof value === 'function') { try { return this.val(value(this.ctx), depth + 1); } catch (error) { console.warn('Tutorial content', error); return ''; } }
        if (value.__l) return this.val(this.lang === 'ko' ? value.ko : value.en, depth + 1);
        return value;
    }

    /* ---------- identifiers & progress ---------- */
    stepId(li = this.li, si = this.si) {
        const lesson=this.lessons[li], step=lesson.steps[si];
        return `${step.progressGroup || lesson.id}.${step.id}`;
    }
    allStepIds() { return this.lessons.flatMap((lesson, li) => lesson.steps.map((_, si) => this.stepId(li, si))); }
    lessonSeen(li) { return this.lessons[li].steps.every((_, si) => this.seen.has(this.stepId(li, si))); }
    firstUnseen() {
        const next = nextTutorialStep(this.allStepIds(), this.seen, this.lastStep);
        return next ? this.locate(next) : null;
    }
    locate(stepOrLesson) {
        if (!stepOrLesson) return this.firstUnseen() || [0, 0];
        const aliases = {
            'lammps.mass':'lammps.types', 'lammps.apply':'lammps.types',
            'edit.select-ring':'edit.edit-mode', 'edit.active-pick':'edit.rotate-active',
            'edit.pivot-active':'edit.rotate-active', 'supercell.edit-switch':'supercell.edit-pick',
            'rdf.render-with':'rdf.float', 'planar.open-tool':'planar.axis', 'cdd.recipe':'cdd.calculate',
            'insertion':'insertion.batch', 'insertion.contacts':'insertion.relax', 'insertion.allow':'insertion.batch',
            'edit.pivot':'edit.rotate', 'open.recap':'open.drag-many',
            'open.welcome':'view.rotate', 'open.open-options':'open.drag-one',
            'open.as-trajectory':'open.drag-many', 'open.new-tab':'open.drag-many', 'open.switch-tab':'open.drag-many',
            'view.lighting-open':'export.sun-shadow','view.sun-shadow':'export.sun-shadow','view.sun-move':'export.sun-move',
            'export.open-renderer':'export.camera-lock','bonds.open':'bonds.show','rdf.analyze':'rdf.calculate',
            'cdd.difference-tab':'cdd.calculate',
            'export.structure-export':'export.vase-html','overlay.choose-overlay':'overlay.drop-vase'
        };
        const [lessonId, stepId] = String(aliases[stepOrLesson] || stepOrLesson).split('.');
        const li = this.lessons.findIndex(lesson => lesson.id === lessonId ||
            lesson.steps.some(step=>step.progressGroup===lessonId));
        if (li < 0) return this.firstUnseen() || [0, 0];
        const si = stepId ? Math.max(0, this.lessons[li].steps.findIndex(step => step.id === stepId)) : 0;
        return [li, si];
    }
    async save(update) {
        try {
            await fetch('/api/tutorial/progress', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Vase-Capability': new URLSearchParams(location.search).get('workspace_id') || new URLSearchParams(location.search).get('session_id') }, body: JSON.stringify(update) });
        } catch {}
        try { window.opener?.postMessage({ type: 'v_ase:tutorial-progress' }, location.origin); } catch {}
    }
    markSeen(ids, kind = 'completed') {
        const fresh = ids.filter(id => !this.seen.has(id) || (kind === 'completed' && !this.completedNow.has(id)));
        ids.forEach(id => { this.seen.add(id); if (kind === 'completed') this.completedNow.add(id); });
        if (fresh.length) void this.save({ [kind]: fresh });
    }

    /* ---------- context handed to lesson code ---------- */
    createContext() {
        const engine = this;
        const ctx = {
            engine,
            get ws() { return engine.ws; },
            get entry() { return engine.ws.tabs.get(engine.ws.activeSessionId); },
            get frame() { return ctx.entry?.pane || null; },
            get win() { return ctx.frame?.contentWindow || null; },
            get doc() { return ctx.win?.document || null; },
            get app() { return ctx.win?.__ASE_APP__ || null; },
            get platform() { return engine.platform; },
            get desktop() { return engine.desktop; },
            get lang() { return engine.lang; },
            get direction() { return engine.direction; },
            get mem() { return engine.mem; },
            get lmem() { return engine.lmem; },
            $: sel => ctx.doc?.querySelector(sel) || null,
            $$: sel => [...(ctx.doc?.querySelectorAll(sel) || [])],
            sleep,
            /** Polls cond() until truthy; rejects after timeout. */
            async until(cond, timeout = 15000, message = 'The app did not respond in time.') {
                const end = performance.now() + timeout;
                while (performance.now() < end) {
                    try { const value = await cond(); if (value) return value; } catch {}
                    await sleep(40);
                }
                throw new Error(message);
            },
            async ready() {
                return ctx.until(() => {
                    const app = ctx.app;
                    return app?.collaborationReady && app.workspaceRecoveryAcknowledged && !app.state?.modeSwitchInFlight ? app : null;
                }, 30000, 'The tutorial document did not finish loading.');
            },
            async sample(key, options = {}) { return engine.ensureSample(key, options); },
            async apply(command) {
                const app = await ctx.ready();
                const bridge = ctx.win?.v_aseAI;
                if (!bridge?.apply) throw new Error('The editor bridge is unavailable.');
                const result = await bridge.apply(command);
                return result ?? app;
            },
            async mode(mode) {
                const app = await ctx.ready();
                const view = mode === 'view';
                if (Boolean(app.state.vizOnly) !== view) {
                    await app.switchRuntimeMode(view);
                    await ctx.until(() => !app.state.modeSwitchInFlight && Boolean(app.state.vizOnly) === view, 15000);
                }
            },
            closeModal() {
                const app = ctx.app;
                const container = ctx.$('#modal-container');
                if (container && !container.classList.contains('hidden')) {
                    // A chooser's own Cancel settles the app's open-file queue;
                    // the generic close button may not.
                    (ctx.$('#open-file-cancel') || ctx.$('#open-batch-cancel') || ctx.$('#html-export-cancel')
                        || ctx.$('#overlay-cancel') || ctx.$('#modal-close'))?.click();
                    if (!container.classList.contains('hidden')) app?.closeModal?.();
                }
                engine.releaseOpenQueue();
            },
            closePopovers() {
                const card = ctx.$('#lighting-card');
                if (card && !card.classList.contains('hidden')) ctx.$('#btn-lighting-close')?.click();
                ctx.$$('#editor-menu-bar details[open]').forEach(menu => { menu.open = false; });
                if (ctx.app?.toolSearchOpen) ctx.app.setToolSearchOpen?.(false);
            },
            route(route, options) {
                const app = ctx.app;
                app?.setInspectorCollapsed?.(false);
                app?.openEditorRoute?.(route, options || {});
            },
            routeIs(route) { return ctx.app?.editorRoute === route && !ctx.doc?.body.classList.contains('inspector-collapsed'); },
            inspector(open = true) { ctx.app?.setInspectorCollapsed?.(!open); },
            select(indices) {
                const app = ctx.app;
                if (!app) return;
                if (!indices?.length) { app.clearAtomSelection?.(); app.updateSelectionVisuals?.(); app.updateUI?.(); return; }
                app.applySelectionAction({ references: indices, mode: 'replace', origin: 'semantic' });
            },
            selected() { try { return ctx.app?.selectedAtomIndices?.() || []; } catch { return []; } },
            focusViewport() {
                try { ctx.frame?.focus(); ctx.app?.renderer?.domElement?.focus({ preventScroll: true }); } catch {}
            },
            visible(sel) {
                const el = typeof sel === 'string' ? ctx.$(sel) : sel;
                if (!el) return false;
                const rect = el.getBoundingClientRect();
                return rect.width > 0 && rect.height > 0 && ctx.win.getComputedStyle(el).visibility !== 'hidden';
            },
            modalOpen() { const c = ctx.$('#modal-container'); return Boolean(c && !c.classList.contains('hidden')); },
            click(sel) { const el = typeof sel === 'string' ? ctx.$(sel) : sel; el?.click(); return Boolean(el); },
            setValue(sel, value) {
                const el = typeof sel === 'string' ? ctx.$(sel) : sel;
                if (!el) return false;
                el.value = value;
                el.dispatchEvent(new ctx.win.Event('input', { bubbles: true }));
                el.dispatchEvent(new ctx.win.Event('change', { bubbles: true }));
                return true;
            },
            /** The camera's viewing direction in world space. */
            viewDir() {
                const camera = ctx.app?.renderer?.camera;
                if (!camera) return null;
                const v = new camera.position.constructor(0, 0, -1).applyQuaternion(camera.quaternion);
                return [v.x, v.y, v.z];
            },
            /** True when the camera looks roughly horizontally (a slab seen from the side). */
            sideView() { const d = ctx.viewDir(); return Boolean(d) && Math.abs(d[2]) < 0.3; },
            fetchSample: fetchTutorialSample,
            explorer(options) { return engine.openExplorer(options); },
            closeExplorer() { engine.explorer?.close(); engine.explorer = null; },
            /* Show-me helpers: real DOM events through the editor's own handlers. */
            viewportCenter() {
                const rect = ctx.app?.renderer?.domElement?.getBoundingClientRect();
                return rect ? { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2, rect } : null;
            },
            press(key) {
                const win = ctx.win, target = ctx.doc?.activeElement && ctx.doc.activeElement !== ctx.doc.body ? ctx.doc.activeElement : ctx.app?.renderer?.domElement;
                if (!win || !target) return;
                const code = key === '.' ? 'Period' : key.length === 1 ? (/\d/.test(key) ? `Digit${key}` : `Key${key.toUpperCase()}`) : key;
                for (const type of ['keydown', 'keyup']) target.dispatchEvent(new win.KeyboardEvent(type, { key, code, bubbles: true, cancelable: true }));
            },
            pointerTo(x, y) {
                const canvas = ctx.app?.renderer?.domElement, win = ctx.win;
                if (!canvas || !win) return;
                canvas.dispatchEvent(new win.PointerEvent('pointermove', { clientX: x, clientY: y, bubbles: true, pointerType: 'mouse', pointerId: 1, isPrimary: true }));
            },
            async glide(from, to, ms = 500) {
                const steps = Math.max(6, Math.round(ms / 30));
                for (let i = 1; i <= steps; i++) {
                    const t = i / steps;
                    ctx.pointerTo(from.x + (to.x - from.x) * t, from.y + (to.y - from.y) * t);
                    await sleep(ms / steps);
                }
            },
            async wheel(deltaY, count = 4) {
                const canvas = ctx.app?.renderer?.domElement, c = ctx.viewportCenter(), win = ctx.win;
                if (!canvas || !c) return;
                for (let i = 0; i < count; i++) {
                    canvas.dispatchEvent(new win.WheelEvent('wheel', { deltaY, deltaMode: 0, clientX: c.x, clientY: c.y, bubbles: true, cancelable: true }));
                    await sleep(50);
                }
            },
            mod: engine.platform.mod,
            toast(text, ms) { engine.toast(engine.val(text), ms); },
        };
        return ctx;
    }

    /* ---------- tutorial documents ---------- */
    async ensureSample(key, { mode = 'view', files = null, format = '', fresh = false, precision = 'float32', prepare = null } = {}) {
        const ctx = this.ctx;
        const spec = files || [key];
        let app = ctx.app;
        const record = app && this.samples.get(app.sessionId);
        if (record && record.key === key && !fresh) {
            await ctx.ready();
            await ctx.mode(mode);
            return app;
        }
        this.setStatus(this.t('loading'), 'busy');
        const ws = this.ws;
        const previous = [...ws.tabs.keys()];
        const state = await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source_session_id: ws.activeSessionId }),
        });
        try {
            let data;
            if (key === 'LOCPOT' && !files && mode === 'view') {
                data = await ws.request(`/api/tutorial/locpot/${encodeURIComponent(state.session_id)}`, { method: 'POST' });
            } else if (spec.length === 1) {
                const file = await ctx.fetchSample(spec[0]);
                data = await ws.uploadFileToSession(state.session_id, file, format, ':', precision, mode);
            } else {
                // Same server path as the editor's "One trajectory" import.
                for (const name of spec) {
                    const file = await ctx.fetchSample(name);
                    const params = new URLSearchParams({ filename: file.name, index: ':', volumetric_precision: precision });
                    data = await ws.request(`/api/file/append/${encodeURIComponent(state.session_id)}?${params}`, {
                        method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
                }
            }
            state.title = data?.loaded_file?.filename || spec[0];
            state.empty = false;
        } catch (error) {
            await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions/${encodeURIComponent(state.session_id)}/close`, { method: 'POST' }).catch(() => {});
            throw error;
        }
        ws.addDocument(state);
        ws.activateDocument(state.session_id);
        await this.discardTabs(previous);
        app = await ctx.ready();
        await sleep(60);
        await ctx.mode(mode);
        if (prepare) { try { await prepare(ctx, app); } catch (error) { console.warn('Sample preparation', error); } }
        this.samples.set(app.sessionId, { key });
        return app;
    }

    /** Remove tutorial tabs without save prompts; tutorial documents are scratch. */
    async discardTabs(ids) {
        const ws = this.ws;
        for (const id of ids) {
            const entry = ws.tabs.get(id);
            if (!entry || id === ws.activeSessionId) continue;
            try {
                await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions/${encodeURIComponent(id)}/close`, { method: 'POST' });
            } catch {}
            try { entry.pane.contentWindow?.postMessage({ type: 'v_ase:workspace-dispose' }, location.origin); } catch {}
            entry.tab.remove(); entry.pane.remove(); ws.tabs.delete(id);
            this.samples.delete(id);
        }
        ws.syncCloseButtons?.();
        this.releaseOpenQueue();
    }

    /**
     * The editor's open-file queue lives in this window and waits for the
     * user's choice in a chooser. If that chooser's document was discarded or
     * its dialog is gone, nothing can settle it, and every later open would
     * wait behind it. Release such an orphaned entry.
     */
    releaseOpenQueue() {
        const queue = window.__vaseFileOpenQueue;
        const active = queue?.active;
        if (!queue?.running || !active) return Promise.resolve();
        const doc = active.app?.renderer?.domElement?.ownerDocument;
        const alive = doc?.defaultView && [...this.ws.tabs.values()].some(entry => entry.pane?.contentDocument === doc);
        const container = doc?.getElementById?.('modal-container');
        const dialogOpen = Boolean(container && !container.classList.contains('hidden'));
        if (alive && (dialogOpen || !active.mergeable)) return Promise.resolve();
        return new Promise(resolve => setTimeout(() => {
            // Re-check: a chooser may have been replaced by its progress dialog.
            const stillOpen = container && !container.classList.contains('hidden');
            if (queue.active === active && !(alive && (stillOpen || !active.mergeable))) {
                active.resolvers?.forEach(done => { try { done(); } catch {} });
                queue.active = null; queue.pending = []; queue.running = false;
            }
            resolve();
        }, 250));
    }

    /** A blank document for the file-opening lesson. */
    async ensureBlank() {
        const ws = this.ws;
        const app = this.ctx.app;
        if (app && !app.hasScratchContent?.() && ws.tabs.size === 1) return app;
        const previous = [...ws.tabs.keys()];
        await ws.createDocument({ activate: true });
        await this.discardTabs(previous);
        return this.ctx.ready();
    }

    openExplorer(options) {
        this.explorer?.close();
        this.explorer = createExplorer({ ...options, engine: this, ctx: this.ctx, root: this.root.querySelector('.vg-windows') });
        return this.explorer;
    }

    /* ---------- DOM ---------- */
    build() {
        const root = document.createElement('div');
        root.id = 'vg-root';
        root.setAttribute('data-i18n-skip', '');
        root.innerHTML = `
            <div class="vg-scrim" aria-hidden="true"></div>
            <div class="vg-windows"></div>
            <div class="vg-rings"></div>
            <div class="vg-arrow" hidden>${ARROW_SVG}</div>
            <div class="vg-hand">${HAND_SVG}</div>
            <div class="vg-drag-ghost" hidden></div>
            <button class="vg-suggest" type="button" hidden></button>
            <section class="vg-card" role="dialog" aria-modal="false" aria-labelledby="vg-title" hidden></section>
            <button class="vg-mini" type="button" hidden></button>
            <nav class="vg-hud" aria-label="Tutorial progress"></nav>
            <div class="vg-toast" role="status" aria-live="polite"></div>`;
        document.body.appendChild(root);
        // The progress bar is docked in its own strip at the bottom of the
        // window; the documents shrink above it, so it never covers anything.
        document.documentElement.dataset.vgDock = 'true';
        this.root = root;
        this.scrim = root.querySelector('.vg-scrim');
        this.rings = root.querySelector('.vg-rings');
        this.arrow = root.querySelector('.vg-arrow');
        this.hand = root.querySelector('.vg-hand');
        this.ghost = root.querySelector('.vg-drag-ghost');
        this.suggestEl = root.querySelector('.vg-suggest');
        this.card = root.querySelector('.vg-card');
        this.mini = root.querySelector('.vg-mini');
        this.hud = root.querySelector('.vg-hud');
        this.toastEl = root.querySelector('.vg-toast');
        this.card.addEventListener('click', event => this.onCardClick(event));
        this.hud.addEventListener('click', event => this.onHudClick(event));
        this.mini.addEventListener('click', () => this.setCollapsed(false));
        this.suggestEl.addEventListener('click', () => this.fillSuggestion());
        root.addEventListener('change', event => {
            const picker = event.target.closest?.('[data-vg-lang]');
            if (picker) this.switchLanguage(picker.value);
        });
        // The step menu closes on any click outside it and on Esc.
        document.addEventListener('pointerdown', event => {
            if (this.stepMenu && !event.target.closest?.('.vg-step-menu, [data-vg-jump], [data-vg="steps"]')) this.closeStepMenu();
        }, true);
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && this.stepMenu) { event.preventDefault(); event.stopPropagation(); this.closeStepMenu(); }
        }, true);
        // A centred card (category intro) stays centred when the window changes size.
        window.addEventListener('resize', () => {
            if (this.state === 'intro') this.centerCard();
            this.closeStepMenu();
            this.lastLayout = '';
        });
        // Watch the user's own actions in the workspace (outside the editor frame).
        document.addEventListener('pointerdown', event => {
            if (event.target.closest?.('#vg-root')) return;
            this.noteUserPointer(event.clientX, event.clientY);
        }, true);
        for (const type of KICK_EVENTS) document.addEventListener(type, () => this.kick(), true);
        // Clicking Next or the card moves keyboard focus out of the editor.
        // Plain editor keys (view keys, G/R/S, digits, arrows, Esc) typed
        // while the focus is on the guide are handed to the editor, so a
        // keyboard step never silently does nothing.
        document.addEventListener('keydown', event => this.forwardKey(event), true);
        const loop = () => {
            if (this.state === 'closed') return;
            requestAnimationFrame(loop);
            this.tick();
        };
        requestAnimationFrame(loop);
    }

    /** Listen to the editor frame's events, so completion is detected at once. */
    bindDoc() {
        const doc = this.ctx.doc;
        if (doc === this.boundDoc) return;
        this.boundDoc = doc;
        if (!doc) return;
        const offset = () => { const r = this.ctx.frame?.getBoundingClientRect(); return r ? { x: r.left, y: r.top } : { x: 0, y: 0 }; };
        doc.addEventListener('pointerdown', event => { const o = offset(); this.noteUserPointer(event.clientX + o.x, event.clientY + o.y); }, true);
        doc.addEventListener('wheel', event => { const o = offset(); this.noteUserPointer(event.clientX + o.x, event.clientY + o.y, true); }, { capture: true, passive: true });
        for (const type of KICK_EVENTS) doc.addEventListener(type, () => this.kick(), true);
        doc.addEventListener('keydown', () => this.kick(), true);
        doc.addEventListener('v_ase:atom-transform', event => {
            if (this.state !== 'step' || doc !== this.ctx.doc || this.lesson.id !== 'edit') return;
            this.mem.transform = event.detail;
            this.kick();
        });
    }

    forwardKey(event) {
        if (this.state !== 'step' || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
        const target = event.target;
        if (target?.closest?.('input, textarea, select, [contenteditable="true"], .vg-explorer')) return;
        const onGuide = target === document.body || target === document.documentElement || target?.closest?.('#vg-root');
        if (!onGuide) return;
        const key = event.key;
        if (target?.closest?.('button') && (key === 'Enter' || key === ' ' || key === 'Tab')) return;
        const editorKey = /^[a-zA-Z0-9.\-]$/.test(key) || ['Escape', 'Enter', 'Delete', 'Backspace', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', ' '].includes(key);
        if (!editorKey) return;
        const win = this.ctx.win, canvas = this.ctx.app?.renderer?.domElement;
        if (!win || !canvas) return;
        event.preventDefault();
        event.stopPropagation();
        this.ctx.focusViewport();
        const init = { key, code: event.code, shiftKey: event.shiftKey, bubbles: true, cancelable: true };
        const active = this.ctx.doc?.activeElement && this.ctx.doc.activeElement !== this.ctx.doc.body ? this.ctx.doc.activeElement : canvas;
        active.dispatchEvent(new win.KeyboardEvent('keydown', init));
        active.dispatchEvent(new win.KeyboardEvent('keyup', init));
        this.kick();
    }

    /** Re-check completion now and again shortly after asynchronous updates. */
    kick() {
        this.pollAt = 0;
        clearTimeout(this.kickTimer);
        this.kickTimer = setTimeout(() => { this.pollAt = 0; }, 120);
    }

    /** Clicking or scrolling outside the highlighted area lifts the dim for a while. */
    noteUserPointer(x, y, wheel = false) {
        this.kick();
        if (this.state !== 'step') return;
        const holes = this.holes || [];
        if (holes.some(rect => inside({ x, y }, inflate(rect, 8)))) return;
        this.exploreUntil = performance.now() + (wheel ? 4000 : 7000);
        this.lastLayout = '';
    }

    toast(text, ms = 2600) {
        this.toastEl.textContent = text;
        this.toastEl.classList.add('vg-show');
        clearTimeout(this.toastTimer);
        this.toastTimer = setTimeout(() => this.toastEl.classList.remove('vg-show'), ms);
    }

    get lesson() { return this.lessons[this.li]; }
    get step() { return this.lesson?.steps[this.si]; }

    /* ---------- target resolution ---------- */
    /** The visible part of an element: clipped by scrolling ancestors and its window. */
    visibleRect(el) {
        const rect = el.getBoundingClientRect();
        if (rect.width < 1 || rect.height < 1) return null;
        const win = el.ownerDocument.defaultView;
        const style = win.getComputedStyle(el);
        if (style.visibility === 'hidden' || style.display === 'none') return null;
        let x0 = rect.left, y0 = rect.top, x1 = rect.right, y1 = rect.bottom;
        for (let p = el.parentElement; p && p !== el.ownerDocument.documentElement; p = p.parentElement) {
            const s = win.getComputedStyle(p);
            if (s.display === 'contents') continue;
            if (/(auto|scroll|hidden|clip)/.test(`${s.overflowX} ${s.overflowY}`)) {
                const r = p.getBoundingClientRect();
                x0 = Math.max(x0, r.left); y0 = Math.max(y0, r.top); x1 = Math.min(x1, r.right); y1 = Math.min(y1, r.bottom);
            }
            if (s.position === 'fixed') break;
        }
        x0 = Math.max(x0, 0); y0 = Math.max(y0, 0); x1 = Math.min(x1, win.innerWidth); y1 = Math.min(y1, win.innerHeight);
        if (x1 - x0 < 3 || y1 - y0 < 3) return { clipped: true, full: rect };
        return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, full: rect, clipped: (x1 - x0) * (y1 - y0) < rect.width * rect.height * 0.8 };
    }

    /** Hidden behind a modal, popover or menu that does not contain it. */
    covered(el, r) {
        const doc = el.ownerDocument;
        const points = [[r.x + r.w / 2, r.y + r.h / 2], [r.x + Math.min(8, r.w / 3), r.y + r.h / 2]];
        return points.every(([x, y]) => {
            const hit = doc.elementFromPoint(x, y);
            if (!hit || hit === el || el.contains(hit) || hit.contains(el)) return false;
            const layer = hit.closest(LAYER_SELECTOR);
            return Boolean(layer && !layer.contains(el));
        });
    }

    resolve(spec, { primary = false, depth = 0 } = {}) {
        if (!spec || depth > 3) return [];
        const ctx = this.ctx;
        if (typeof spec === 'function' || spec.__l) {
            let value = null;
            try { value = this.val(spec); } catch { value = null; }
            return this.resolve(value, { primary, depth: depth + 1 });
        }
        if (Array.isArray(spec)) return spec.flatMap(item => this.resolve(item, { primary, depth: depth + 1 }));
        const frameRect = ctx.frame?.getBoundingClientRect() || { left: 0, top: 0 };
        const fromElement = (el, inFrame, { occlusion = true } = {}) => {
            if (!el || !el.isConnected) return [];
            const vis = this.visibleRect(el);
            if (primary && vis && (vis.clipped || vis.w === undefined) && !this.scrolled.has(el)) {
                this.scrolled.add(el);
                try { el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' }); } catch {}
            }
            if (!vis || vis.w === undefined) return [];
            if (occlusion && inFrame && this.covered(el, vis)) return [];
            const dx = inFrame ? frameRect.left : 0, dy = inFrame ? frameRect.top : 0;
            return [{ x: vis.x + dx, y: vis.y + dy, w: vis.w, h: vis.h }];
        };
        if (typeof spec === 'string') {
            const nodes = [...(ctx.doc?.querySelectorAll(spec) || [])];
            const el = nodes.find(node => this.visibleRect(node)) || nodes[0];
            return fromElement(el, true);
        }
        // Elements from the editor iframe belong to another realm, so
        // `instanceof Element` is false for them.
        if (spec.nodeType === 1) return fromElement(spec, spec.ownerDocument !== document);
        if (spec.top) {
            const el = [...document.querySelectorAll(spec.top)].find(node => node.getBoundingClientRect().width > 0);
            return fromElement(el, false, { occlusion: false });
        }
        if (spec.viewport) {
            if (ctx.modalOpen() && !spec.evenUnderModal) return [];
            const canvas = ctx.app?.renderer?.domElement;
            const rects = fromElement(canvas, true, { occlusion: false });
            if (rects.length && spec.inset) return [inflate(rects[0], -spec.inset)];
            return rects;
        }
        if (spec.atoms) {
            if (ctx.modalOpen()) return [];
            return this.projectAtoms(typeof spec.atoms === 'function' ? spec.atoms(ctx) : spec.atoms, spec.pad ?? 14);
        }
        if (spec.rect) return [spec.rect];
        return [];
    }

    projectAtoms(indices, pad) {
        const app = this.ctx.app;
        const renderer = app?.renderer;
        const positions = app?.state?.atoms?.positions;
        if (!renderer?.camera || !positions || !indices?.length || !renderer.projectWorldToClient) return [];
        const frameRect = this.ctx.frame.getBoundingClientRect();
        const canvas = renderer.domElement.getBoundingClientRect();
        const Vector = renderer.camera.position.constructor;
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        let context = null;
        try { context = renderer.interactionProjectionContext(-1, -1); } catch {}
        // Atom proxies store coordinates in atomGroup space, exactly as the
        // editor's own box selection projects them.
        const group = renderer.atomMeshes;
        try { group?.updateWorldMatrix?.(true, false); } catch {}
        for (const item of indices) {
            let world = null;
            try {
                if (typeof item === 'object' && item?.kind === 'replica') world = renderer.replicaSelectionPosition(item);
                else {
                    const mesh = renderer.atomMeshByIndex?.get?.(item);
                    if (mesh?.position && group?.matrixWorld) world = new Vector().copy(mesh.position).applyMatrix4(group.matrixWorld);
                    else if (positions[item]) world = renderer.toVisualAtomPosition(positions[item]);
                }
            } catch { world = null; }
            if (!world) continue;
            const p = renderer.projectWorldToClient(world, context || undefined);
            if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
            minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x); minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
        }
        if (!Number.isFinite(minX)) return [];
        // Keep the ring inside the visible canvas.
        const x0 = Math.max(canvas.left, minX - pad), y0 = Math.max(canvas.top, minY - pad);
        const x1 = Math.min(canvas.right, maxX + pad), y1 = Math.min(canvas.bottom, maxY + pad);
        if (x1 - x0 < 6 || y1 - y0 < 6) return [];
        return [{ x: x0 + frameRect.left, y: y0 + frameRect.top, w: x1 - x0, h: y1 - y0 }];
    }

    obstacles() {
        const doc = this.ctx.doc;
        const frameRect = this.ctx.frame?.getBoundingClientRect();
        const list = [];
        if (doc && frameRect) {
            for (const sel of OBSTACLES) {
                for (const el of doc.querySelectorAll(sel)) {
                    const r = el.getBoundingClientRect();
                    if (r.width > 4 && r.height > 4) list.push({ x: r.left + frameRect.left, y: r.top + frameRect.top, w: r.width, h: r.height });
                }
            }
        }
        const explorerRect = this.explorer?.rect();
        if (explorerRect) list.push(explorerRect);
        return list;
    }

    /* ---------- per-frame layout ---------- */
    tick() {
        if (this.state !== 'step' && this.state !== 'busy') return;
        const step = this.step;
        if (!step) return;
        this.bindDoc();
        const now = performance.now();
        // Completion first, so feedback appears in the same frame.
        if (this.state === 'step' && now > this.pollAt) {
            this.pollAt = now + 90;
            if (!this.stepDone && step.done) {
                let done = false;
                try { done = Boolean(step.done(this.ctx)); } catch { done = false; }
                if (done) this.complete();
            }
            this.updateNotes();
        }
        const vw = innerWidth, vh = innerHeight;
        const targets = this.state === 'busy' ? [] : this.resolve(step.target, { primary: true });
        const soft = this.state === 'busy' ? [] : this.resolve(step.also);
        const allowed = this.state === 'busy' ? [] : this.resolve(step.allow);
        const holes = mergeHoles([...targets, ...soft, ...allowed].map(rect => inflate(rect, 6)));
        this.holes = holes;
        const obstacles = this.obstacles();
        // Newly opened plots must remain readable, even after success
        // removes the spotlight and the card grows to show feedback.
        const plots = this.ctx.$$(PLOTS.join(',')).flatMap(el => this.resolve(el));
        // Keep the action in view even if the user is allowed to explore an
        // entire inspector or canvas. A large opening alone is not a good
        // measure of how much of the instruction a card is hiding.
        const focus = this.state === 'busy' ? [] : this.resolve(step.protect);
        // Include the text beside a field. A visible input without its
        // label, unit or checkbox caption can still be ambiguous.
        if (this.state === 'step') {
            for (const rect of [...targets, ...soft]) {
                if (rect.w>265 || rect.h>64) continue;
                const frame = this.ctx.frame?.getBoundingClientRect();
                if (!frame) continue;
                const el = this.ctx.doc?.elementFromPoint(rect.x+rect.w/2-frame.x, rect.y+rect.h/2-frame.y);
                const row = el?.closest('.prop-row,.check-row,.add-atoms-check-row');
                if (row && row.offsetHeight < 95) focus.push(...this.resolve(row));
            }
        }
        // A tool is found by its place in the toolbar. Keep the whole bar in view.
        const tools = this.state === 'step' ? this.resolve('#viewport-tools') : [];
        focus.push(...tools.filter(bar => targets.some(rect => overlap(bar, rect) > rect.w*rect.h*.9)));
        // Keep playback and both rails accessible when feedback expands.
        if (this.state === 'step') focus.push(...this.resolve('#trajectory-panel'));
        const controls = [...targets, ...soft].filter(r => r.w*r.h < vw*vh*.21);
        const critical = [...controls, ...focus, ...plots].map(rect => inflate(rect, 10));
        if (this.demoPoint) critical.push(this.demoPoint);
        // Menu contents live inside the editor iframe, below every guide
        // overlay. Suppress the guide decorations while any menu is open.
        this.menuOpen = this.ctx.$$('#viewport-context-menu:not([hidden]), [role="menu"]:not([hidden]), #editor-menu-bar details[open] > .editor-menu-popover')
            .some(menu=>menu.getClientRects().length>0);
        const observing = this.stepDone || this.collapsed || this.menuOpen;
        const lifted = this.collapsed || observing || now < this.exploreUntil || this.state === 'busy';
        const scrimMode = lifted ? 'none' : (this.val(step.scrim) || (targets.length ? 'dim' : 'light'));
        // On the smallest tutorial windows a full card cannot fit beside a
        // floating graph. Measure the narrow layout before scoring positions.
        const narrow = Boolean(step.narrow) || (plots.length > 0 && vw < 1200);
        if (this.card.classList.contains('vg-narrow') !== narrow) {
            this.card.classList.toggle('vg-narrow', narrow);
            this.cardPos = null;
        }
        const layoutKey = JSON.stringify([vw, vh, critical.map(round), targets.map(round), soft.map(round), holes.map(round), obstacles.map(round),
            scrimMode, observing, this.stepDone, this.collapsed, this.card.offsetHeight, this.card.offsetWidth, this.state]);
        if (layoutKey === this.lastLayout) { this.placeSuggestion(step); return; }
        this.lastLayout = layoutKey;
        if (scrimMode === 'none') {
            this.scrim.classList.add('vg-off');
        } else {
            this.scrim.classList.remove('vg-off');
            this.scrim.classList.toggle('vg-light', scrimMode === 'light');
            const cut = holes.map(rect => roundedRect(rect, 10)).join('');
            this.scrim.style.clipPath = `path(evenodd, "M0 0H${vw}V${vh}H0Z${cut}")`;
        }
        this.drawRings(observing ? [] : targets, observing ? [] : soft, step);
        const primary = targets[0] || null;
        this.placeHud([...holes, ...obstacles]);
        if (this.collapsed) { this.arrow.hidden = true; this.placeSuggestion(step); return; }
        const cardRect = this.placeCard(primary, holes, obstacles, step, critical);
        this.placeArrow(observing ? null : primary, cardRect, step);
        this.placeSuggestion(step);
    }

    drawRings(targets, soft, step) {
        const items = [...targets.map(rect => ({ rect, soft: false })), ...soft.map(rect => ({ rect, soft: true }))];
        while (this.rings.children.length > items.length) this.rings.lastChild.remove();
        while (this.rings.children.length < items.length) {
            const ring = document.createElement('div'); ring.className = 'vg-ring'; this.rings.appendChild(ring);
        }
        items.forEach(({ rect, soft: isSoft }, index) => {
            const ring = this.rings.children[index];
            const r = inflate(rect, 5);
            Object.assign(ring.style, { left: `${r.x}px`, top: `${r.y}px`, width: `${r.w}px`, height: `${r.h}px` });
            ring.classList.toggle('vg-soft', isSoft);
            ring.classList.toggle('vg-done', this.stepDone && !isSoft);
            const label = index === 0 && !isSoft && !this.stepDone ? (this.val(step.label) || '') : '';
            let tag = ring.querySelector('.vg-ring-label');
            if (label && !tag) { tag = document.createElement('span'); tag.className = 'vg-ring-label'; ring.appendChild(tag); }
            if (tag) {
                if (label) { tag.textContent = label; const side = step.labelAt === 'right' && r.x + r.w + 220 < innerWidth; tag.classList.toggle('vg-side', side); tag.classList.toggle('vg-past-arrow', side && this.arrowSide === 'right' && !this.arrow.hidden); tag.classList.toggle('vg-below', !side && r.y < 40); } else tag.remove();
            }
        });
    }

    placeCard(primary, holes, obstacles, step, critical = []) {
        const card = this.card;
        if (card.hidden) return null;
        // A completion changes feedback, never the anchor of the instruction.
        const anchor = this.cardPos;
        if (this.stepDone && anchor?.step === this.stepId() && anchor.vw === innerWidth && anchor.vh === innerHeight) {
            // Feedback adds a few lines. Near the bottom edge the card grows
            // upwards, so the instruction above it stays readable.
            const bottom = innerHeight - this.dockHeight() - 8;
            card.style.maxHeight = `${bottom - 12}px`;
            const h = card.offsetHeight, y = Math.max(12, Math.min(anchor.y, bottom - h));
            const expanded = { ...anchor, y, h };
            if (![...critical, ...obstacles].some(rect => overlap(expanded, rect))) {
                card.style.top = `${Math.round(y)}px`;
                return expanded;
            }
        }
        card.style.maxHeight = `${Math.max(160,innerHeight-this.dockHeight()-24)}px`;
        // A large dialog leaves no free space: the card turns compact (title,
        // status, buttons and a short scrolling text) instead of covering it.
        const crowded = obstacles.some(o => o.w * o.h > innerWidth * innerHeight * 0.3);
        if (card.classList.contains('vg-compact') !== crowded) { card.classList.toggle('vg-compact', crowded); this.cardPos = null; }
        const w = card.offsetWidth, h = card.offsetHeight, vw = innerWidth, vh = innerHeight, gap = 18, m = 12;
        const bottom = vh - this.dockHeight() - m;
        const top = m;
        const fits = r => r.x >= m && r.y >= top && r.x + r.w <= vw - m && r.y + r.h <= bottom;
        const candidates = [];
        const panel = primary && this.resolve('#inspector-pane').find(r => overlap(r,primary));
        const container = primary && (obstacles.find(r => overlap(r,primary)) || panel);
        if (primary && step.place !== 'corner') {
            const cy = Math.min(Math.max(primary.y + primary.h / 2 - h / 2, top), bottom - h);
            const cx = Math.min(Math.max(primary.x + primary.w / 2 - w / 2, m), vw - m - w);
            const order = { right: 0, left: 1, bottom: 2, top: 3 };
            const all = [
                ['right', { x: primary.x + primary.w + gap + 52, y: cy }],
                ['left', { x: primary.x - gap - 52 - w, y: cy }],
                ['bottom', { x: cx, y: primary.y + primary.h + gap + 52 }],
                ['top', { x: cx, y: primary.y - gap - 52 - h }],
            ];
            // A field inside a form has a caption and adjacent controls.
            // Anchor to the form edge at the field's height.
            if (container && container.w < vw*.85) {
                all.unshift(['left', {x:container.x-w-54,y:cy}], ['right', {x:container.x+container.w+54,y:cy}]);
            }
            if (step.side) all.sort((a, b) => (a[0] === step.side ? -1 : b[0] === step.side ? 1 : order[a[0]] - order[b[0]]));
            all.forEach(([side, p]) => candidates.push({ side, key: side, x: p.x, y: p.y, w, h }));
        }
        // Positions are named (a corner, or a side of the target) and worked
        // out again from the window and the target on every layout, so the
        // card follows when the window is resized or the target moves.
        const corners = [
            { side: 'corner', key: 'bottom-left', x: m + 8, y: bottom - h }, { side: 'corner', key: 'bottom-right', x: vw - m - w - 8, y: bottom - h },
            { side: 'corner', key: 'top-right', x: vw - m - w - 8, y: top + 72 }, { side: 'corner', key: 'top-left', x: m + 8, y: top + 72 },
        ].map(c => ({ ...c, w, h }));
        // A top corner can be the only place clear of both a panel and
        // the subject. Clamp it vertically instead of falling off screen.
        for (const c of corners) c.y = Math.max(top, Math.min(c.y, bottom-h));
        if (step.corner === 'right') corners.unshift(corners.splice(1, 1)[0]);
        candidates.push(...corners);
        // Covering the thing to click is far worse than covering open space,
        // and an open popover or dialog is part of what the user is doing.
        const hits = (r, rects) => rects.reduce((n, rect) => n + overlap(r, rect), 0);
        let subject = [], inspector = [];
        const score = r => {
            const obstruction = critical.reduce((sum, rect) => {
                const area = overlap(r, rect);
                return sum + (area ? 1 + area/(rect.w*rect.h) : 0);
            }, 0);
            const distance = primary && step.place !== 'corner' ? Math.hypot(
                r.x + w/2 - primary.x - primary.w/2, r.y + h/2 - primary.y - primary.h/2) : 0;
            return obstruction * vw * vh * 20 + hits(r, holes) + 4*hits(r, obstacles) + hits(r, subject)/20 + hits(r, inspector)/5 + distance;
        };
        const previous = this.cardPos?.step === this.stepId() && anchor.vw === vw && anchor.vh === vh
            ? candidates.find(c => c.key === this.cardPos.key) : null;
        const fixed = previous && { ...previous, x:anchor.x, y:Math.min(anchor.y, bottom-h) };
        const preferred = corners.find(c => c.key === step.corner);
        // Fit into the gap between the structure and the inspector, even
        // when there is not enough room for an arrow.
        for (const rect of critical) {
            for (const [edge,x] of [['before',rect.x-w-2],['after',rect.x+rect.w+2]]) {
                candidates.push({side:'corner',key:edge,x,y:bottom-h,w,h});
                candidates.push({side:'corner',key:edge+'-top',x,y:top,w,h});
            }
        }
        // Fit immediately outside floating plots or a dialog, including
        // on short displays where the only gap is to the left of a plot.
        if (primary && step.place !== 'corner') {
            const clampY = y => Math.max(top,Math.min(y,bottom-h));
            const clampX = x => Math.max(m,Math.min(x,vw-m-w));
            const x = clampX((container?.x ?? primary.x)-w-54);
            const y = clampY(primary.y+primary.h/2-h/2);
            for (const rect of [...critical,...obstacles]) {
                for (const left of [rect.x-w-gap,rect.x+rect.w+gap])
                    candidates.push({side:'corner',key:'beside',x:left,y,w,h});
                for (const above of [rect.y-h-gap,rect.y+rect.h+gap])
                    candidates.push({side:'corner',key:'vertical',x,y:above,w,h});
            }
        }
        const clear = r => r && fits(r) && !hits(r,critical) && !hits(r,obstacles);
        // Preserve the reading position across progress feedback and typing.
        // Yield to a new target or newly opened dialog, even for named corners.
        const anchored = !primary || anchor?.hadTarget;
        let best = anchored && clear(fixed) ? fixed : clear(preferred) ? preferred : null;
        if (!best) {
            // Stay near the control, but beside a structure small enough to
            // be kept in view. Over one that fills the canvas, nearness wins.
            const area = rects => rects.reduce((n, rect) => n + rect.w*rect.h, 0);
            const atoms = this.ctx.app?.state?.atoms?.positions;
            if (atoms?.length && atoms.length <= 5000) subject = this.resolve({ atoms: [...atoms.keys()], pad: 4 });
            const canvas = this.ctx.app?.renderer?.domElement;
            if (canvas && area(subject) > canvas.clientWidth*canvas.clientHeight/4) subject = [];
            inspector = this.resolve('#inspector-pane');
            let bestScore = Infinity;
            for (const c of candidates) {
                if (!fits(c)) continue;
                const s = score(c);
                if (s < bestScore) { bestScore = s; best = c; }
            }
        }
        best ||= { side: 'corner', key: 'fallback', x: m, y: Math.max(top, bottom - h), w, h };
        this.cardPos = { ...best, vw, vh, step: this.stepId(), hadTarget:Boolean(primary) };
        card.style.left = `${Math.round(best.x)}px`;
        card.style.top = `${Math.round(best.y)}px`;
        return best;
    }

    placeArrow(primary, cardRect, step) {
        const arrow = this.arrow;
        const big = primary && (primary.w * primary.h > innerWidth * innerHeight * 0.18);
        if (!primary || !cardRect || step.arrow === false || big || this.stepDone) { arrow.hidden = true; this.arrowSide = null; this.rings.querySelector('.vg-ring-label')?.classList.remove('vg-past-arrow'); return; }
        arrow.hidden = false;
        const size = 56, pad = 8;
        let side = cardRect.side;
        if (side === 'corner') {
            const cx = cardRect.x + cardRect.w / 2, cy = cardRect.y + cardRect.h / 2;
            const px = primary.x + primary.w / 2, py = primary.y + primary.h / 2;
            side = Math.abs(cx - px) > Math.abs(cy - py) ? (cx > px ? 'right' : 'left') : (cy > py ? 'bottom' : 'top');
        }
        // Arrows beside a tab would obscure its neighbour's title.
        if (primary.y < 40 && primary.h < 60) side = 'bottom';
        // Keep the arrow above the rail. The frame edit buttons share its row.
        const owner = this.ctx.frame?.getBoundingClientRect();
        const target = owner && this.ctx.doc?.elementFromPoint(
            primary.x+primary.w/2-owner.x,primary.y+primary.h/2-owner.y);
        if (target?.closest('.frame-rail')) side = 'top';
        // Point at a tool from the open side of the vertical toolbar.
        if (target?.closest('#viewport-tools')) side = 'right';
        let x, y, rot;
        if (side === 'right') { x = primary.x + primary.w + pad; y = primary.y + primary.h / 2 - size / 2; rot = 180; }
        else if (side === 'left') { x = primary.x - pad - size; y = primary.y + primary.h / 2 - size / 2; rot = 0; }
        else if (side === 'bottom') { x = primary.x + primary.w / 2 - size / 2; y = primary.y + primary.h + pad; rot = 270; }
        else { x = primary.x + primary.w / 2 - size / 2; y = primary.y - pad - size; rot = 90; }
        // Point in from the row margin without covering a short field label.
        if (owner && side === 'left' && primary.h <= 64) {
            const row = target?.closest('.prop-row,.check-row,.add-atoms-check-row');
            if (row && row.offsetHeight < 95) {
                x = Math.min(x,owner.left + row.getBoundingClientRect().left - pad - size);
                if (x < 4 || overlap({x,y,w:size,h:size},cardRect)) {
                    arrow.hidden = true;
                    this.arrowSide = null;
                    return;
                }
            }
        }
        // Adjacent actions (especially Cancel) must remain legible.
        const under = owner && this.ctx.doc?.elementFromPoint(
            x + size/2 - owner.x, y + size/2 - owner.y);
        if (under?.closest('button,input,select,[role=menuitem]') && under !== target) {
            arrow.hidden = true;
            this.arrowSide = null;
            return;
        }
        this.arrowSide = side;
        this.rings.querySelector('.vg-ring-label.vg-side')?.classList.toggle('vg-past-arrow', side === 'right');
        x = Math.max(4, Math.min(innerWidth - size - 4, x)); y = Math.max(4, Math.min(innerHeight - size - 4, y));
        arrow.style.left = `${Math.round(x)}px`;
        arrow.style.top = `${Math.round(y)}px`;
        arrow.style.transform = `rotate(${rot}deg)`;
    }

    /** The progress bar stays docked; the folded guide sits directly above it. */
    placeHud() {
        if (this.collapsed) this.mini.style.bottom = `${this.dockHeight() + 12}px`;
    }

    /* ---------- suggestion chip ---------- */
    placeSuggestion(step) {
        const chip = this.suggestEl;
        const s = this.state === 'step' && !this.stepDone && !this.collapsed && !this.menuOpen ? this.val(step?.suggest) : null;
        const el = s && this.ctx.$(s.target);
        const rect = el && this.resolve(el)[0];
        if (!s || !rect || el.value === s.value || this.ctx.modalOpen()) { chip.hidden = true; return; }
        const text = `${esc(this.t('suggested'))}: <b>${esc(s.value)}</b><i>${esc(this.t('fill'))}</i>`;
        if (chip.dataset.html !== text) { chip.innerHTML = text; chip.dataset.html = text; }
        chip.hidden = false;
        const ch = chip.offsetHeight || 26;
        const y = rect.y - ch - 8 >= 4 ? rect.y - ch - 8 : rect.y + rect.h + 8;
        chip.style.left = `${Math.round(Math.max(6, Math.min(innerWidth - chip.offsetWidth - 6, rect.x)))}px`;
        chip.style.top = `${Math.round(y)}px`;
    }

    fillSuggestion() {
        const s = this.val(this.step?.suggest);
        const el = s && this.ctx.$(s.target);
        if (!el) return;
        el.focus({ preventScroll: true });
        el.value = s.value;
        el.dispatchEvent(new this.ctx.win.Event('input', { bubbles: true }));
        el.dispatchEvent(new this.ctx.win.Event('change', { bubbles: true }));
        this.kick();
    }

    /* ---------- demonstrations ---------- */
    stopDemo() {
        this.demoPoint = null;
        this.hand.classList.remove('vg-show', 'vg-press', 'vg-hold');
        this.ghost.hidden = true;
    }

    // Demonstrations use the live editor in the active tab. Pointer coordinates
    // are in the workspace, even when the target lives inside the editor frame.
    demonstration(trigger, current) {
        const base = this.ctx;
        const demo = Object.create(base);
        const check = () => {
            if (!current()) throw new DOMException('Step changed', 'AbortError');
        };
        demo.sleep = async ms => { await sleep(ms); check(); };
        const label = value => {
            this.ghost.textContent = value || '';
            this.ghost.hidden = !value;
        };
        const position = ({x,y}) => {
            this.hand.style.left = x + 'px';
            this.hand.style.top = y + 'px';
            this.ghost.style.left = Math.min(x, innerWidth - this.ghost.offsetWidth - 22) + 'px';
            this.ghost.style.top = Math.min(y, innerHeight - 66) + 'px';
        };
        const start = trigger.getBoundingClientRect();
        let cursor = { x:start.x + start.width/2, y:start.y + start.height/2 };
        position(cursor);
        this.hand.classList.add('vg-show');
        const glide = async (next, ms, frame) => {
            check();
            const begin = performance.now();
            let t = 0;
            while (t < 1) {
                await new Promise(resolve => requestAnimationFrame(resolve));
                check();
                t = Math.min(1, (performance.now() - begin) / ms);
                const f = t*t*(3-2*t);
                const pt = { x:cursor.x + (next.x-cursor.x)*f, y:cursor.y + (next.y-cursor.y)*f };
                position(pt);
                frame?.(pt,f);
            }
            cursor = next;
        };
        const press = () => {
            this.hand.classList.remove('vg-press');
            void this.hand.offsetWidth;
            this.hand.classList.add('vg-press');
        };
        const target = async (spec, fx=.5, fy=.5) => {
            check();
            const el = typeof spec === 'string' ? base.$(spec) : spec?.nodeType ? spec : null;
            if (el && !this.resolve(el).length) {
                el.scrollIntoView({block:'center',inline:'nearest'});
                await demo.sleep(250);
            }
            const box = this.resolve(spec)[0] || this.resolve(el?.closest?.('label'))[0];
            if (!box) throw new Error(typeof spec === 'string' ? spec : this.lang === 'ko' ? '대상이 보이지 않습니다.' : 'Control is out of view.');
            return { x:box.x+fx*box.w, y:box.y+fy*box.h };
        };
        demo.point = async (spec, text='', click=true, fx=.5, fy=.5) => {
            label(text);
            const pt = await target(spec,fx,fy);
            this.demoPoint = {x:pt.x-20, y:pt.y-20, w:40, h:40};
            this.kick();
            await glide(pt, Math.min(1060,440+Math.hypot(pt.x-cursor.x,pt.y-cursor.y)*.55));
            await demo.sleep(155);
            if (click) press();
            await demo.sleep(150);
        };
        demo.click = async spec => {
            await demo.point(spec);
            const result = base.click(spec);
            await demo.sleep(320);
            return result;
        };
        demo.setValue = async (spec, value) => {
            const el = typeof spec === 'string' ? base.$(spec) : spec;
            await demo.point(el);
            label([...el.options || []].find(o => o.value === value)?.textContent || String(value));
            await demo.sleep(420);
            base.setValue(el, value);
            await demo.sleep(350);
            label('');
        };
        demo.shortcutKey = async key => {
            base.focusViewport();
            const apple = base.platform.mac;
            label((apple ? '⌘' : 'Ctrl+') + key.toUpperCase());
            await demo.sleep(520);
            for (const type of ['keydown','keyup']) base.app.renderer.domElement.dispatchEvent(
                new base.win.KeyboardEvent(type,{key,code:'Key'+key.toUpperCase(),ctrlKey:!apple,
                    metaKey:apple,bubbles:true,cancelable:true}));
            await demo.sleep(620);
            label('');
        };
        demo.typeKeys = async (keys, confirm=true) => {
            base.focusViewport();
            let text = '';
            for (const key of [...keys, ...(confirm ? ['Enter'] : [])]) {
                await demo.sleep(240);
                text += (text ? '  ' : '') + key.toUpperCase();
                label(text);
                await demo.sleep(160);
                base.press(key);
            }
            await demo.sleep(420);
            label('');
        };
        // Use the same one-shot keyboard + pointer path as a learner. The
        // first move establishes the angle, a single click commits the preview.
        demo.tryTransform = async (spec, key) => {
            const app = base.app;
            const canvas = app.renderer.domElement;
            const offset = base.win.frameElement.getBoundingClientRect();
            const send = (type, p) => canvas.dispatchEvent(new base.win.PointerEvent(type, {
                clientX: p.x - offset.left, clientY: p.y - offset.top,
                button: type === 'pointermove' ? -1 : 0, buttons: type === 'pointerdown' ? 1 : 0,
                pointerId: 2, pointerType: 'mouse', bubbles: true, isPrimary: true, cancelable: true
            }));
            await demo.point(spec, '', false, .76, .5);
            send('pointermove', cursor);
            await demo.typeKeys(key, false);
            if (app.transform.mode === 'IDLE') throw new Error('Could not start the transform');
            const start = {...cursor};
            const pivot = app.state.rotationScreenPivot;
            const x = start.x - offset.left - pivot.x, y = start.y - offset.top - pivot.y;
            const move = p => send('pointermove', p);
            move(start);
            for (const amount of [.65, -.42, 1]) {
                let dx = 0, dy = -45 * amount;
                if (key === 'r') {
                    const angle = -.55 * amount;
                    dx = x * (Math.cos(angle) - 1) - y * Math.sin(angle);
                    dy = y * (Math.cos(angle) - 1) + x * Math.sin(angle);
                } else if (key === 's') {
                    dx = x * .22 * amount;
                    dy = y * .22 * amount;
                }
                await glide({x: start.x + dx, y: start.y + dy}, 640, move);
            }
            await demo.sleep(330);
            press();
            send('pointerdown', cursor);
            send('pointerup', cursor);
            await app.pendingApply;
        };
        demo.dragTool = async (spec,axis,dx,dy) => {
            if (axis) await demo.typeKeys(axis,false);
            await demo.point(spec, '', true, .76, .5);
            const canvas = base.app.renderer.domElement;
            const offset = base.win.frameElement.getBoundingClientRect();
            const send = (type,p) => canvas.dispatchEvent(new base.win.PointerEvent(type,{
                clientX:p.x-offset.left,clientY:p.y-offset.top,button:0,buttons:type==='pointerup'?0:1,
                pointerId:2,pointerType:'mouse',bubbles:true,isPrimary:true,cancelable:true
            }));
            send('pointerdown',cursor);
            try {
                await glide({x:cursor.x+dx,y:cursor.y+dy},1300,p=>send('pointermove',p));
                await demo.sleep(300);
                send('pointerup',cursor);
                await base.app.pendingApply;
            } catch (error) {
                if (base.app.pointerTransformGesture==='dragging') send('pointercancel',cursor);
                throw error;
            }
        };
        demo.dragFiles = async names => {
            const explorer = this.explorer;
            const row = i => ({rect:explorer.rowRect(names[i])});
            await demo.point(row(0),'',true,.25);
            explorer.select([names[0]]);
            if (names.length > 1) {
                await demo.point(row(names.length-1),'Shift',true,.25);
                explorer.select(names);
                await demo.sleep(400);
            }
            await demo.point(row(Math.floor(names.length/2)),'',true,.28);
            this.hand.classList.add('vg-hold');
            label(names.length === 1 ? names[0] : (this.lang === 'ko' ? '파일 8개' : '8 files'));
            const view = this.resolve({viewport:true})[0];
            const x = Math.max(view.x+view.w*.58,explorer.rect().x+explorer.rect().w+45);
            await glide({x:Math.min(view.x+view.w-30,x),y:view.y+view.h*.64},1320);
            await demo.sleep(250);
            press();
            this.hand.classList.remove('vg-hold');
            label('');
            await explorer.drop(names);
            await demo.sleep(430);
        };
        demo.select = async indices => {
            const spec = {atoms:indices,pad:9};
            if (indices.length > 1) {
                await demo.point(spec,'',true,0,0);
                this.hand.classList.add('vg-hold');
                const end = await target(spec,1,1);
                const box = document.createElement('div');
                box.className = 'vg-selection-demo';
                this.root.append(box);
                const from = {...cursor};
                try {
                    await glide(end,1050,pt => Object.assign(box.style,{left:from.x+'px', top:from.y+'px',
                        width:(pt.x-from.x)+'px',height:(pt.y-from.y)+'px'}));
                } finally { box.remove(); }
                this.hand.classList.remove('vg-hold');
            } else await demo.point(spec);
            base.select(indices);
            await demo.sleep(400);
        };
        demo.orbit = async (pan=false) => {
            await demo.point({viewport:true},pan ? (this.lang==='ko' ? '오른쪽 버튼' : 'Right drag') :
                (this.lang==='ko' ? '휠 버튼' : 'Middle drag'),true,.62,.59);
            const r = base.app.renderer;
            const {camera,controls} = r;
            const start = camera.position.clone(), center = controls.target.clone();
            const up = camera.up.clone().normalize(), dir = start.clone().sub(center);
            const right = dir.clone().cross(up).normalize();
            await glide(await target({viewport:true},.39,.38),1200,(_,t) => {
                if (pan) {
                    const delta = right.clone().multiplyScalar(4*t);
                    controls.target.copy(center).add(delta);
                    camera.position.copy(start).add(delta);
                } else {
                    camera.position.copy(dir).applyAxisAngle(right,.48*t).applyAxisAngle(up,.65*t).add(center);
                    camera.lookAt(center);
                }
                // The tumble controller's update() is a no-op. Publish the
                // same change as a drag so camera lock and framing respond.
                controls.onChange();
            });
            label('');
        };
        return demo;
    }

    /* ---------- card ---------- */
    lessonLabel(li = this.li) {
        const lesson = this.lessons[li];
        const group = this.t(lesson.group === 'advanced' ? 'advanced' : 'basics');
        return { group, index: li + 1, total: this.lessons.length, title: this.val(lesson.title) };
    }

    renderCard() {
        const step = this.step, lesson = this.lesson;
        const { group, index, total, title } = this.lessonLabel();
        const nSteps = lesson.steps.length;
        const lastInLesson = this.si === nSteps - 1;
        const lastOverall = lastInLesson && this.li === this.lessons.length - 1;
        const body = this.val(step.body);
        const shortcut = this.val(step.shortcut);
        const segments = lesson.steps.map((_, i) => `<i class="${i < this.si ? 'vg-past' : i === this.si ? 'vg-now' : ''}"></i>`).join('');
        this.card.style.maxHeight = `${Math.max(160,innerHeight-this.dockHeight()-24)}px`;
        this.card.classList.toggle('vg-wide', Boolean(step.wide));
        this.card.classList.toggle('vg-transform', this.lesson.id==='edit');
        this.card.classList.toggle('vg-narrow', Boolean(step.narrow));
        this.hud.classList.remove('vg-hud-guide');
        this.card.classList.remove('vg-intro');
        this.card.innerHTML = `
            <header class="vg-card-head">
                <span class="vg-chip" title="${esc(this.t('category', index, total))}">${esc(group)} · ${index}/${total}</span>
                <span class="vg-cat-title">${esc(title)}</span>
                ${this.languageToggle('card')}
                <button class="vg-icon-btn" type="button" data-vg="min" aria-label="${esc(this.t('minimize'))}" title="${esc(this.t('minimize'))}">${ICON.close}</button>
            </header>
            <div class="vg-steps" aria-label="${esc(this.t('step', this.si + 1, nSteps))}">${segments}<span>${esc(this.t('step', this.si + 1, nSteps))}</span></div>
            <div class="vg-card-body">
                <h2 id="vg-title">${esc(this.val(step.title))}</h2>
                ${body || ''}
                ${shortcut ? `<div class="vg-shortcut">${shortcut}</div>` : ''}
            </div>
            <div class="vg-needs" hidden></div>
            <div class="vg-status" aria-live="polite"><span class="vg-dot"></span><span class="vg-status-text"></span></div>
            <div class="vg-nav">
                ${step.showMe ? `<button class="vg-btn vg-ghost" type="button" data-vg="showme">${ICON.play}${esc(this.t('showMe'))}</button>` : ''}
                <span class="vg-spacer"></span>
                <button class="vg-btn" type="button" data-vg="prev" ${this.li === 0 && this.si === 0 ? 'disabled' : ''}>${ICON.prev}${esc(this.t('prev'))}</button>
                <button class="vg-btn vg-primary ${lastInLesson ? 'vg-boundary' : ''}" type="button" data-vg="next">${esc(this.t(lastOverall ? 'finish' : lastInLesson ? 'nextCat' : 'next'))}${lastInLesson ? ICON.skip : ICON.next}</button>
            </div>
            <div class="vg-catnav">
                <button class="vg-link" type="button" data-vg="prevcat" ${this.li === 0 ? 'disabled' : ''} title="${esc(this.t('prevCatTip'))}">${ICON.back}${esc(this.t('prevCat'))}</button>
                <button class="vg-link" type="button" data-vg="skipcat" title="${esc(this.t('skipCatTip'))}">${esc(this.t('skipCat'))}${ICON.skip}</button>
                <span class="vg-spacer" style="flex:1"></span>
                <button class="vg-link vg-danger" type="button" data-vg="skipall" title="${esc(this.t('skipAllTip'))}">${esc(this.t('skipAll'))}</button>
            </div>`;
        this.card.inert = false;
        this.card.hidden = this.collapsed;
        this.notesKey = '';
        this.phaseKey = undefined;
        if (step.phase) { try { this.phaseKey = String(step.phase(this.ctx)); } catch {} }
        this.lastLayout = '';
        this.renderMini();
        this.setStatus(this.val(step.waiting) || this.t(step.done ? 'waiting' : 'read'), step.done ? 'wait' : 'info');
    }

    renderMini() {
        const step = this.step;
        if (!step) return;
        this.mini.innerHTML = `${ICON.guide}<span>${esc(this.t('step', this.si + 1, this.lesson.steps.length))} · ${esc(this.val(step.title))}</span>${this.stepDone ? `<i class="vg-mini-ok">${ICON.check}</i>` : ''}`;
        this.mini.title = this.t('expand');
        this.mini.hidden = !this.collapsed || this.state === 'dialog' || this.state === 'explore';
    }

    setCollapsed(collapsed) {
        if (this.collapsed === collapsed) return;
        const animate = !matchMedia('(prefers-reduced-motion: reduce)').matches;
        const from = (collapsed ? this.card : this.mini).getBoundingClientRect();
        this.collapsed = collapsed;
        this.card.hidden = collapsed || this.state === 'dialog' || this.state === 'explore';
        this.renderMini();
        this.lastLayout = '';
        if (!animate) return;
        if (collapsed) this.placeHud(this.holes || []);
        const target = collapsed ? this.mini : this.card;
        const to = target.getBoundingClientRect();
        const dx = from.left + from.width / 2 - to.left - to.width / 2;
        const dy = from.top + from.height / 2 - to.top - to.height / 2;
        const panel = this.card;
        if (collapsed) {
            panel.hidden = false;
            panel.inert = true;
        }
        panel.getAnimations().forEach(a => a.cancel());
        const small = { transform: `translate(${collapsed ? -dx : dx}px,${collapsed ? -dy : dy}px) scale(.16)`, opacity: .12 };
        const full = { transform:'none', opacity:1 };
        const motion = panel.animate(collapsed ? [full, small] : [small, full], {duration:245, easing:'cubic-bezier(.22,.68,.22,1)'});
        panel.inert = collapsed;
        motion.onfinish = () => { if (this.collapsed) panel.hidden = true; panel.inert = false; };
        target.focus({preventScroll:true});
    }

    /** Preconditions and advice for the current state, refreshed as the user works. */
    updateNotes() {
        const step = this.step;
        const box = this.card.querySelector('.vg-needs');
        if (!box || !step) return;
        // A step whose text depends on what is open (for example a dialog)
        // re-renders its body when that changes.
        if (step.phase) {
            let phase = '';
            try { phase = String(step.phase(this.ctx)); } catch {}
            if (phase !== this.phaseKey) {
                const first = this.phaseKey === undefined;
                this.phaseKey = phase;
                if (!first && this.collapsed) this.setCollapsed(false);
                const body = this.card.querySelector('.vg-card-body');
                if (body && !first) {
                    const shortcut = this.val(step.shortcut);
                    body.innerHTML = `<h2 id="vg-title">${esc(this.val(step.title))}</h2>${this.val(step.body) || ''}${shortcut ? `<div class="vg-shortcut">${shortcut}</div>` : ''}`;
                    this.lastLayout = '';
                }
            }
        }
        const items = [];
        for (const [i, need] of (step.needs || []).entries()) {
            let ok = true;
            try { ok = Boolean(need.ok(this.ctx)); } catch { ok = true; }
            if (!ok) items.push({ i, text: this.val(need.text), fix: need.fix ? this.val(need.fixLabel) || this.t('fix') : '' });
        }
        if (!this.stepDone && step.advice) {
            let text = null;
            try { text = this.val(step.advice); } catch { text = null; }
            if (text) items.push({ i: -1, text, fix: '' });
        }
        const key = JSON.stringify(items);
        if (key === this.notesKey) return;
        this.notesKey = key;
        box.hidden = !items.length;
        box.innerHTML = items.map(item => `<div class="vg-need"><span>${item.text}</span>${item.fix ? `<button class="vg-btn vg-small" type="button" data-vg-fix="${item.i}">${esc(item.fix)}</button>` : ''}</div>`).join('');
        box.querySelectorAll('[data-vg-fix]').forEach(button => button.addEventListener('click', async () => {
            const need = step.needs?.[Number(button.dataset.vgFix)];
            button.disabled = true;
            try { await need?.fix(this.ctx); } catch (error) { this.toast(error.message || String(error)); }
            this.notesKey = ''; this.kick();
        }));
        this.lastLayout = '';
    }

    setStatus(text, kind = 'wait') {
        const status = this.card.querySelector('.vg-status');
        if (!status) return;
        status.hidden = !text && !this.step?.done;
        status.className = `vg-status ${kind === 'ok' ? 'vg-ok' : kind === 'busy' ? 'vg-busy' : kind === 'error' ? 'vg-error' : kind === 'info' ? 'vg-info' : ''}`;
        status.querySelector('.vg-status-text').innerHTML = text;
    }

    /** Redraw whatever is on screen in the current tutorial language. */
    rerender() {
        if (this.state === 'step' || this.state === 'busy') {
            this.renderHud();
            this.renderCard();
            if (this.state === 'busy') {
                this.card.querySelectorAll('[data-vg="next"],[data-vg="showme"]').forEach(b => { b.disabled = true; });
                this.setStatus(this.t('preparing'), 'busy');
            } else if (this.stepDone) this.showDone();
        } else if (this.state === 'intro') {
            this.renderHud();
            this.renderIntro();
        } else if (this.state === 'explore') {
            this.renderExploreBar();
        }
    }

    /** The tutorial's own language picker. It follows the app setting until
     * the user picks a language here; the app's interface is not changed. */
    languageToggle(where = 'hud') {
        const preference = tutorialLanguagePreference();
        const appName = currentLanguage() === 'ko' ? '한국어' : 'English';
        const option = (value, label, lang) => `<option value="${value}"${lang ? ` lang="${lang}"` : ''}${preference === value ? ' selected' : ''}>${esc(label)}</option>`;
        const tip = this.t('langTip');
        return `<label class="vg-lang vg-lang-${where}" title="${esc(tip)}">${ICON.globe}<select data-vg-lang aria-label="${esc(this.t('langLabel'))}">${option('app', this.t('langApp', appName))}${option('en', 'English', 'en')}${option('ko', '한국어', 'ko')}</select></label>`;
    }

    switchLanguage(value) {
        storeTutorialLanguagePreference(value);
        // "Same as app" may resolve to the language already shown; the picker
        // still has to show the new choice.
        this.rerender();
    }

    renderHud() {
        const parts = [];
        let lastGroup = null;
        this.lessons.forEach((lesson, li) => {
            if (lastGroup && lesson.group !== lastGroup) parts.push('<span class="vg-hud-sep"></span>');
            lastGroup = lesson.group;
            const now = li === this.li;
            const complete = !now && this.lessonSeen(li);
            const title = this.val(lesson.title), short = this.val(lesson.short) || title;
            parts.push(`<button class="vg-hud-cat ${now ? 'vg-now' : ''} ${complete ? 'vg-complete' : ''}" type="button" data-vg-jump="${li}" data-tip="${li + 1}. ${esc(title)}" aria-label="${esc(this.t('hudCat', li + 1, title, complete))}">${now ? `${li + 1} · ${esc(short)}` : complete ? '✓' : li + 1}</button>`);
        });
        const lesson = this.lesson;
        this.hud.hidden = false;
        this.hud.setAttribute('aria-label', this.t('hudLabel'));
        this.hud.innerHTML = `
            <button class="vg-hud-label" type="button" data-vg="steps" aria-haspopup="menu" title="${esc(this.t('stepsTip'))}">${this.t('hud', this.li + 1, this.lessons.length, this.si + 1, lesson.steps.length)}<i class="vg-caret"></i></button>
            <span class="vg-hud-track">${parts.join('')}</span>
            <span class="vg-spacer"></span>
            ${this.languageToggle()}
            <button class="vg-hud-exit" type="button" data-vg="exit">${esc(this.t('exit'))}</button>`;
        if (this.stepMenu) this.openStepMenu(this.stepMenu.li);
    }

    /** The steps of one category, above its place on the progress bar. */
    openStepMenu(li) {
        this.closeStepMenu();
        const lesson = this.lessons[li];
        const anchor = this.hud.querySelector(`[data-vg-jump="${li}"]`) || this.hud.querySelector('[data-vg="steps"]');
        if (!lesson || !anchor) return;
        const menu = document.createElement('div');
        menu.className = 'vg-step-menu';
        menu.setAttribute('role', 'menu');
        const items = lesson.steps.map((step, si) => {
            const id = this.stepId(li, si);
            const now = li === this.li && si === this.si;
            const mark = this.completedNow.has(id) ? 'vg-yes' : this.seen.has(id) ? 'vg-skip' : '';
            return `<button type="button" role="menuitem" class="${now ? 'vg-now' : ''}" data-vg-step="${si}"><i class="${mark}">${mark === 'vg-yes' ? '✓' : si + 1}</i><span>${esc(this.val(step.title))}</span></button>`;
        }).join('');
        menu.innerHTML = `<div class="vg-step-menu-head">${li + 1}. ${esc(this.val(lesson.title))}</div>${items}`;
        menu.addEventListener('click', event => {
            const item = event.target.closest('[data-vg-step]');
            if (!item) return;
            this.closeStepMenu();
            void this.go(li, Number(item.dataset.vgStep), 'jump');
        });
        this.root.appendChild(menu);
        const a = anchor.getBoundingClientRect();
        const w = menu.offsetWidth;
        menu.style.left = `${Math.round(Math.max(8, Math.min(innerWidth - w - 8, a.left + a.width / 2 - w / 2)))}px`;
        menu.style.bottom = `${Math.round(innerHeight - a.top + 8)}px`;
        this.stepMenu = { li, el: menu };
        this.hud.classList.add('vg-menu-open');
        (menu.querySelector('.vg-now') || menu.querySelector('[data-vg-step]'))?.focus({ preventScroll: true });
    }

    closeStepMenu() {
        if (!this.stepMenu) return;
        this.stepMenu.el.remove();
        this.stepMenu = null;
        this.hud.classList.remove('vg-menu-open');
    }

    onHudClick(event) {
        const jump = event.target.closest('[data-vg-jump]');
        const steps = event.target.closest('[data-vg="steps"]');
        if (jump || steps) {
            const li = jump ? Number(jump.dataset.vgJump) : this.li;
            if (this.stepMenu?.li === li) this.closeStepMenu(); else this.openStepMenu(li);
            return;
        }
        const action = event.target.closest('[data-vg]')?.dataset.vg;
        if (action === 'exit') void this.finish('paused');
        else if (action === 'menu') void this.finish(this.finishReason || 'paused');
        else if (action === 'closewin') this.close();
    }

    onCardClick(event) {
        const button = event.target.closest('[data-vg]');
        if (!button || button.disabled) return;
        const action = button.dataset.vg;
        if (action === 'next') void this.next();
        else if (action === 'prev') void this.prev();
        else if (action === 'skipcat') void this.skipLesson();
        else if (action === 'prevcat') void this.go(Math.max(0, this.li - 1), 0, 'back');
        else if (action === 'skipall') void this.confirmSkipAll();
        else if (action === 'exit') void this.finish('paused');
        else if (action === 'showme') void this.showMe();
        else if (action === 'min') this.setCollapsed(true);
        else if (action === 'start' || action === 'dismiss-intro') this.introStart?.();
    }

    /* ---------- category intro ---------- */
    renderIntro() {
        const lesson = this.lesson;
        const { group, index, total, title } = this.lessonLabel();
        const items = this.val(lesson.intro) || [];
        const sample = this.val(lesson.sampleNote);
        this.hud.classList.add('vg-hud-guide');
        this.card.classList.remove('vg-transform', 'vg-compact', 'vg-narrow');
        this.card.classList.add('vg-intro');
        this.card.style.maxHeight = '';
        this.card.classList.remove('vg-wide');
        this.card.innerHTML = `
            <header class="vg-card-head">
                <span class="vg-chip">${esc(this.t('newCategory'))} · ${esc(group)} ${index}/${total}</span>
                <span class="vg-cat-title"></span>
                ${this.languageToggle('card')}
                <button class="vg-icon-btn" type="button" data-vg="dismiss-intro" aria-label="${esc(this.t('start'))}" title="${esc(this.t('start'))}">${ICON.close}</button>
            </header>
            <div class="vg-intro-hero">
                <div class="vg-intro-num">${index}</div>
                <div><h2 id="vg-title">${esc(title)}</h2>${this.val(lesson.lead) ? `<p>${this.val(lesson.lead)}</p>` : ''}</div>
            </div>
            ${items.length ? `<div class="vg-card-body"><div class="vg-intro-label">${esc(this.t('youWill'))}</div><ol class="vg-intro-list">${items.map(item => `<li>${item}</li>`).join('')}</ol>
                ${sample ? `<p class="vg-muted"><b>${esc(this.t('sample'))}</b> · ${sample}</p>` : ''}</div>` : ''}
            <p class="vg-jump-tip">${this.lang === 'ko' ? '아래 진행 막대에서 원하는 단계로 이동하세요. 실습 중 ×는 안내창을 접습니다. 종료는 진행 막대 오른쪽에 있습니다.' : 'Pick any step on the progress bar. During practice, × hides the guide. Use Exit tutorial on the bar to leave.'}</p>
            <div class="vg-status vg-busy"  aria-live="polite"><span class="vg-dot"></span><span class="vg-status-text">${esc(this.t('preparingSample'))}</span></div>
            <div class="vg-nav">
                ${this.li > 0 ? `<button class="vg-btn" type="button" data-vg="prev">${ICON.prev}${esc(this.t('prevCat'))}</button>` : ''}
                <button class="vg-link" type="button" data-vg="skipcat">${esc(this.t('skipCat'))}${ICON.skip}</button>
                <span class="vg-spacer"></span>
                <button class="vg-btn vg-primary vg-start" type="button" data-vg="start" disabled>${esc(this.t('start'))}${ICON.next}</button>
            </div>`;
        this.card.hidden = false;
        this.mini.hidden = true;
        this.arrow.hidden = true;
        this.rings.innerHTML = '';
        this.scrim.classList.remove('vg-off', 'vg-light');
        this.scrim.classList.add('vg-block');
        this.scrim.style.clipPath = 'none';
        if (this.introReady) this.markIntroReady();
        this.centerCard();
    }

    centerCard() {
        const w = this.card.offsetWidth, h = this.card.offsetHeight;
        const usable = innerHeight - this.dockHeight();
        this.card.style.left = `${Math.round(Math.max(12, (innerWidth - w) / 2))}px`;
        this.card.style.top = `${Math.round(Math.max(12, (usable - h) / 2 - 20))}px`;
    }

    /** Height of the docked progress bar (0 while it is hidden). */
    dockHeight() { return this.hud.hidden ? 0 : (this.hud.offsetHeight || 0); }

    markIntroReady() {
        const startButton = this.card.querySelector('[data-vg="start"]');
        if (startButton) { startButton.disabled = false; startButton.focus({ preventScroll: true }); }
        const status = this.card.querySelector('.vg-status');
        if (status) status.hidden = true;
    }

    /* ---------- flow ---------- */
    async start(target) {
        const [li, si] = this.locate(target);
        await this.go(li, si, 'jump');
    }

    async go(li, si, direction = 'forward') {
        if (li >= this.lessons.length) return this.finish('complete');
        const token = ++this.seq;
        this.step?.leave?.(this.ctx);
        if (this.ctx.app?.stickyAtomTool) this.ctx.app.activateViewportTool('select');
        this.card.getAnimations().forEach(animation => animation.cancel());
        this.card.inert = false;
        if (this.state === 'step' && this.ctx.app?.transform?.mode !== 'IDLE') this.ctx.app?.cancelTransform();
        this.stopDemo();
        this.closeDialog();
        if (this.lesson?.id === 'lammps' && (li !== this.li || si < 2 || si > 5)) {
            this.ctx.$('#lm-cancel')?.click();
        }
        const lessonChanged = li !== this.li || this.state === 'idle';
        this.collapsed = false;
        this.li = li; this.si = si;
        this.direction = direction;
        this.stepDone = false;
        this.exploreUntil = 0;
        this.mem = {};
        if (lessonChanged) this.lmem = {};
        this.scrolled = new WeakSet();
        this.cardPos = null;
        this.suggestEl.hidden = true;
        const step = this.step;
        const lesson = this.lesson;
        this.introStart?.();
        this.introStart = null;
        const intro = si === 0 && lesson.intro && (lessonChanged || direction !== 'back');
        this.state = intro ? 'intro' : 'busy';
        this.introReady = false;
        this.renderHud();
        let started = null;
        if (intro) {
            this.collapsed = false;
            this.renderIntro();
            started = new Promise(resolve => { this.introStart = resolve; });
        } else {
            this.renderCard();
            this.card.querySelectorAll('[data-vg="next"],[data-vg="showme"]').forEach(b => { b.disabled = true; });
            this.setStatus(this.t('preparing'), 'busy');
        }
        try {
            this.ctx.closePopovers();
            if (!step.keepExplorer) this.ctx.closeExplorer();
            if (step.setup) await step.setup(this.ctx, direction);
            if (token !== this.seq) return;
        } catch (error) {
            if (token !== this.seq) return;
            console.error('Tutorial step setup failed', error);
            if (intro) { this.scrim.classList.remove('vg-block'); this.renderCard(); }
            this.state = 'step';
            this.card.querySelectorAll('[data-vg="next"]').forEach(b => { b.disabled = false; });
            this.setStatus(`${esc(this.t('prepFail', error.message || error))} <button class="vg-link" type="button" data-vg-retry>${esc(this.t('retry'))}</button>`, 'error');
            this.card.querySelector('[data-vg-retry]')?.addEventListener('click', () => this.go(this.li, this.si, 'jump'));
            return;
        }
        if (intro) {
            this.introReady = true;
            this.markIntroReady();
            await started;
            if (token !== this.seq) return;
            this.scrim.classList.remove('vg-block');
            this.renderCard();
        }
        // The instructor may have configured a calculator and completed
        // a short run. Its queued confirmations would cover the timeline.
        // Keep warnings and errors, and leave feedback from practice alone.
        this.ctx.doc?.querySelectorAll('#toast-container > :is(.toast.info,.toast.success)')
            .forEach(item => item.remove());
        // Setup can replace the active tab and all controls. Resolve the
        // initial content again against the new editor, including on Back.
        if (!intro) this.renderCard();
        this.cardPos = null;
        this.state = 'step';
        this.card.querySelectorAll('[data-vg="next"],[data-vg="showme"]').forEach(b => { b.disabled = false; });
        this.setStatus(this.val(step.waiting) || this.t(step.done ? 'waiting' : 'read'), step.done ? 'wait' : 'info');
        if (step.focusViewport) this.ctx.focusViewport();
        this.lastStep = this.stepId();
        void this.save({ last_step: this.lastStep });
        this.lastLayout = '';
        this.pollAt = 0;
        if (step.done) {
            let already = false;
            try { already = Boolean(step.done(this.ctx)); } catch {}
            if (already && !step.allowPreDone) this.complete(true);
        }

        this.tick();
        if (step.enter) { try { await step.enter(this.ctx); } catch {} }
    }

    showDone() {
        const step = this.step;
        const custom = this.val(step.doneText);
        const last = this.si === this.lesson.steps.length - 1;
        const label = custom || this.t('done');
        this.setStatus(last || custom ? label : `${label} · ${esc(this.t('nextHint'))}`, 'ok');
        const demo = this.card.querySelector('[data-vg="showme"]');
        if (demo) demo.hidden = true;
        this.card.querySelector('[data-vg="next"]')?.classList.add('vg-ready');
    }

    complete(silent = false) {
        if (this.stepDone) return;
        this.stepDone = true;
        this.step.onComplete?.(this.ctx);
        if (this.showing !== this.seq) this.stopDemo();
        const step = this.step;
        this.markSeen([this.stepId()], 'completed');
        this.showDone();
        this.suggestEl.hidden = true;
        this.renderMini();
        this.lastLayout = '';
        this.notesKey = '';
        // Setup actions live inside a step. A completed result stays visible.
        const next = this.card.querySelector('[data-vg="next"]');
        if (next) next.disabled = false;
    }

    async next() {
        if (this.state !== 'step') return;
        if (!this.stepDone && this.step.beforeNext) return this.step.beforeNext(this.ctx);
        this.markSeen([this.stepId()], this.stepDone ? 'completed' : 'skipped');
        const lesson = this.lesson;
        if (this.si + 1 < lesson.steps.length) return this.go(this.li, this.si + 1, 'forward');
        if (this.li + 1 < this.lessons.length) return this.go(this.li + 1, 0, 'next-lesson');
        return this.finish('complete');
    }

    async prev() {
        if (this.si > 0) return this.go(this.li, this.si - 1, 'back');
        if (this.li > 0) return this.go(this.li - 1, this.lessons[this.li - 1].steps.length - 1, 'back');
    }

    async skipLesson() {
        const ids = this.lesson.steps.map((_, si) => this.stepId(this.li, si));
        this.markSeen(ids.filter(id => !this.completedNow.has(id)), 'skipped');
        if (this.li + 1 < this.lessons.length) return this.go(this.li + 1, 0, 'jump');
        return this.finish('complete');
    }

    async showMe() {
        const step = this.step;
        const token = this.seq;
        if (!step?.showMe || this.state !== 'step' || this.showing === token) return;
        const current = () => this.seq === token && this.state === 'step';
        if (this.stepDone) return;
        const trigger = this.card.querySelector('[data-vg="showme"]');
        if (trigger) trigger.disabled = true;
        this.showing = token;
        this.stopDemo();
        this.setStatus(this.t('doing'), 'busy');
        const demo = this.demonstration(trigger,current);
        try {
            for (const ring of this.rings.children) ring.animate?.([{opacity:1},{opacity:.25},{opacity:1}], { duration:480 });
            await demo.sleep(320);
            await step.showMe(demo);
            for (let i = 0; i < 20 && step.done && !this.stepDone && !step.done(this.ctx); i++) await demo.sleep(100);
            if (!current()) return;
            if (this.stepDone) this.showDone();
            else if (!step.done || step.done(this.ctx)) this.complete();
            else this.setStatus(this.val(step.waiting) || (this.lang === 'ko' ? '강조된 항목을 확인하고 다시 시도하세요.' : 'Check the highlighted control and try again.'), 'error');
        } catch (error) {
            if (current()) this.setStatus(esc(this.t('showFail', error.message || error)), 'error');
        } finally {
            if (current()) {
                this.stopDemo();
                if (trigger) trigger.disabled = false;
            }
            if (this.showing === token) this.showing = null;
        }
    }

    closeDialog() { this.root.querySelector('.vg-final')?.remove(); this.scrim.classList.remove('vg-block'); }

    confirmSkipAll() {
        const previous = this.state;
        this.state = 'dialog';
        this.stopDemo();
        const dialog = this.dialog(`
            <div class="vg-final-hero">
                <div class="vg-final-badge">${ICON.flag}</div>
                <h1>${esc(this.t('skipTitle'))}</h1>
                <p>${esc(this.t('skipLead'))}</p>
            </div>
            <div class="vg-final-actions">
                <button class="vg-btn" type="button" data-vg-d="cancel">${esc(this.t('keepGoing'))}</button>
                <button class="vg-btn vg-primary" type="button" data-vg-d="skip">${esc(this.t('skipAll'))}</button>
            </div>`);
        dialog.querySelector('[data-vg-d="cancel"]').addEventListener('click', () => {
            this.closeDialog(); this.state = previous === 'busy' ? 'step' : previous; this.card.hidden = this.collapsed; this.renderMini(); this.lastLayout = '';

        });
        dialog.querySelector('[data-vg-d="skip"]').addEventListener('click', () => {
            this.markSeen(this.allStepIds().filter(id => !this.completedNow.has(id)), 'skipped');
            void this.finish('skipped');
        });
        dialog.querySelector('[data-vg-d="skip"]').focus();
    }

    dialog(html) {
        this.closeDialog();
        this.card.hidden = true;
        this.mini.hidden = true;
        this.arrow.hidden = true;
        this.suggestEl.hidden = true;
        this.rings.innerHTML = '';
        this.scrim.classList.remove('vg-off', 'vg-light');
        this.scrim.classList.add('vg-block');
        this.scrim.style.clipPath = 'none';
        this.lastLayout = '';
        const el = document.createElement('section');
        el.className = 'vg-final';
        el.setAttribute('role', 'dialog');
        el.setAttribute('aria-modal', 'true');
        el.innerHTML = html;
        this.root.appendChild(el);
        return el;
    }

    replayHint() {
        const mac = this.platform.mac, m = this.t('menu');
        const bar = this.desktop
            ? `${mac ? '<span>v_ase</span>' : ''}<span>${m.file}</span><span>${m.edit}</span><span>${m.view}</span><span class="vg-hit">${m.tutorial}</span><span>${m.help}</span>`
            : `<span>${m.more}</span><span>${m.file}</span><span class="vg-hit">${m.tutorial}</span><span>${m.help}</span>`;
        const where = this.desktop ? this.t('replayDesktop', mac) : this.t('replayWeb');
        return `<div class="vg-replay">
            <div class="vg-replay-menu" aria-hidden="true"><div class="vg-bar">${bar}</div>
                <div class="vg-items"><span class="vg-hit">${m.cont}</span><span>${m.basics} ›</span><span>${m.adv} ›</span><span>${m.restart}</span></div></div>
            <p>${this.t('replay', where)}</p>
        </div>`;
    }

    async finish(reason) {
        if (this.state === 'closed') return;
        this.seq++;
        this.introStart?.();
        this.introStart = null;
        this.step?.leave?.(this.ctx);
        this.stopDemo();
        this.ctx.closeExplorer();
        this.state = 'dialog';
        this.finishReason = reason;
        const done = this.lessons.map((lesson, li) => ({ lesson, li, seen: this.lessonSeen(li) }));
        const list = group => done.filter(item => (item.lesson.group || 'basics') === group)
            .map(({ lesson, li, seen }) => `<div><i class="${seen ? 'vg-yes' : ''}">${seen ? '✓' : li + 1}</i><span>${esc(this.val(lesson.title))}</span></div>`).join('');
        const title = this.t(reason === 'complete' ? 'complete' : reason === 'skipped' ? 'skipped' : 'paused');
        const lead = this.t(reason === 'complete' ? 'completeLead' : reason === 'skipped' ? 'skippedLead' : 'pausedLead');
        const dialog = this.dialog(`
            <div class="vg-final-hero">
                <div class="vg-final-badge ${reason === 'complete' ? 'vg-ok' : ''}">${reason === 'complete' ? ICON.check : ICON.flag}</div>
                <h1>${esc(title)}</h1>
                <p>${esc(lead)}</p>
            </div>
            <div class="vg-final-list"><h3>${esc(this.t('basicsList'))}</h3>${list('basics')}<h3>${esc(this.t('advancedList'))}</h3>${list('advanced')}</div>
            ${this.replayHint()}
            <div class="vg-final-actions">
                <button class="vg-btn" type="button" data-vg-d="explore" title="${esc(this.t('exploreLead'))}">${esc(this.t('explore'))}</button>
                <span class="vg-spacer" style="flex:1"></span>
                ${reason === 'paused' ? `<button class="vg-btn" type="button" data-vg-d="resume">${esc(this.t('backToTutorial'))}</button>` : ''}
                <button class="vg-btn vg-primary" type="button" data-vg-d="close">${esc(this.t('closeWindow'))}</button>
            </div>`);
        dialog.querySelector('[data-vg-d="resume"]')?.addEventListener('click', () => { this.closeDialog(); void this.go(this.li, this.si, 'jump'); });
        dialog.querySelector('[data-vg-d="explore"]').addEventListener('click', () => this.enterExplore());
        dialog.querySelector('[data-vg-d="close"]').addEventListener('click', () => this.close());
        dialog.querySelector('[data-vg-d="close"]').focus();
        this.hud.hidden = true;
    }

    /** Leave the samples open and the overlay out of the way. */
    enterExplore() {
        this.closeDialog();
        this.state = 'explore';
        this.card.hidden = true; this.mini.hidden = true; this.arrow.hidden = true; this.suggestEl.hidden = true;
        this.rings.innerHTML = '';
        this.scrim.classList.add('vg-off');
        this.renderExploreBar();
        this.toast(this.t('exploreLead'), 3600);
    }

    renderExploreBar() {
        this.hud.hidden = false;
        this.hud.setAttribute('aria-label', this.t('hudLabel'));
        this.hud.innerHTML = `
            <span class="vg-hud-label">${esc(this.t('exploreBar'))}</span>
            ${this.languageToggle()}
            <button class="vg-hud-exit" type="button" data-vg="menu">${esc(this.t('tutorialMenu'))}</button>
            <button class="vg-hud-exit" type="button" data-vg="closewin">${esc(this.t('closeWindow'))}</button>`;
    }

    close() {
        this.step?.leave?.(this.ctx);
        this.ctx.closeExplorer();
        this.state = 'closed';
        this.stopDemo();
        this.closeStepMenu();
        this.root.remove();
        delete document.documentElement.dataset.vgDock;
        this.onClose?.();
    }
}

export function nextTutorialStep(ids, seen, lastStep) {
    const start = Math.max(0, ids.indexOf(lastStep));
    return ids.slice(start).find(id => !seen.has(id)) || ids.find(id => !seen.has(id));
}

export { VERSION_TAG, esc };

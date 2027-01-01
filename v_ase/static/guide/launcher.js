/* Tutorial entry points for normal workspace windows: the first-run / update
 * card, the in-app document menu, and opening the separate tutorial window. */
import { LESSON_MENU, TUTORIAL_STEP_IDS } from './lessons.js?v=0.6.9-11';
import { nextTutorialStep } from './engine.js?v=0.6.9-11';
import { tutorialLine } from './tutorial_remote.js?v=0.6.9-21';

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const lang = () => (window.v_aseI18n?.current?.() === 'ko' ? 'ko' : 'en');
/** Lesson titles are bilingual L() pairs; menus need plain text. */
export const titleText = title => (title?.__l ? (lang() === 'ko' ? title.ko : title.en) : String(title ?? ''));
const TEXT = {
    en: {
        popup: 'Allow pop-up windows for v_ase to open the tutorial in its own window.', opening: 'Opening the tutorial…',
        openFail: message => `Could not open the tutorial: ${message}`,
        replayDesktop: mac => `Replay it anytime from the <b>Tutorial</b> menu${mac ? ' in the menu bar' : ''}.`,
        replayWeb: 'Replay it anytime from the <b>⋯</b> menu ▸ <b>Tutorial</b>.',
        chipResume: (done, total) => `${done} of ${total} categories visited`, chipNew: total => `${total} short categories · about 15 min`,
        headResume: 'Continue the tutorial', headNew: 'Learn v_ase in a few minutes',
        leadResume: (n, total, title) => `Continue with <b>${n}/${total} · ${title}</b>.`,
        leadNew: 'A hands-on tour of the real interface, in its own window. Your open documents are not touched. Skip anything, any time.',
        start: 'Start tutorial', continue: (n, total) => `Continue (${n}/${total})`, later: 'Not now', skip: 'Skip tutorial',
        skipped: 'Tutorial skipped', skippedHint: 'Hover a group to jump into one category.', gotIt: 'Got it',
        menu: 'Tutorial', menuContinue: 'Continue tutorial', menuRestart: 'Restart from the beginning', basics: 'Basics', advanced: 'Advanced tools',
        label: 'v_ase tutorial',
    },
    ko: {
        popup: '튜토리얼을 별도 창으로 열 수 있도록 v_ase의 팝업 창을 허용해 주세요.', opening: '튜토리얼을 여는 중…',
        openFail: message => `튜토리얼을 열 수 없습니다: ${message}`,
        replayDesktop: mac => `${mac ? '메뉴 막대의 ' : ''}<b>튜토리얼</b> 메뉴에서 언제든 다시 볼 수 있습니다.`,
        replayWeb: '<b>⋯</b> 메뉴 ▸ <b>튜토리얼</b>에서 언제든 다시 볼 수 있습니다.',
        chipResume: (done, total) => `카테고리 ${total}개 중 ${done}개 확인`, chipNew: total => `짧은 카테고리 ${total}개 · 약 15분`,
        headResume: '튜토리얼 계속하기', headNew: '몇 분 만에 v_ase 익히기',
        leadResume: (n, total, title) => `<b>${n}/${total} · ${title}</b>에서 이어집니다.`,
        leadNew: '실제 인터페이스를 직접 써 보는 안내로, 별도 창에서 진행됩니다. 열려 있는 문서는 건드리지 않으며, 언제든 건너뛸 수 있습니다.',
        start: '튜토리얼 시작', continue: (n, total) => `계속하기 (${n}/${total})`, later: '나중에', skip: '튜토리얼 건너뛰기',
        skipped: '튜토리얼을 건너뛰었습니다', skippedHint: '그룹 위에 마우스를 올리면 원하는 카테고리로 바로 갈 수 있습니다.', gotIt: '확인',
        menu: '튜토리얼', menuContinue: '튜토리얼 계속하기', menuRestart: '처음부터 다시 시작', basics: '기본', advanced: '고급 도구',
        label: 'v_ase 튜토리얼',
    },
};
const t = (key, ...args) => { const v = TEXT[lang()][key] ?? TEXT.en[key]; return typeof v === 'function' ? v(...args) : v; };
const menuPayload = () => LESSON_MENU.map(({ id, group, title }) => ({ id, group, title: titleText(title) }));

export function ensureGuideStyles(doc = document) {
    if (doc.getElementById('vg-style')) return;
    const link = doc.createElement('link');
    link.id = 'vg-style'; link.rel = 'stylesheet'; link.href = '/static/guide/guide.css?v=0.6.9-11&ui=20261229.1';
    doc.head.appendChild(link);
}

export async function fetchTutorialProgress() {
    try {
        const response = await fetch('/api/tutorial/progress', { cache: 'no-store', headers: { 'X-Vase-Capability': new URLSearchParams(location.search).get('workspace_id') || new URLSearchParams(location.search).get('session_id') } });
        if (response.ok) return await response.json();
    } catch {}
    return { completed: [], skipped: [] };
}

/** Category-level summary used by the card and the native menu. */
export function summarize(progress) {
    const seen = new Set([...(progress.completed || []), ...(progress.skipped || [])]);
    const lessons = LESSON_MENU.map(lesson => {
        const ids = lesson.stepIds;
        return { ...lesson, total: ids.length, seen: ids.filter(id => seen.has(id)).length };
    });
    const done = lessons.filter(lesson => lesson.seen === lesson.total).length;
    const next = nextTutorialStep(TUTORIAL_STEP_IDS, seen, progress.last_step);
    const firstOpen = lessons.findIndex(lesson => lesson.stepIds.includes(next));
    const anySeen = lessons.some(lesson => lesson.seen > 0) || TUTORIAL_STEP_IDS.includes(progress.last_step);
    return { lessons, done, total: lessons.length, firstOpen, anySeen,
        unseenSteps: TUTORIAL_STEP_IDS.filter(id => !seen.has(id)).length, totalSteps: TUTORIAL_STEP_IDS.length };
}

export function installTutorialLauncher(ws) {
    ensureGuideStyles();
    const desktop = Boolean(window.vaseDesktop);
    const line = tutorialLine();
    let popup = null, redrawCard = null;

    // quiet: an AI asks. It gets the reason instead of a message on the screen.
    async function open(target = 'continue', { quiet = false } = {}) {
        if (desktop && window.vaseDesktop.focusTutorial) {
            try { if (await window.vaseDesktop.focusTutorial(target)) { document.querySelector('.vg-launch')?.remove(); return true; } } catch {}
        } else if (popup && !popup.closed) {
            popup.postMessage({ type: 'v_ase:tutorial-goto', target }, location.origin);
            popup.focus();
            return true;
        }
        // Reserve the browser window during the user's click, before any await.
        if (!desktop) {
            popup = window.open('about:blank', 'v_ase_tutorial', 'popup,width=1440,height=920');
            if (!popup) { if (!quiet) (ws.showError ? text => ws.showError(text) : alert)(t('popup')); return false; }
            try { popup.document.title = t('label'); popup.document.body.style.cssText = 'margin:0;display:grid;place-items:center;height:100vh;font:14px system-ui;color:#667;background:#f6f7f9'; popup.document.body.textContent = t('opening'); } catch {}
        }
        document.querySelector('.vg-launch')?.remove();
        let state, moved;
        try {
            state = await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source_session_id: ws.activeSessionId }) });
            moved = await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions/${encodeURIComponent(state.session_id)}/move`, { method: 'POST' });
            if (desktop) {
                await window.vaseDesktop.newWindow({ workspace_id: moved.workspace_id, session_id: state.session_id, tutorial: target });
            } else {
                popup.location.href = `/workspace?workspace_id=${encodeURIComponent(moved.workspace_id)}&session_id=${encodeURIComponent(state.session_id)}&tutorial=${encodeURIComponent(target)}`;
            }
            return true;
        } catch (error) {
            popup?.close(); popup = null;
            if (moved) await ws.request(`/api/workspace/${encodeURIComponent(moved.workspace_id)}/close`, { method: 'POST' }).catch(() => {});
            else if (state) await ws.request(`/api/workspace/${encodeURIComponent(ws.workspaceId)}/sessions/${encodeURIComponent(state.session_id)}/close`, { method: 'POST' }).catch(() => {});
            if (quiet) throw error;
            ws.showError?.(t('openFail', error.message));
            return false;
        }
    }

    async function skipAll() {
        const progress = await fetchTutorialProgress();
        const seen = new Set([...(progress.completed || []), ...(progress.skipped || [])]);
        await fetch('/api/tutorial/progress', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Vase-Capability': new URLSearchParams(location.search).get('workspace_id') || new URLSearchParams(location.search).get('session_id') },
            body: JSON.stringify({ skipped: TUTORIAL_STEP_IDS.filter(id => !seen.has(id)) }) }).catch(() => {});
    }

    function replayNote() {
        return desktop ? t('replayDesktop', navigator.platform.toLowerCase().includes('mac')) : t('replayWeb');
    }

    async function maybeShowCard() {
        const key = `v_ase.tutorial.card.${location.port}`;
        try { if (sessionStorage.getItem(key) || localStorage.getItem(key)) return; } catch {}
        const progress = await fetchTutorialProgress();
        const info = summarize(progress);
        if (!info.unseenSteps) return;
        try { localStorage.setItem(key, '1'); sessionStorage.setItem(key, '1'); } catch {}
        const resume = info.anySeen;
        const next = info.lessons[info.firstOpen];
        const pct = Math.round(100 * (info.totalSteps - info.unseenSteps) / info.totalSteps);
        const card = document.createElement('aside');
        card.className = 'vg-launch';
        card.setAttribute('role', 'dialog');
        card.setAttribute('aria-label', t('label'));
        card.innerHTML = `
            <div class="vg-launch-art" aria-hidden="true">${heroArt()}</div>
            <div class="vg-launch-body">
                <span class="vg-chip">${resume ? t('chipResume', info.done, info.total) : t('chipNew', info.total)}</span>
                <h2 style="margin-top:8px">${resume ? t('headResume') : t('headNew')}</h2>
                <p>${resume
                    ? t('leadResume', info.firstOpen + 1, info.total, esc(titleText(next?.title)))
                    : t('leadNew')}</p>
                ${resume ? `<div class="vg-progress-line"><i style="width:${pct}%"></i></div>` : ''}
            </div>
            <div class="vg-launch-actions">
                <button class="vg-btn vg-primary" type="button" data-l="start">${resume ? t('continue', info.firstOpen + 1, info.total) : t('start')}</button>
                <button class="vg-btn" type="button" data-l="later">${t('later')}</button>
                <span class="vg-spacer"></span>
                <button class="vg-link" type="button" data-l="skip">${t('skip')}</button>
            </div>`;
        document.body.appendChild(card);
        card.querySelector('[data-l="start"]').addEventListener('click', () => open('continue'));
        card.querySelector('[data-l="later"]').addEventListener('click', () => card.remove());
        card.querySelector('[data-l="skip"]').addEventListener('click', async () => {
            await skipAll();
            card.querySelector('.vg-launch-body').innerHTML = `<h2>${t('skipped')}</h2><p>${replayNote()} ${t('skippedHint')}</p>`;
            card.querySelector('.vg-launch-actions').innerHTML = `<span class="vg-spacer"></span><button class="vg-btn vg-primary" type="button" data-l="ok">${t('gotIt')}</button>`;
            card.querySelector('[data-l="ok"]').addEventListener('click', () => card.remove());
        });
    }

    /** Adds Tutorial to the in-app ⋯ document menu of one editor document. */
    function decorateEditorMenu(doc) {
        const bar = doc?.getElementById('editor-menu-bar');
        if (!bar || doc.getElementById('editor-tutorial-menu')) return;
        const group = (name, label) => LESSON_MENU.filter(lesson => lesson.group === name).map(lesson => {
            const index = LESSON_MENU.indexOf(lesson) + 1;
            return `<button type="button" data-tutorial-target="${lesson.id}">${index}. ${esc(titleText(lesson.title))}</button>`;
        }).join('');
        const details = doc.createElement('details');
        details.id = 'editor-tutorial-menu';
        details.innerHTML = `<summary>${t('menu')}</summary><div class="editor-menu-popover">
            <button type="button" data-tutorial-target="continue">${t('menuContinue')}</button>
            <button type="button" data-tutorial-target="restart">${t('menuRestart')}</button>
            <span class="vg-menu-group" style="padding:8px 9px 2px;font:700 10px/1 var(--ui-font);letter-spacing:.06em;text-transform:uppercase;color:var(--ui-secondary)">${t('basics')}</span>
            ${group('basics')}
            <span class="vg-menu-group" style="padding:8px 9px 2px;font:700 10px/1 var(--ui-font);letter-spacing:.06em;text-transform:uppercase;color:var(--ui-secondary)">${t('advanced')}</span>
            ${group('advanced')}
        </div>`;
        const help = [...bar.querySelectorAll(':scope > details')].find(node => node.querySelector('summary')?.textContent.trim() === 'Help' || node.querySelector('summary')?.textContent.trim() === '도움말');
        bar.insertBefore(details, help || null);
        // Hovering the entry opens the category list, as in a desktop menu.
        details.addEventListener('mouseenter', () => { details.open = true; });
        details.addEventListener('toggle', () => {
            if (!details.open) return;
            bar.querySelectorAll(':scope > details').forEach(other => { if (other !== details) other.open = false; });
        });
        details.addEventListener('click', event => {
            const button = event.target.closest('[data-tutorial-target]');
            if (!button) return;
            details.open = false;
            doc.querySelector('.document-menu-open')?.classList.remove('document-menu-open');
            doc.getElementById('editor-menu-toggle')?.setAttribute('aria-expanded', 'false');
            void open(button.dataset.tutorialTarget);
        });
    }

    ws.tutorial = { get isOpen() { return line.isOpen; }, line, open, decorateEditorMenu, maybeShowCard, menu: LESSON_MENU };
    // The native menu bar lists the same categories as the in-app menu.
    if (desktop) {
        const sendMenu = () => void window.vaseDesktop.tutorialMenu?.(menuPayload())?.catch?.(() => {});
        sendMenu();
        window.addEventListener('v_ase-language-change', sendMenu);
    }
    // The in-app ⋯ Tutorial menu is rebuilt in the new language.
    window.addEventListener('v_ase-language-change', () => {
        for (const entry of ws.tabs?.values?.() || []) {
            const doc = entry.pane?.contentDocument;
            doc?.getElementById('editor-tutorial-menu')?.remove();
            try { decorateEditorMenu(doc); } catch {}
        }
    });
    return ws.tutorial;
}

function heroArt() {
    // Abstract lattice with a spotlight, drawn inline so it needs no asset.
    const dots = [];
    for (let r = 0; r < 5; r++) for (let c = 0; c < 16; c++) {
        const x = 18 + c * 26 + (r % 2) * 13, y = 14 + r * 18;
        const d = Math.hypot(x - 292, y - 46);
        dots.push(`<circle cx="${x}" cy="${y}" r="${d < 44 ? 6.5 : 4.2}" fill="${d < 44 ? '#ffd27a' : 'rgba(255,255,255,.28)'}"/>`);
    }
    return `<svg viewBox="0 0 380 92" preserveAspectRatio="xMidYMid slice"><defs><radialGradient id="vg-spot" cx="292" cy="46" r="70" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
        <rect width="380" height="92" fill="url(#vg-spot)"/>${dots.join('')}
        <circle cx="292" cy="46" r="44" fill="none" stroke="#fff" stroke-width="2" stroke-dasharray="4 5" opacity=".8"/>
        <path d="M200 70l46-14-12-6z" fill="#fff" opacity=".95"/></svg>`;
}

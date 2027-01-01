/* Boots the guided tutorial inside a dedicated workspace window. */
import { TutorialEngine } from './engine.js?v=0.6.9-21';
import { LESSONS } from './lessons.js?v=0.6.9-21';
import { ensureGuideStyles, fetchTutorialProgress } from './launcher.js?v=0.6.9-21';
import { answerAI } from './tutorial_remote.js?v=0.6.9-21';

export async function runTutorialWindow(ws, target) {
    ensureGuideStyles();
    document.documentElement.dataset.tutorialWindow = 'true';
    ws.tutorialMode = true;
    const brand = document.querySelector('.document-brand');
    if (brand && !brand.querySelector('.vg-window-badge')) {
        const badge = document.createElement('span');
        badge.className = 'vg-window-badge';
        brand.appendChild(badge);
    }
    const label = () => (window.v_aseI18n?.current?.() === 'ko' ? '튜토리얼' : 'Tutorial');
    const paintBadge = () => { const badge = document.querySelector('.vg-window-badge'); if (badge) badge.textContent = label(); };
    paintBadge();
    window.addEventListener('v_ase-language-change', paintBadge);
    await ws.ready;
    const progress = await fetchTutorialProgress();
    const desktop = Boolean(window.vaseDesktop);
    const engine = new TutorialEngine({
        workspace: ws, lessons: LESSONS, progress, desktop,
        onClose: () => {
            if (desktop) window.vaseDesktop.closeWindow?.();
            else window.close();
        },
    });
    ws.tutorialEngine = engine;
    const goto = value => engine.start(!value || value === 'continue' ? null : value === 'restart' ? LESSONS[0].id : value);
    window.addEventListener('message', event => {
        if (event.origin !== location.origin || event.data?.type !== 'v_ase:tutorial-goto') return;
        if (engine.state === 'closed') return;
        void goto(event.data.target);
    });
    answerAI(engine);
    await goto(target);
    return engine;
}

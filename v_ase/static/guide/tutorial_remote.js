/* The tutorial for an AI that helps the person through it. The window of the
 * documents asks over a channel, and this window answers: what the guide says,
 * and the same clicks and keys on the guide and in its practice document. */
import { pageDriver } from '../ui_driver.js?v=0.6.9-3';

const CHANNEL = 'vase-tutorial';
const no = text => Object.assign(Error(text), { code: 'not_possible', outcome: 'not_applied' });
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const plain = html => {
    const box = document.createElement('template');
    // Two paragraphs are two sentences and not one word.
    box.innerHTML = String(html ?? '').replace(/<(\/(p|li|div|h\d|tr|small)|br)\b[^>]*>/gi, '$& ');
    return box.content.textContent.replace(/\s+/g, ' ').trim();
};

/* ---------- in the tutorial window ---------- */
export function answerAI(engine) {
    const channel = new BroadcastChannel(CHANNEL);
    // A window behind another one draws no frames, and the guide checks its step with every frame.
    const look = () => { engine.pollAt = 0; try { engine.tick(); } catch {} };
    const outputs = {
        'export.export-image': /\.(png|webp|jpe?g|pdf)$/i,
        'export.vase-html': /\.(vase|html?)$/i,
        'lammps.export': /\.csv$/i,
    };
    // An artifact leaves the browser before the MCP host writes it. Keep a
    // receipt in this visit's memory so a late reply cannot complete a new step.
    const receipt = (mem, file) => {
        if (!file || mem !== engine.mem || !engine.step || !outputs[engine.stepId()]?.test(file)) return {};
        const token = crypto.randomUUID();
        mem.pendingOutput = { token, file };
        return { practiceReceipt: token };
    };
    const report = () => {
        look();
        const { lesson, step, state } = engine, label = lesson && engine.lessonLabel();
        const fileStep = step && outputs[engine.stepId()];
        const needs = engine.card?.querySelector('.vg-needs:not([hidden])'), warning = state === 'step' && needs ? needs.innerText.replace(/\s+/g, ' ').trim() : '';
        return {
            shows: { intro: 'the introduction of a lesson', step: 'a step', busy: 'a step in preparation', dialog: 'a question of the tutorial', explore: 'the samples, without steps' }[state] || state,
            ...(lesson ? { lesson: { id: lesson.id, number: label.index, of: label.total, title: label.title } } : {}),
            ...(step && ['step', 'busy'].includes(state) ? { step: { id: engine.stepId(), number: engine.si + 1, of: lesson.steps.length, title: plain(engine.val(step.title)),
                text: plain(engine.val(step.body)), ...(step.done ? { task: (fileStep ? engine.ctx.mem.exported : engine.stepDone) ? 'done' : 'open' } : {}),
                ...(fileStep ? { output: engine.ctx.mem.exported || null, reviewed: engine.stepDone } : {}), ...(warning ? { warning } : {}) } } : {}),
            ...(engine.collapsed && state === 'step' ? { folded: 'The guide is folded, so the person does not see this step. Show the guide opens it.' } : {}),
            ...(state === 'step' && engine.explorer && !engine.explorer.el.hidden ? { files: 'The files of this step are in the list on screen tutorial. Click the first row that the step names, each further one with modifiers ["Control"], and drag one of them with to_ref view3d, which is the practice document there.' } : {}),
            practiceDocument: engine.ctx.app?.workspaceDocumentTitle?.() || null
        };
    };
    // A lesson loads its sample first.
    const loading = () => ['idle', 'busy'].includes(engine.state) || engine.state === 'intro' && !engine.introReady;
    const ready = async () => {
        for (let i = 0; i < 300 && loading(); i++) await wait(100);
    };
    // Files opened in a new tab replace the empty practice document, and with it the
    // one that carries out the steps. It cannot answer any more.
    const whileOpen = async (win, work) => {
        let timer;
        const gone = new Promise(resolve => {
            timer = setInterval(() => {
                if (!win.closed || !engine.ctx.app?.collaborationReady) return;
                resolve({ screen: 'tutorial-editor', practiceDocumentReplaced: true,
                    next: 'The practice document of these steps was replaced by another one. Take a new vase_ui_snapshot of screen tutorial-editor before you go on.' });
            }, 200);
        });
        try { return await Promise.race([work, gone]); } finally { clearInterval(timer); }
    };
    const answers = {
        async about() { await ready(); return report(); },
        async ui({ screen, action, ...args }) {
            await ready();
            if (screen === 'tutorial') {
                if (action === 'picture') return { picture: await engine.ctx.app.aiWindowPicture(document, args.maxWidth) };
                const card = () => engine.root.querySelector('.vg-final') || engine.card;
                const out = await pageDriver(document, { textOf: card, windows: () => [engine.ctx.win].filter(Boolean), busy: loading,
                    get outer() { return engine.state === 'step' ? engine.ctx.frame : null; } }).run({ action, ...args });
                await ready();
                return { ...out, tutorial: report() };
            }
            if (['intro', 'dialog'].includes(engine.state)) throw no('The tutorial covers its practice document now. Answer it first on screen tutorial.');
            const app = engine.ctx.app, mem = engine.mem;
            if (action === 'practice-saved') {
                if (args.token && args.token === mem.pendingOutput?.token) {
                    mem.exported = mem.pendingOutput.file;
                    delete mem.pendingOutput;
                }
                return { tutorial: report() };
            }
            if (!app) throw no('The practice document is still loading.');
            // Dispatch through the practice editor's own queue and revision checks.
            if (action === 'practice') {
                const { method, request } = args;
                if (!['describe', 'query', 'apply', 'render', 'export'].includes(method)
                    || request?.operation?.name === 'start-tutorial') throw no('Unsupported practice command.');
                const win = engine.ctx.win;
                const result = await whileOpen(win, win.v_aseAI[method](request));
                const pending = result?.dataUrl ? receipt(mem, result.filename) : {};
                if (request?.operation?.name === 'save-document' && result?.result?.unsavedChanges === false) {
                    const file = result.result.path || result.result.name;
                    if (file && mem === engine.mem && engine.step && outputs[engine.stepId()]?.test(file)) mem.exported = file;
                }
                return { ...result, ...pending, tutorial: report() };
            }
            const here = text => text?.replace(/\bscreen editor\b/g, 'screen tutorial-editor');
            try {
                const { documentId, collaborationRevision, activeDocumentId, next, ...out } = await whileOpen(engine.ctx.win, app.aiUI({ screen: 'editor', action, ...args }));
                if (out.savedTo && mem === engine.mem && engine.step && outputs[engine.stepId()]?.test(out.savedTo)) mem.exported = out.savedTo;
                for (const file of out.artifacts || []) Object.assign(out, receipt(mem, file.filename));
                // The next step looks at the document that has just come.
                if (out.practiceDocumentReplaced) await wait(600);
                await ready();
                return { ...out, ...(out.practiceDocumentReplaced ? { next } : {}), ...(out.otherDialog ? { otherDialog: here(out.otherDialog) } : {}), tutorial: report() };
            } catch (error) { throw Object.assign(error, { message: here(error.message) }); }
        }
    };
    const hello = () => channel.postMessage({ hello: true });
    channel.onmessage = async ({ data }) => {
        if (data?.ping) return hello();
        if (!data?.ask) return;
        let answer;
        try { answer = { result: await answers[data.ask](data.args || {}) }; }
        catch (error) { answer = { error: { message: error.message, code: error.code, outcome: error.outcome } }; }
        if (engine.state !== 'closed') channel.postMessage({ answer: data.id, ...answer });
    };
    const bye = () => channel.postMessage({ bye: true });
    window.addEventListener('pagehide', bye);
    const close = engine.onClose;
    engine.onClose = () => { bye(); close?.(); };
    hello();
}

/* ---------- in the window of the documents ---------- */
export function tutorialLine() {
    const channel = new BroadcastChannel(CHANNEL), waiting = new Map();
    let open = false, count = 0;
    const own = Math.random().toString(36).slice(2, 8);
    channel.onmessage = ({ data }) => {
        if (data?.hello) open = true;
        if (data?.bye) {
            open = false;
            for (const { resolve } of waiting.values()) resolve({ closed: true });
            waiting.clear();
        }
        const asked = waiting.get(data?.answer);
        if (!asked) return;
        waiting.delete(data.answer);
        if (data.error) asked.reject(Object.assign(Error(data.error.message), data.error)); else asked.resolve(data.result);
    };
    channel.postMessage({ ping: true });
    return {
        get isOpen() { return open; },
        // A new window needs a moment before it listens.
        async ready(seconds = 40) {
            for (let i = 0; i < seconds * 5 && !open; i++) await wait(200);
            return open;
        },
        ask(kind, args = {}, seconds = 280) {
            const id = `${own}-${++count}`;
            return new Promise((resolve, reject) => {
                const late = setTimeout(() => { waiting.delete(id); reject(Error('The tutorial window did not answer.')); }, seconds * 1000);
                const settle = done => value => { clearTimeout(late); done(value); };
                waiting.set(id, { resolve: settle(resolve), reject: settle(reject) });
                channel.postMessage({ ask: kind, id, args });
            });
        }
    };
}

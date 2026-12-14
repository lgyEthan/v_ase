/* v_ase Settings: app-wide preferences in one window.
 *
 * - General: interface language (English by default) and tutorial language.
 * - Appearance: light/dark theme and interface palette.
 * - Viewport defaults: how new documents and tabs start (projection,
 *   background, rendering, smoothness, anti-aliasing, axes, grid).
 *
 * The dialog lives in the top-level document (the workspace window), so it
 * covers the whole window. Every change applies at once and is shared by all
 * windows; nothing needs a Save button. Viewport defaults never change an open
 * tab unless the user presses "Apply to this tab".
 */
const STYLE_ID = 'vase-settings-style';
const DIALOG_ID = 'vase-settings';

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* Each viewport default: where it lives in a visual-settings snapshot, and the
   control in the editor's Display & guides panel that shows it for one tab. */
const VIEWPORT_DEFAULTS = [
    { id: 'projection', label: 'Projection', control: 'projection-mode', kind: 'select', path: ['display', 'projectionMode'],
      options: [['orthographic', 'Orthographic'], ['perspective', 'Perspective']] },
    { id: 'background', label: 'Background', control: 'viewport-background', kind: 'select', path: ['display', 'viewportBackground'],
      options: [['white', 'White'], ['dark', 'Dark']] },
    { id: 'rendering', label: 'Viewport rendering', control: 'atom-display-mode', kind: 'select', path: ['display', 'atomDisplayMode'],
      options: [['3d', '3D materials'], ['2d', '2D flat']] },
    { id: 'smoothness', label: 'Atom smoothness', control: 'sphere-quality', kind: 'select', path: ['sphereQuality'],
      options: [['auto', 'Auto'], ['low', 'Low'], ['medium', 'Medium'], ['high', 'High'], ['ultra', 'Ultra']] },
    { id: 'antialias', label: 'Anti-aliasing', control: 'chk-antialias', kind: 'check', path: ['antiAliasing'] },
    { id: 'axes', label: 'Cartesian axes', control: 'chk-axes', kind: 'check', path: ['display', 'showAxes'] },
    { id: 'grid', label: 'Grid', control: 'chk-grid', kind: 'check', path: ['display', 'showGrid'] },
];

const read = (object, path) => path.reduce((value, key) => (value == null ? value : value[key]), object);
const write = (object, path, value) => {
    let target = object;
    for (const key of path.slice(0, -1)) target = target[key] ??= {};
    target[path.at(-1)] = value;
};

function ensureStyles(doc) {
    if (doc.getElementById(STYLE_ID)) return;
    const link = doc.createElement('link');
    link.id = STYLE_ID;
    link.rel = 'stylesheet';
    link.href = new URL('./app_settings.css?v=0.6.4-2', import.meta.url).href;
    doc.head.appendChild(link);
}

function select(id, options, describedBy = '') {
    return `<select id="${id}"${describedBy ? ` aria-describedby="${describedBy}"` : ''}>${options.map(([value, label, lang]) =>
        `<option value="${esc(value)}"${lang ? ` lang="${lang}" data-i18n-skip` : ''}>${esc(label)}</option>`).join('')}</select>`;
}

function markup() {
    const defaults = VIEWPORT_DEFAULTS.map(item => `
        <div class="vs-row">
            <label for="vs-default-${item.id}">${esc(item.label)}</label>
            ${item.kind === 'check'
                ? `<input type="checkbox" id="vs-default-${item.id}" data-default="${item.id}">`
                : select(`vs-default-${item.id}`, item.options).replace('<select ', `<select data-default="${item.id}" `)}
        </div>`).join('');
    return `
    <form method="dialog" class="vs-frame">
        <header class="vs-head">
            <h2 id="vs-title">Settings</h2>
            <button type="submit" class="vs-close" value="close" aria-label="Close settings" title="Close (Esc)">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>
            </button>
        </header>
        <div class="vs-body">
            <nav class="vs-nav" aria-label="Settings sections">
                <a href="#vs-general" data-section="general" aria-current="true">General</a>
                <a href="#vs-appearance" data-section="appearance">Appearance</a>
                <a href="#vs-viewport" data-section="viewport">Viewport defaults</a>
            </nav>
            <div class="vs-pages">
                <section id="vs-general" class="vs-page" aria-labelledby="vs-general-title">
                    <h3 id="vs-general-title">General</h3>
                    <div class="vs-row">
                        <label for="ui-language">Language</label>
                        ${select('ui-language', [['en', 'English', 'en'], ['ko', '한국어', 'ko'], ['system', 'Follow system']], 'vs-language-note')}
                    </div>
                    <p id="vs-language-note" class="vs-note">Menus, panels and messages. Scientific terms such as Isosurface, file names and atom labels stay as they are.</p>
                    <div class="vs-row">
                        <label for="tutorial-language">Tutorial language</label>
                        ${select('tutorial-language', [['app', 'Same as interface'], ['en', 'English', 'en'], ['ko', '한국어', 'ko']], 'vs-tutorial-note')}
                    </div>
                    <p id="vs-tutorial-note" class="vs-note">The tutorial can be read in another language than the interface. Names of buttons and menus in it always match the screen.</p>
                </section>
                <section id="vs-appearance" class="vs-page" aria-labelledby="vs-appearance-title" hidden>
                    <h3 id="vs-appearance-title">Appearance</h3>
                    <div class="vs-row">
                        <label for="ui-theme">Theme</label>
                        ${select('ui-theme', [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']])}
                    </div>
                    <div class="vs-row">
                        <label for="ui-palette">Interface palette</label>
                        ${select('ui-palette', [['graphite', 'Graphite'], ['slate', 'Slate'], ['stone', 'Stone'], ['moss', 'Moss']])}
                    </div>
                    <p class="vs-note">Theme and palette change the interface only. The 3D background of each structure is a viewport setting.</p>
                </section>
                <section id="vs-viewport" class="vs-page" aria-labelledby="vs-viewport-title" hidden>
                    <h3 id="vs-viewport-title">Viewport defaults</h3>
                    <p class="vs-note">New documents and tabs start with these. Open tabs keep their own look.</p>
                    <p class="vs-status" id="vs-defaults-status" role="status"></p>
                    ${defaults}
                    <div class="vs-actions">
                        <button type="button" class="vs-btn" data-action="apply-tab">Apply to this tab</button>
                        <button type="button" class="vs-btn" data-action="from-tab" title="Use the current tab’s appearance, lighting and framing as the default">Use this tab’s look</button>
                        <button type="button" class="vs-btn vs-danger" data-action="reset">Restore v_ase defaults</button>
                    </div>
                    <p class="vs-note vs-feedback" role="status" aria-live="polite"></p>
                </section>
            </div>
        </div>
    </form>`;
}

class SettingsDialog {
    constructor(doc, host) {
        this.doc = doc;
        this.host = host;
        this.dialog = doc.createElement('dialog');
        this.dialog.id = DIALOG_ID;
        this.dialog.className = 'vase-settings';
        this.dialog.setAttribute('aria-labelledby', 'vs-title');
        this.dialog.innerHTML = markup();
        doc.body.appendChild(this.dialog);
        this.$ = selector => this.dialog.querySelector(selector);
        this.bind();
    }

    get app() { try { return this.host.app(); } catch { return null; } }
    get win() { return this.doc.defaultView; }

    bind() {
        const win = this.win;
        // Keep viewport shortcuts out of the native modal. Escape and Tab
        // retain their normal dialog and form-control behavior.
        this.dialog.addEventListener('keydown', event => event.stopPropagation());
        this.dialog.addEventListener('click', event => {
            if (event.target === this.dialog) this.dialog.close();   // backdrop
            const link = event.target.closest('[data-section]');
            if (link) { event.preventDefault(); this.show(link.dataset.section); }
        });
        this.$('#ui-language').addEventListener('change', event => {
            void this.host.setLanguage(event.target.value);
        });
        this.$('#tutorial-language').addEventListener('change', event => {
            win.v_aseI18n?.storeTutorial?.(event.target.value);
        });
        this.$('#ui-theme').addEventListener('change', event => this.host.setTheme({ preference: event.target.value }));
        this.$('#ui-palette').addEventListener('change', event => this.host.setTheme({ palette: event.target.value }));
        this.dialog.querySelectorAll('[data-default]').forEach(control => {
            control.addEventListener('change', () => void this.saveDefault(control));
        });
        this.$('[data-action="apply-tab"]').addEventListener('click', () => this.applyToTab());
        this.$('[data-action="from-tab"]').addEventListener('click', () => void this.useTabLook());
        this.$('[data-action="reset"]').addEventListener('click', event => void this.reset(event.currentTarget));
        const sync = () => { if (this.dialog.open) this.syncGeneral(); };
        win.addEventListener('v_ase-language-change', sync);
        win.addEventListener('v_ase-tutorial-language-change', sync);
        win.addEventListener('v_ase-theme-change', sync);
    }

    open(section = 'general') {
        this.syncGeneral();
        this.syncDefaults();
        this.feedback('');
        if (!this.dialog.open) this.dialog.showModal();
        this.show(section);
    }

    show(section) {
        const known = ['general', 'appearance', 'viewport'];
        if (!known.includes(section)) section = 'general';
        for (const name of known) {
            this.$(`#vs-${name}`).hidden = name !== section;
            const link = this.$(`[data-section="${name}"]`);
            if (name === section) link.setAttribute('aria-current', 'true'); else link.removeAttribute('aria-current');
        }
        const first = this.$(`#vs-${section} select, #vs-${section} input`);
        first?.focus({ preventScroll: true });
    }

    syncGeneral() {
        const i18n = this.win.v_aseI18n;
        if (i18n) {
            this.$('#ui-language').value = i18n.preference();
            this.$('#tutorial-language').value = i18n.tutorialPreference?.() || 'app';
        }
        const theme = this.win.v_aseTheme?.info?.() || {};
        this.$('#ui-theme').value = ['light', 'dark'].includes(theme.preference) ? theme.preference : 'system';
        this.$('#ui-palette').value = theme.palette || 'graphite';
    }

    /** The defaults new documents start from: saved ones, or v_ase's own. */
    baseDefaults() {
        const app = this.app;
        if (!app) return null;
        const source = app.personalVisualDefaults || app.factoryDesignSettings;
        return source ? app.clonePlain(source) : null;
    }

    syncDefaults() {
        const app = this.app;
        const base = this.baseDefaults();
        const available = Boolean(app && base);
        this.dialog.querySelectorAll('[data-default], [data-action]').forEach(control => { control.disabled = !available; });
        this.$('#vs-defaults-status').textContent = !available
            ? 'Open a document to change viewport defaults.'
            : app.hasPersonalVisualDefaults ? 'Using your saved defaults.' : 'Using v_ase defaults.';
        this.$('#vs-defaults-status').dataset.state = app?.hasPersonalVisualDefaults ? 'personal' : 'app';
        if (!available) return;
        for (const item of VIEWPORT_DEFAULTS) {
            const control = this.$(`#vs-default-${item.id}`);
            const value = read(base, item.path);
            if (item.kind === 'check') control.checked = value !== false;
            else control.value = item.options.some(([option]) => option === value) ? value : item.options[0][0];
        }
    }

    feedback(text, kind = 'info') {
        const box = this.$('.vs-feedback');
        box.textContent = text;
        box.dataset.kind = kind;
    }

    async storeDefaults(settings) {
        const app = this.app;
        const response = await app.api.saveUserVisualDefaults(settings);
        app.personalVisualDefaults = app.clonePlain(response?.settings || settings);
        app.hasPersonalVisualDefaults = true;
        app.updateVisualDefaultStatus?.();
        app.notifyWorkspaceVisualDefaults?.();
    }

    async saveDefault(control) {
        const item = VIEWPORT_DEFAULTS.find(entry => entry.id === control.dataset.default);
        const base = this.baseDefaults();
        if (!item || !base) return;
        write(base, item.path, item.kind === 'check' ? control.checked : control.value);
        if (item.path[0] === 'antiAliasing' || item.path[0] === 'sphereQuality') write(base, ['display', item.path[0]], read(base, item.path));
        try {
            await this.storeDefaults(base);
            this.syncDefaults();
            this.feedback('Saved. New documents and tabs will use it.', 'ok');
        } catch (error) {
            this.syncDefaults();
            this.feedback(`Could not save the default: ${error.message || error}`, 'error');
        }
    }

    /** Set this tab's Display & guides controls to the defaults, as if the
     * user changed each one there (so undo and the panel stay in step). */
    applyToTab() {
        const app = this.app;
        const doc = app?.renderer?.domElement?.ownerDocument;
        if (!app || !doc) return;
        let changed = 0;
        for (const item of VIEWPORT_DEFAULTS) {
            const control = doc.getElementById(item.control);
            const wanted = this.$(`#vs-default-${item.id}`);
            if (!control || !wanted) continue;
            if (item.kind === 'check') {
                if (control.checked === wanted.checked) continue;
                control.checked = wanted.checked;
            } else {
                if (control.value === wanted.value) continue;
                control.value = wanted.value;
            }
            control.dispatchEvent(new (control.ownerDocument.defaultView.Event)('change', { bubbles: true }));
            changed += 1;
        }
        this.feedback(changed ? 'Applied to this tab.' : 'This tab already uses these settings.', 'ok');
    }

    async useTabLook() {
        const app = this.app;
        if (!app) return;
        try {
            app.applyDisplayOptions?.();
            await this.storeDefaults(app.personalVisualDefaultsSnapshot());
            this.syncDefaults();
            this.feedback('This tab’s look is now the default for new documents and tabs.', 'ok');
        } catch (error) {
            this.feedback(`Could not save the default: ${error.message || error}`, 'error');
        }
    }

    async reset(button) {
        const app = this.app;
        if (!app) return;
        if (!app.hasPersonalVisualDefaults) { this.feedback('Already using v_ase defaults.', 'info'); return; }
        // A second press within a few seconds confirms; no extra dialog on top.
        if (button.dataset.confirm !== 'true') {
            button.dataset.confirm = 'true';
            button.textContent = 'Press again to restore';
            clearTimeout(this.resetTimer);
            this.resetTimer = setTimeout(() => { button.dataset.confirm = ''; button.textContent = 'Restore v_ase defaults'; }, 4000);
            return;
        }
        clearTimeout(this.resetTimer);
        button.dataset.confirm = '';
        button.textContent = 'Restore v_ase defaults';
        try {
            await app.api.clearUserVisualDefaults();
            app.personalVisualDefaults = null;
            app.hasPersonalVisualDefaults = false;
            app.updateVisualDefaultStatus?.();
            app.notifyWorkspaceVisualDefaults?.();
            this.syncDefaults();
            this.feedback('v_ase defaults restored for new documents. Open tabs are unchanged.', 'ok');
        } catch (error) {
            this.feedback(`Could not restore defaults: ${error.message || error}`, 'error');
        }
    }
}

const dialogs = new WeakMap();

/**
 * Open Settings in `doc`.
 * host: { app(): active editor app or null, setLanguage(pref), setTheme({preference?, palette?}) }
 */
export function openAppSettings(doc, host, section = 'general') {
    ensureStyles(doc);
    let dialog = dialogs.get(doc);
    if (!dialog || !dialog.dialog.isConnected) {
        dialog = new SettingsDialog(doc, host);
        dialogs.set(doc, dialog);
    }
    dialog.host = host;
    dialog.open(section);
    return dialog;
}

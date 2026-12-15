/* Interface language for v_ase.
 *
 * The editor is written in English. For another language, a translator walks
 * the rendered interface and replaces English strings that exactly match the
 * language's dictionary (static/i18n/<lang>.json); anything unmatched stays
 * English. Scientific data, file names, atom labels, the 3D canvas and form
 * values are never touched. A MutationObserver translates interface that
 * scripts add or update later, and the original text is kept so the language
 * can be switched back without reloading.
 *
 * The preference ('en', 'ko' or 'system') is stored like the theme: in a
 * host-wide cookie (shared by every loopback port of the desktop app) and in
 * localStorage. English is the default until the user picks something else.
 *
 * The tutorial has its own preference ('app', 'en' or 'ko'): it follows the
 * interface language unless the user asks for a specific one.
 *
 * Every open window and document follows a change made in any of them: the
 * browser's storage event reaches all same-origin documents, so language,
 * tutorial language and theme stay in step without a reload.
 */
export const LANGUAGES = [
    { id: 'en', label: 'English', native: 'English' },
    { id: 'ko', label: 'Korean', native: '한국어' },
    { id: 'system', label: 'Follow system', native: 'Follow system' },
];
const KEY = 'v_ase_ui_language';
const TUTORIAL_KEY = 'v_ase_tutorial_language';
const SUPPORTED = new Set(['en', 'ko']);

function readKey(key) {
    try {
        const cookie = document.cookie.split(';').map(s => s.trim()).find(s => s.startsWith(`${key}=`));
        if (cookie) return decodeURIComponent(cookie.slice(key.length + 1));
    } catch {}
    try { return localStorage.getItem(key) || ''; } catch { return ''; }
}

function writeKey(key, value) {
    try { document.cookie = `${key}=${encodeURIComponent(value)}; Path=/; Max-Age=31536000; SameSite=Lax`; } catch {}
    try { localStorage.setItem(key, value); } catch {}
}

const readStored = () => readKey(KEY);

/** 'en' (the default), 'ko' or 'system'. */
export function languagePreference() {
    const value = String(readStored() || '').toLowerCase();
    return SUPPORTED.has(value) || value === 'system' ? value : 'en';
}

export function systemLanguage() {
    const list = [...(navigator.languages || []), navigator.language || ''];
    return list.some(tag => String(tag).toLowerCase().startsWith('ko')) && !String(list[0] || '').toLowerCase().startsWith('en') ? 'ko' : 'en';
}

export function resolveLanguage(preference = languagePreference()) {
    return SUPPORTED.has(preference) ? preference : systemLanguage();
}

export function storeLanguagePreference(preference) {
    const value = SUPPORTED.has(preference) || preference === 'system' ? preference : 'en';
    writeKey(KEY, value);
    return value;
}

/** Tutorial language preference: 'app' (follow the interface), 'en' or 'ko'. */
export function tutorialLanguagePreference() {
    const value = String(readKey(TUTORIAL_KEY) || '').toLowerCase();
    return SUPPORTED.has(value) ? value : 'app';
}

/** The language the tutorial text is shown in. */
export function tutorialLanguage(preference = tutorialLanguagePreference()) {
    return SUPPORTED.has(preference) ? preference : (SUPPORTED.has(activeLanguage) ? activeLanguage : resolveLanguage());
}

const announceTutorialLanguage = () => {
    try {
        window.dispatchEvent(new CustomEvent('v_ase-tutorial-language-change', {
            detail: { language: tutorialLanguage(), preference: tutorialLanguagePreference() } }));
    } catch {}
};

export function storeTutorialLanguagePreference(preference) {
    const value = SUPPORTED.has(preference) ? preference : 'app';
    writeKey(TUTORIAL_KEY, value);
    announceTutorialLanguage();
    return value;
}

const dictionaries = new Map();
export function loadDictionary(lang) {
    if (!SUPPORTED.has(lang) || lang === 'en') return Promise.resolve(null);
    if (!dictionaries.has(lang)) {
        const url = new URL(`./i18n/${lang}.json?v=0.6.6-5`, import.meta.url);
        dictionaries.set(lang, fetch(url).then(r => (r.ok ? r.json() : null)).catch(() => null));
    }
    return dictionaries.get(lang);
}

const normalize = text => text.replace(/[\s ]+/g, ' ').trim();
const ATTRIBUTES = ['title', 'aria-label', 'placeholder', 'data-tooltip', 'data-disabled-tooltip', 'alt', 'label', 'data-tip'];
const INLINE = new Set(['B', 'STRONG', 'I', 'EM', 'KBD', 'CODE', 'SPAN', 'A', 'SMALL', 'SUB', 'SUP', 'U', 'VAR', 'MARK']);
const SKIP = new Set(['SCRIPT', 'STYLE', 'SVG', 'CANVAS', 'TEXTAREA', 'PRE', 'CODE', 'MATH', 'NOSCRIPT', 'TEMPLATE']);
const SKIP_SELECTOR = '[data-i18n-skip], [contenteditable=""], [contenteditable="true"], #vg-root, .vg-launch, .atom-label-layer, .viewport-label-layer';

class Translator {
    constructor(doc, dictionary) {
        this.doc = doc;
        this.text = new Map(Object.entries(dictionary?.text || {}));
        this.mixed = new Map(Object.entries(dictionary?.mixed || {}));
        this.patterns = (dictionary?.patterns || []).map(([source, replacement]) => {
            try { return [new RegExp(source), replacement]; } catch { return null; }
        }).filter(Boolean);
        this.cache = new Map();
        this.originals = new WeakMap();   // Text node -> original value
        this.written = new WeakMap();     // Text node -> value we wrote
        this.attrOriginals = new WeakMap(); // Element -> Map(attr -> original)
        this.mixedOriginals = new WeakMap(); // Element -> original child nodes
        this.touched = [];                // WeakRefs, for reverting
        this.observer = null;
        this.busy = false;
    }

    lookup(raw) {
        if (!raw) return null;
        const key = normalize(raw);
        if (!key || !/[A-Za-z]/.test(key)) return null;
        if (this.cache.has(key)) return this.cache.get(key);
        let result = this.text.get(key) ?? null;
        if (result === null && key.length < 240) {
            for (const [re, replacement] of this.patterns) {
                if (re.test(key)) { result = key.replace(re, replacement); break; }
            }
        }
        if (this.cache.size > 6000) this.cache.clear();
        this.cache.set(key, result);
        return result;
    }

    skipped(element) {
        for (let el = element; el && el.nodeType === 1; el = el.parentElement) {
            if (SKIP.has(el.tagName.toUpperCase())) return true;
        }
        return Boolean(element?.closest?.(SKIP_SELECTOR));
    }

    translateText(node) {
        const value = node.nodeValue;
        if (!value || this.written.get(node) === value) return;
        const translated = this.lookup(value);
        if (translated === null) return;
        const lead = value.match(/^\s*/)[0], tail = value.match(/\s*$/)[0];
        const next = `${lead}${translated}${tail}`;
        if (next === value) return;
        if (!this.originals.has(node)) this.touched.push(new WeakRef(node));
        this.originals.set(node, value);
        this.written.set(node, next);
        node.nodeValue = next;
    }

    translateAttributes(element) {
        for (const name of ATTRIBUTES) {
            const value = element.getAttribute(name);
            if (!value) continue;
            const store = this.attrOriginals.get(element);
            if (store?.get(`w:${name}`) === value) continue;
            const translated = this.lookup(value);
            if (translated === null || translated === value) continue;
            let map = store;
            if (!map) { map = new Map(); this.attrOriginals.set(element, map); this.touched.push(new WeakRef(element)); }
            map.set(name, value);
            map.set(`w:${name}`, translated);
            element.setAttribute(name, translated);
        }
        if (element.tagName === 'INPUT' && /^(button|submit|reset)$/i.test(element.type) && element.value) {
            const translated = this.lookup(element.value);
            if (translated !== null) element.value = translated;
        }
    }

    /** Elements mixing text with inline markup are translated as one sentence. */
    translateMixed(element) {
        if (this.mixedOriginals.has(element) || !this.mixed.size) return;
        const children = [...element.childNodes];
        if (children.length < 2) return;
        let hasText = false, n = 0;
        const parts = [];
        const elements = [];
        for (const child of children) {
            if (child.nodeType === 3) { if (child.nodeValue.trim()) hasText = true; parts.push(child.nodeValue); }
            else if (child.nodeType === 1 && INLINE.has(child.tagName.toUpperCase())) { parts.push(`{${n++}}`); elements.push(child); }
            else if (child.nodeType === 8) continue;
            else return;
        }
        if (!hasText || !elements.length) return;
        const template = this.mixed.get(normalize(parts.join('')));
        if (!template) return;
        this.mixedOriginals.set(element, children);
        this.touched.push(new WeakRef(element));
        const fragment = this.doc.createDocumentFragment();
        const used = new Set();
        template.split(/(\{\d+\})/).forEach(piece => {
            const match = piece.match(/^\{(\d+)\}$/);
            if (match && elements[Number(match[1])] && !used.has(match[1])) { used.add(match[1]); fragment.appendChild(elements[Number(match[1])]); }
            else if (piece) {
                const text = this.doc.createTextNode(piece);
                this.written.set(text, piece);
                fragment.appendChild(text);
            }
        });
        // Keep spacing around the sentence the way the markup had it.
        element.replaceChildren(fragment);
    }

    translateTree(root) {
        if (!root) return;
        if (root.nodeType === 3) {
            if (!this.skipped(root.parentElement)) this.translateText(root);
            return;
        }
        if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
        const start = root.nodeType === 9 ? root.body : root;
        if (!start || (start.nodeType === 1 && this.skipped(start))) return;
        const walker = this.doc.createTreeWalker(start, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
            acceptNode: node => {
                if (node.nodeType === 1) {
                    const tag = node.tagName.toUpperCase();
                    if (SKIP.has(tag) || node.matches?.(SKIP_SELECTOR)) return NodeFilter.FILTER_REJECT;
                }
                return NodeFilter.FILTER_ACCEPT;
            },
        });
        const elements = [], texts = [];
        if (start.nodeType === 1) elements.push(start);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) (node.nodeType === 1 ? elements : texts).push(node);
        for (const element of elements) { this.translateAttributes(element); this.translateMixed(element); }
        for (const text of texts) if (text.isConnected) this.translateText(text);
    }

    start() {
        this.translateTree(this.doc);
        this.observer = new MutationObserver(records => {
            for (const record of records) {
                if (record.type === 'characterData') {
                    if (!this.skipped(record.target.parentElement)) this.translateText(record.target);
                } else if (record.type === 'attributes') {
                    if (!this.skipped(record.target)) this.translateAttributes(record.target);
                } else {
                    record.addedNodes.forEach(node => this.translateTree(node));
                    if (record.target.nodeType === 1 && !this.skipped(record.target)) this.translateMixed(record.target);
                }
            }
        });
        this.observer.observe(this.doc.documentElement, {
            subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES,
        });
    }

    stop({ revert = true } = {}) {
        this.observer?.disconnect();
        this.observer = null;
        if (!revert) return;
        for (const ref of this.touched) {
            const node = ref.deref();
            if (!node) continue;
            if (node.nodeType === 3 && this.originals.has(node)) {
                if (node.nodeValue === this.written.get(node)) node.nodeValue = this.originals.get(node);
            } else if (node.nodeType === 1) {
                const children = this.mixedOriginals.get(node);
                if (children) node.replaceChildren(...children);
                const attrs = this.attrOriginals.get(node);
                attrs?.forEach((value, name) => {
                    if (!name.startsWith('w:') && node.getAttribute(name) === attrs.get(`w:${name}`)) node.setAttribute(name, value);
                });
            }
        }
        this.touched = [];
    }
}

let active = null;
let activeLanguage = 'en';

/** Apply a language to this document; resolves with the language in effect. */
export async function applyLanguage(lang = resolveLanguage(), doc = document) {
    lang = SUPPORTED.has(lang) ? lang : 'en';
    if (lang === activeLanguage && (lang === 'en' || active)) return lang;
    active?.stop({ revert: true });
    active = null;
    activeLanguage = lang;
    doc.documentElement.lang = lang;
    doc.documentElement.dataset.uiLanguage = lang;
    if (lang !== 'en') {
        const dictionary = await loadDictionary(lang);
        if (activeLanguage !== lang) return activeLanguage;
        if (dictionary) {
            active = new Translator(doc, dictionary);
            const begin = () => active?.start();
            if (doc.body) begin(); else doc.addEventListener('DOMContentLoaded', begin, { once: true });
        }
    }
    try { window.dispatchEvent(new CustomEvent('v_ase-language-change', { detail: { language: lang, preference: languagePreference() } })); } catch {}
    return lang;
}

export function currentLanguage() { return activeLanguage; }

/** Translate one string with the active dictionary (for code that builds text). */
export function translate(text) {
    if (!active) return text;
    return active.lookup(text) ?? text;
}

window.v_aseI18n = {
    languages: LANGUAGES, preference: languagePreference, resolve: resolveLanguage,
    current: currentLanguage, apply: applyLanguage, store: storeLanguagePreference, translate,
    tutorialPreference: tutorialLanguagePreference, tutorialLanguage, storeTutorial: storeTutorialLanguagePreference,
};

// A change made in another window or document of this app. The storage event
// never fires in the document that wrote the value, so nothing runs twice.
window.addEventListener('storage', event => {
    if (event.key === KEY) {
        void applyLanguage(resolveLanguage());
    } else if (event.key === TUTORIAL_KEY) {
        announceTutorialLanguage();
    } else if (event.key === 'v_ase_ui_theme' || event.key === 'v_ase_ui_palette') {
        const theme = window.v_aseTheme;
        if (!theme?.applyPresentation) return;
        const info = theme.info?.() || {};
        theme.applyPresentation({
            preference: readKey('v_ase_ui_theme') || info.preference,
            palette: readKey('v_ase_ui_palette') || info.palette,
        }, { persist: false });
    }
});
// A language change also changes what "same as the interface" means.
window.addEventListener('v_ase-language-change', () => {
    if (tutorialLanguagePreference() === 'app') announceTutorialLanguage();
});

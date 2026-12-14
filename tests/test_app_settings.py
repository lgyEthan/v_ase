"""App-wide Settings: language (English by default), tutorial language,
theme and viewport defaults, and how every entry point reaches them."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "v_ase" / "static"


def read(path):
    return (STATIC / path).read_text(encoding="utf-8")


def test_interface_language_defaults_to_english_everywhere():
    i18n = read("i18n.js")
    # Nothing stored means English; "system" is an explicit choice.
    assert "return SUPPORTED.has(value) || value === 'system' ? value : 'en';" in i18n
    for page in ("index.html", "workspace.html"):
        html = read(page)
        assert "stored === 'en' || stored === 'ko' ? stored : stored === 'system' ? system : 'en'" in html
        # One module instance per page: every import uses the same URL.
        assert "i18n.js?v=0.6.5-5" in html
    assert "../i18n.js?v=0.6.5-5" in read("guide/engine.js")


def test_language_theme_and_tutorial_language_follow_other_windows():
    i18n = read("i18n.js")
    assert "window.addEventListener('storage'" in i18n
    for key in ("event.key === KEY", "event.key === TUTORIAL_KEY", "'v_ase_ui_theme'", "'v_ase_ui_palette'"):
        assert key in i18n
    assert "export function tutorialLanguage(" in i18n
    assert "export function storeTutorialLanguagePreference(" in i18n
    assert "v_ase-tutorial-language-change" in i18n


def test_every_preferences_entry_opens_the_settings_window():
    main_js = read("main.js")
    assert "else if(action==='preferences')void this.openAppSettings();" in main_js
    assert "else if (action === 'preferences') void this.openAppSettings();" in main_js
    assert "async openAppSettings(section = 'general')" in main_js
    assert "async openAppSettings(section = 'general')" in read("workspace.js")
    host = (ROOT / "desktop" / "host-adapter.js").read_text(encoding="utf-8")
    assert "if (id === 'preferences') return app.openAppSettings();" in host
    native = (ROOT / "desktop" / "main.cjs").read_text(encoding="utf-8")
    assert "label:'Settings…', accelerator:'Command+,'" in native
    assert "label: 'Settings…', accelerator: 'Ctrl+,'" in native
    assert "'Settings…': '설정…'" in native
    index = read("index.html")
    assert 'data-editor-menu-action="preferences">Settings…<' in index
    # The tab's Viewport panel no longer carries app-wide controls.
    for control in ("ui-theme", "ui-palette", "ui-language"):
        assert f'id="{control}"' not in index


def test_settings_window_offers_every_app_setting():
    settings = read("app_settings.js")
    for control in ("'ui-language'", "'tutorial-language'", "'ui-theme'", "'ui-palette'"):
        assert f"select({control}" in settings
    assert "['en', 'English', 'en'], ['ko', '한국어', 'ko'], ['system', 'Follow system']" in settings
    assert "['app', 'Same as interface']" in settings
    for default in ("projection-mode", "viewport-background", "atom-display-mode", "sphere-quality",
                    "chk-antialias", "chk-axes", "chk-grid"):
        assert f"control: '{default}'" in settings
        assert f'id="{default}"' in read("index.html")
    # Defaults never touch open tabs unless asked; reset needs a second press.
    assert "Apply to this tab" in settings and "Press again to restore" in settings
    assert "dialog.showModal()" in settings


def test_settings_text_is_translated_to_korean():
    settings = read("app_settings.js")
    ko = json.loads(read("i18n/ko.json"))
    text = ko["text"]
    patterns = [re.compile(source) for source, _ in ko["patterns"]]
    strings = set(re.findall(r"label: '([^']+)'", settings))
    # Option labels ([value, 'Label']); internal paths and values are lower case.
    strings |= set(re.findall(r"\['[a-z0-9]+', '([A-Z0-9][^'’]*)'\]", settings))
    strings |= set(re.findall(r">([A-Z][^<>${}]+?)<", settings))
    strings |= set(re.findall(r"(?:textContent = |this\.feedback\()'([^']+)'", settings))
    strings |= {"Use this tab’s look", "This tab’s look is now the default for new documents and tabs."}
    missing = sorted(s for s in strings
                     if s not in text and not any(p.search(s) for p in patterns)
                     and s not in {"English"})
    assert not missing, missing


def test_language_dictionaries_ship_in_the_wheel_and_sdist():
    # Without them the packaged app only translates its native menu bar.
    import tomllib
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "static/i18n/*.json" in config["tool"]["setuptools"]["package-data"]["v_ase"]
    assert "recursive-include v_ase/static/i18n *.json" in (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert list((STATIC / "i18n").glob("*.json"))


def test_tutorial_reads_its_own_language_and_can_switch():
    engine = read("guide/engine.js")
    assert "this.lang = tutorialLanguage();" in engine
    assert "window.addEventListener('v_ase-tutorial-language-change', relabel);" in engine
    # A picker on the card and on the progress bar: same as the app (default),
    # English or Korean. It never changes the interface language.
    assert "<select data-vg-lang" in engine
    assert "option('app', this.t('langApp', appName))" in engine
    assert "${this.languageToggle('card')}" in engine
    assert "storeTutorialLanguagePreference(value);" in engine
    # UI names inside the tutorial always come from the interface dictionary.
    lessons = read("guide/lessons.js")
    assert "window.v_aseI18n?.translate?.(text)" in lessons
    css = read("guide/guide.css")
    # The docked bar spans the window and never wraps its labels.
    assert "position: fixed; left: 0; right: 0; bottom: 0;" in css and ".vg-hud > *, .vg-hud-cat { flex-shrink: 0; white-space: nowrap; }" in css


def test_finished_tutorial_steps_wait_for_next():
    engine = read("guide/engine.js")
    complete = engine[engine.index("    complete(silent = false) {"):engine.index("    async next() {")]
    assert "this.next()" not in complete and "setTimeout" not in complete
    assert "classList.add('vg-ready')" in engine
    assert "nextHint" in engine
    assert "nextDelay" not in read("guide/lessons.js")


def test_window_title_follows_the_interface_language():
    workspace = read("workspace.js")
    assert "i18n.translate(this.documentTitle)" in workspace

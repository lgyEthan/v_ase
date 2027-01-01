'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { createQuietWindows } = require('../quiet-windows.cjs');

let nextId = 0;
class Window extends EventEmitter {
    constructor({ visible = false, minimized = false } = {}) {
        super();
        Object.assign(this, { calls: [], visible, minimized, full: false, webContents: { id: ++nextId } });
    }
    isVisible() { return this.visible && !this.minimized; }
    isMinimized() { return this.minimized; }
    isDestroyed() { return false; }
    isFullScreen() { return this.full; }
    getMediaSourceId() { return `window:${this.webContents.id}:0`; }
    show() { this.calls.push('show'); this.visible = true; }
    focus() { this.calls.push('focus'); this.emit('focus'); }
    showInactive() { this.calls.push('showInactive'); this.visible = true; }
    minimize() { this.calls.push('minimize'); this.minimized = true; }
    moveAbove(id) { this.calls.push(`above ${id}`); }
    setFullScreen(on) { this.calls.push(`full ${on}`); this.full = on; this.emit(on ? 'enter-full-screen' : 'leave-full-screen'); }
}
const make = (options = {}) => {
    const desk = { focused: null };
    const quiet = createQuietWindows({ BrowserWindow: { getFocusedWindow: () => desk.focused }, platform: 'darwin', linger: 20, patience: 50, ...options });
    return { desk, quiet };
};

test('a window that the person opens comes to the front', () => {
    const { quiet } = make(), window = new Window();
    quiet.present(window, false);
    assert.deepEqual(window.calls, ['show', 'focus']);
});

test('a window that an AI opens never takes the keyboard or the front', () => {
    for (const platform of ['darwin', 'win32', 'linux']) {
        const { desk, quiet } = make({ platform });
        const beside = new Window({ visible: true }), below = new Window({ visible: true, minimized: true });

        const above = new Window();
        quiet.present(above, true, beside);
        assert.deepEqual(above.calls, ['showInactive', `above ${beside.getMediaSourceId()}`]);

        const hidden = new Window();                   // v_ase itself is minimized
        quiet.present(hidden, true, below);
        assert.deepEqual(hidden.calls, platform === 'win32' ? ['showInactive', 'minimize'] : ['minimize']);

        const first = new Window();                    // the AI started the app
        quiet.present(first, true);
        assert.equal(first.minimized, true);

        const old = new Window({ visible: true, minimized: true });
        quiet.present(old, true, beside);
        assert.deepEqual(old.calls, []);

        desk.focused = beside;                         // the person is in v_ase
        const watched = new Window();
        quiet.present(watched, true, beside);
        assert.deepEqual(watched.calls, ['showInactive']);
    }
});

test('full screen waits until the person comes back to v_ase', async () => {
    const { desk, quiet } = make(), window = new Window({ visible: true });
    quiet.watch(window);
    assert.equal(await quiet.setFullScreen(window, true), 'later');
    assert.deepEqual(window.calls, []);
    desk.focused = window;
    window.emit('focus');
    assert.equal(window.full, true);
    assert.equal(await quiet.setFullScreen(window, true), true);
    assert.equal(await quiet.setFullScreen(window, false), false);

    desk.focused = null;                               // taken back before they came
    await quiet.setFullScreen(window, true);
    await quiet.setFullScreen(window, false);
    window.emit('focus');
    assert.equal(window.full, false);
});

test('a page counts as at work a moment longer than its command', async () => {
    const { quiet } = make(), window = new Window();
    const id = window.webContents.id;
    quiet.watch(window);
    quiet.setWorking(id, true);
    assert.equal(quiet.isWorking(id), true);
    quiet.setWorking(id, false);
    assert.equal(quiet.isWorking(id), true);
    await new Promise(resolve => setTimeout(resolve, 60));
    assert.equal(quiet.isWorking(id), false);
    quiet.setWorking(id, true);
    window.emit('closed');
    assert.equal(quiet.isWorking(id), false);
});

test('an AI opens no dialog in front of a person who is elsewhere', () => {
    const { desk, quiet } = make(), window = new Window();
    quiet.allowDialog(window.webContents.id);
    quiet.setWorking(window.webContents.id, true);
    assert.throws(() => quiet.allowDialog(window.webContents.id), /only the person can answer/);
    desk.focused = window;
    quiet.allowDialog(window.webContents.id);
    quiet.setWorking(window.webContents.id, false);
});

test('the desktop app takes the front only through these rules', () => {
    const fs = require('node:fs'), path = require('node:path');
    const main = fs.readFileSync(path.join(__dirname, '../main.cjs'), 'utf8');
    assert.match(main, /backgroundThrottling: false/);
    assert.doesNotMatch(main, /backgroundThrottling: !smoke|steal: true/);
});

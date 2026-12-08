'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const { EventEmitter } = require('node:events');

// Exercise the production handlers with Electron's synchronous last-window
// event ordering. In particular, a cancelled will-quit must remain cancelled.
function fixture(t, decisions, localBuildLabel) {
    const app = new EventEmitter();
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'vase-lifecycle-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    let userData = root;
    let quitRequests = 0;
    const revoked = [];
    const switches = new Map();
    Object.assign(app, {
        commandLine: { appendSwitch: (key, value) => switches.set(key, value) },
        setName() {}, getPath: () => userData, setPath: (_, value) => { userData = value; },
        requestSingleInstanceLock: () => true,
        whenReady: () => ({ then: () => ({ catch() {} }) }),
        quit() {
            quitRequests++;
            app.emit('will-quit', { preventDefault() {} });
        },
    });
    const electron = { app, dialog: { showErrorBox: (...args) => assert.fail(args.join(': ')) } };
    const context = vm.createContext({
        require: name => name === 'electron' ? electron
            : name === './package.json' ? { localBuildLabel }
            : name === './file-vault.cjs' ? { FileVault: class { async revoke(id) { revoked.push(id); } } }
                : name.startsWith('./') ? require(path.join(__dirname, '..', name)) : require(name),
        process: { argv: ['electron', '.'], cwd: () => process.cwd(), platform: process.platform, env: {} },
        __dirname: path.join(__dirname, '..'), console, URL, setTimeout, clearTimeout,
        fetch: async () => ({ ok: true }),
    });
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../main.cjs'), 'utf8'), context);
    assert.equal(switches.get('num-raster-threads'), '1');
    const targets = decisions.map((allowed, id) => ({
        destroyed: false, show() {}, focus() {}, isDestroyed() { return this.destroyed; },
        webContents: { id, executeJavaScript: async () => allowed,
            getURL: () => `http://localhost/workspace?workspace_id=fixture-${id}` },
        destroy() {
            this.destroyed = true;
            if (targets.every(target => target.destroyed)) app.emit('window-all-closed');
        },
    }));
    context.targets = targets;
    vm.runInContext('targets.forEach(target => windows.add(target))', context);
    return { app, root, targets, revoked, quitRequests: () => quitRequests,
        close: index => vm.runInContext(`closeWindowSafely(targets[${index}])`, context),
        quit: () => vm.runInContext('quitSafely()', context) };
}

test('closing the last window requests quit exactly once, preserving cancellation', async t => {
    const f = fixture(t, [true]);
    let willQuit = 0;
    f.app.on('will-quit', event => { willQuit++; event.preventDefault(); });
    assert.equal(await f.close(0), true);
    assert.equal(f.quitRequests(), 1);
    assert.equal(willQuit, 1);
    assert.deepEqual(f.revoked, [0]);
});

test('closing one of several windows leaves the application running', async t => {
    const f = fixture(t, [true, true]);
    assert.equal(await f.close(0), true);
    assert.equal(f.quitRequests(), 0);
    assert.equal(f.targets[1].destroyed, false);
    assert.equal(await f.close(1), true);
    assert.equal(f.quitRequests(), 1);
});

test('explicit Quit releases every window and requests quit exactly once', async t => {
    const f = fixture(t, [true, true]);
    await f.quit();
    assert.deepEqual(f.revoked, [0, 1]);
    assert.equal(f.quitRequests(), 1);
    // Electron can deliver window lifecycle events after the initiating call.
    f.app.emit('window-all-closed');
    await f.quit();
    assert.equal(f.quitRequests(), 1);
});

test('cancelled close or Quit preserves windows and file grants', async t => {
    const close = fixture(t, [false]);
    assert.equal(await close.close(0), false);
    assert.equal(close.targets[0].destroyed, false);
    assert.equal(close.quitRequests(), 0);
    assert.deepEqual(close.revoked, []);
    const quit = fixture(t, [true, false]);
    await quit.quit();
    assert.equal(quit.targets.some(target => target.destroyed), false);
    assert.equal(quit.quitRequests(), 0);
    assert.deepEqual(quit.revoked, []);
});

test('labeled candidates isolate their profile and keep normal close semantics', async t => {
    const f = fixture(t, [true], '0.5.4-win-test');
    assert.equal(f.app.getPath('userData'), path.join(f.root, 'candidates', '0.5.4-win-test'));
    assert.equal(await f.close(0), true);
    assert.equal(f.quitRequests(), 1);
});

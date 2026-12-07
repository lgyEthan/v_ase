'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const afterPack = require('../scripts/after_pack.cjs');
const { version } = require('../package.json');

test('desktop packaging requires a complete, matching staged Python runtime', async t => {
    const appOutDir = await fs.mkdtemp(path.join(os.tmpdir(), 'vase-after-pack-'));
    t.after(() => fs.rm(appOutDir, { recursive: true, force: true }));
    const context = { appOutDir, electronPlatformName: 'win32', packager: { projectDir: path.resolve(__dirname, '..'), appInfo: { version } } };
    const runtime = path.join(appOutDir, 'resources', 'python');
    const manifest = path.join(runtime, 'v_ase-desktop-runtime.json');
    await fs.mkdir(runtime, { recursive: true });
    await assert.rejects(afterPack(context), /Missing or stale scientific runtime/);

    await fs.writeFile(path.join(runtime, 'python.exe'), 'runtime placeholder');
    await fs.writeFile(manifest, JSON.stringify({ v_ase: '0.0.0', wheel_sha256: 'a'.repeat(64) }));
    await assert.rejects(afterPack(context), /Missing or stale scientific runtime/);
    await fs.writeFile(manifest, JSON.stringify({ v_ase: version }));
    await assert.rejects(afterPack(context), /Missing or stale scientific runtime/);

    await fs.writeFile(manifest, JSON.stringify({ v_ase: version, wheel_sha256: 'a'.repeat(64) }));
    await assert.rejects(afterPack(context), /third-party-python.json/);
    await fs.writeFile(path.join(runtime, 'third-party-python.json'), '{}');
    await assert.rejects(afterPack(context), /ffmpeg.exe/);
    const video = path.join(appOutDir, 'resources', 'video');
    await fs.mkdir(video);
    await fs.writeFile(path.join(video, 'ffmpeg.exe'), 'encoder fixture');
    await fs.writeFile(path.join(appOutDir, 'LICENSE.electron.txt'), 'Electron license fixture');
    await fs.writeFile(path.join(appOutDir, 'LICENSES.chromium.html'), 'Chromium notices fixture');
    await afterPack(context);
    assert.match(await fs.readFile(path.join(appOutDir, 'resources', 'THIRD-PARTY-NOTICES.md'), 'utf8'),
        /third-party-python.json/);
});

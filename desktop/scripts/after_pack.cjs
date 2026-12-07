'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');

// Run before electron-builder signs the framework and application resources.
module.exports = async context => {
    const { appOutDir, electronPlatformName, packager } = context;
    const mac = electronPlatformName === 'darwin';
    const contents = mac ? path.join(appOutDir, `${packager.appInfo.productFilename}.app`, 'Contents') : appOutDir;
    const resources = path.join(contents, mac ? 'Resources' : 'resources');
    const runtime = path.join(resources, 'python');
    const manifest = await fs.readFile(path.join(runtime, 'v_ase-desktop-runtime.json'), 'utf8')
        .then(JSON.parse).catch(() => null);
    if (manifest?.v_ase !== packager.appInfo.version || !/^[a-f0-9]{64}$/.test(manifest.wheel_sha256)
        || !await fs.stat(path.join(runtime, mac ? 'bin/python3' : 'python.exe')).then(stat => stat.isFile(), () => false)) {
        throw new Error(`Missing or stale scientific runtime for ${packager.appInfo.version}. Run python scripts/prepare_runtime.py first.`);
    }
    await fs.copyFile(path.join(packager.projectDir, 'THIRD-PARTY-NOTICES.md'),
        path.join(resources, 'THIRD-PARTY-NOTICES.md'));
    await fs.access(path.join(runtime, 'third-party-python.json'));
    await fs.access(path.join(resources, 'video', mac ? 'ffmpeg' : 'ffmpeg.exe'));
    const licenseDirectory = mac ? resources : appOutDir;
    if (!mac) {
        for (const name of ['LICENSE.electron.txt', 'LICENSES.chromium.html']) {
            await fs.access(path.join(licenseDirectory, name));
        }
        return;
    }
    const electronDistribution = path.join(packager.projectDir, 'node_modules', 'electron', 'dist');
    for (const [sourceName, installedName] of [
        ['LICENSE', 'LICENSE.electron.txt'],
        ['LICENSES.chromium.html', 'LICENSES.chromium.html'],
    ]) {
        await fs.copyFile(path.join(electronDistribution, sourceName), path.join(licenseDirectory, installedName));
    }
    const source = path.join(context.packager.projectDir, 'runtime', 'graphics');
    await fs.copyFile(path.join(source, 'libvulkan.dylib'),
        path.join(contents, 'Frameworks', 'Electron Framework.framework', 'Libraries', 'libvulkan.dylib'));
    await fs.cp(source, path.join(resources, 'graphics'), { recursive: true });
};

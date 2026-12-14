'use strict';

const { spawn } = require('node:child_process');
const fs = require('node:fs');
const fsp = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { Readable, Transform } = require('node:stream');
const { pipeline } = require('node:stream/promises');
const { packages } = require('./cycles-catalog.json');

const maxBytes = 256 * 1024 * 1024;

function offerForPlatform() {
    const offer = packages[`${process.platform}-${process.arch}`];
    if (!offer || !/^[a-f0-9]{64}$/.test(offer.sha256)
        || !Number.isSafeInteger(offer.bytes) || offer.bytes < 1 || offer.bytes > maxBytes) return null;
    return offer;
}

function permittedDownload(url) {
    return url.protocol === 'https:' && url.hostname === 'github.com'
        && url.pathname.startsWith('/lgyEthan/v_ase/releases/download/')
        && !url.username && !url.password;
}

async function downloadPackage(offer, destination) {
    const url = new URL(offer.url);
    if (!permittedDownload(url)) throw new Error('The Cycles download address is invalid.');
    const response = await fetch(url, { signal: AbortSignal.timeout(300_000) });
    if (!response.ok || !response.body) throw new Error('Could not download the Cycles add-on.');
    const final = new URL(response.url);
    if (final.protocol !== 'https:' || !(final.hostname === 'release-assets.githubusercontent.com'
        || permittedDownload(final))) throw new Error('The Cycles download was redirected to an unexpected address.');
    let received = 0;
    const byteLimit = new Transform({
        transform(chunk, encoding, callback) {
            received += chunk.length;
            callback(received <= offer.bytes ? null : new Error('The Cycles download exceeds its expected size.'), chunk);
        }
    });
    await pipeline(Readable.fromWeb(response.body), byteLimit, fs.createWriteStream(destination, {flags: 'wx'}));
    if (received !== offer.bytes) throw new Error('The Cycles download is incomplete.');
}

async function installVerifiedArchive(archive, directory, offer, python, sourceRoot) {
    const stat = await fsp.stat(archive);
    if (!stat.isFile() || stat.size !== offer.bytes) throw new Error('Choose the verified Cycles ZIP for this version and platform.');
    const entry = sourceRoot
        ? ['-I', '-B', '-c', `import sys,runpy;sys.path.insert(0,${JSON.stringify(sourceRoot)});runpy.run_module('v_ase.cycles_addon',run_name='__main__')`]
        : ['-I', '-B', '-m', 'v_ase.cycles_addon'];
    await new Promise((resolve, reject) => {
        const child = spawn(python, [...entry, archive, directory, offer.sha256], {
            stdio: ['ignore', 'ignore', 'pipe'], windowsHide: true,
        });
        let detail = '';
        child.stderr.on('data', chunk => { detail = (detail + chunk).slice(-3000); });
        child.once('error', reject);
        child.once('close', code => code === 0 ? resolve() : reject(new Error(detail.trim() || 'Cycles installation failed.')));
    });
}

// Cycles is offered only where it installs in one step: a verified package
// for this platform with a download address. Nobody is asked to find a ZIP
// or an executable themselves.
function oneClickOffer() {
    const offer = offerForPlatform();
    return offer && typeof offer.url === 'string' && offer.url ? offer : null;
}

async function installCycles({ dialog, window, directory, python, sourceRoot }) {
    const offer = oneClickOffer();
    if (!offer) return false;
    const buttons = ['Download and Install', 'Cancel'];
    const choice = await dialog.showMessageBox(window, {
        type: 'question', title: 'Install Cycles',
        message: 'Install the optional Cycles renderer?',
        detail: `The add-on uses about ${Math.ceil(offer.bytes / 1048576)} MB of download data. You can install it whenever you need Cycles.`,
        buttons, defaultId: 0, cancelId: buttons.length - 1, noLink: true
    });
    if (choice.response !== 0) return false;
    const temporary = await fsp.mkdtemp(path.join(os.tmpdir(), 'vase-cycles-download-'));
    try {
        const archive = path.join(temporary, 'addon.zip');
        await downloadPackage(offer, archive);
        await installVerifiedArchive(archive, directory, offer, python, sourceRoot);
    } finally {
        await fsp.rm(temporary, { recursive: true, force: true });
    }
    return true;
}
module.exports = { installCycles, offerForPlatform, oneClickOffer };

'use strict';

const fs = require('node:fs');
const path = require('node:path');

// Parse in the originating process. Electron does not preserve the exact
// Windows argv contents/order in the primary process's second-instance event.
function argumentFiles(argv, { packaged, directory = process.cwd(),
    paths = path, stat = fs.statSync } = {}) {
    const files = [];
    let positional = false;
    for (const arg of argv.slice(packaged ? 1 : 2)) {
        if (!positional && arg === '--') {
            positional = true;
            continue;
        }
        if (!arg || (!positional && arg.startsWith('-'))) continue;
        const file = paths.resolve(directory, arg);
        try {
            if (stat(file).isFile()) files.push(file);
        } catch {
            // Nonfile flags and paths that no longer exist are not documents.
        }
    }
    return files;
}

function forwardedFiles(data, argv, options = {}) {
    const paths = options.paths || path;
    if (Array.isArray(data?.vaseDocumentPaths)) {
        return data.vaseDocumentPaths.filter(file => typeof file === 'string' && paths.isAbsolute(file));
    }
    // Interoperate with a still-running copy of an older public release.
    return argumentFiles(argv, options);
}

module.exports = { argumentFiles, forwardedFiles };

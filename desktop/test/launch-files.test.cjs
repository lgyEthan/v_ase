'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { win32 } = require('node:path');
const { argumentFiles, forwardedFiles } = require('../launch-files.cjs');

const directory = 'C:\\Selected files\\α';
const first = directory + '\\first file.vase';
const second = directory + '\\-조각.extxyz';
const existing = new Set([first, second]);
const options = { packaged: true, directory, paths: win32,
    stat: file => ({ isFile: () => existing.has(file) }) };

test('Windows launch resolves relative Unicode files and handles the end-of-options marker', () => {
    const argv = ['C:\\Program Files\\v_ase\\v_ase.exe', '--smoke-test', 'first file.vase',
        'missing.vase', '--', '-조각.extxyz'];
    assert.deepEqual(argumentFiles(argv, options), [first, second]);
    assert.deepEqual(argumentFiles(['electron.exe', 'C:\\Source\\desktop', 'first file.vase'],
        { ...options, packaged: false }), [first]);
});

test('primary trusts exact forwarded absolute paths and keeps compatibility with old launches', () => {
    const data = { vaseDocumentPaths: [second, 4, 'relative.vase', first] };
    const argv = ['v_ase.exe', 'first file.vase', '--original-process-start-time=1'];
    assert.deepEqual(forwardedFiles(data, argv, options), [second, first]);
    assert.deepEqual(forwardedFiles({ vaseDocumentPaths: [] }, argv, options), []);
    assert.deepEqual(forwardedFiles(undefined, argv, options), [first]);
});

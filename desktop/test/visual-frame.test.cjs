'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../visual-frame.cjs'), 'utf8');

function waitWithClock() {
    let time = 0;
    const module = {};
    vm.runInNewContext(source, {
        module,
        Date: { now: () => time },
        setTimeout(resolve, interval) {
            time += interval;
            resolve();
        },
    });
    return module.exports;
}

test('presentation can trail selection state by several native bitmaps', async () => {
    let reads = 0;
    const bitmap = await waitWithClock()(async () => ++reads >= 3 ? 'selected' : 'old',
        value => value === 'selected', { timeout: 100, interval: 1 });
    assert.equal(bitmap, 'selected');
    assert.equal(reads, 3);
});

test('missing selection remains a failure after the bounded presentation wait', async () => {
    let reads = 0;
    const bitmap = await waitWithClock()(async () => { reads++; return 'old'; },
        value => value === 'selected', { timeout: 15, interval: 1 });
    assert.equal(bitmap, 'old');
    assert.equal(reads, 15);
});

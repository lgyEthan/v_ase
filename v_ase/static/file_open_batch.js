import { matchFiles } from './lammps.js?v=0.6.7';
import { projectProvenanceFromLoad } from './project_provenance.js?v=0.6.7';

const pause = () => new Promise(resolve => setTimeout(resolve, 100));
const nameOf = entry => entry.name || entry.file?.name || entry.handle?.name || 'Untitled';
const ordered = entries => [...entries].sort((a, b) => nameOf(a).localeCompare(nameOf(b), 'en', { numeric: true }));
const getFile = entry => entry.file || entry.getFile?.() || entry.handle?.getFile();

// Stage in new backend sessions, then publish tabs only after every file reads.
// Append commits once to the target after successful validation. Only one file's upload
// buffer is held at a time, including native file grants and large trajectories.
export async function importFileBatch(workspace, app, entries, mode, { cancelled = () => false, progress = () => {} } = {}) {
    const combine = mode === 'trajectory' || mode === 'append';
    const staged = [];
    const sourceSession = app.sessionId;
    const check = () => { if (cancelled()) throw new DOMException('Opening cancelled', 'AbortError'); };
    const create = async () => {
        const state = await workspace.request(`/api/workspace/${workspace.workspaceId}/sessions`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source_session_id: sourceSession })
        });
        const record = { state, result: null, provenance: null };
        staged.push(record);
        return record;
    };
    try {
        for (let index = 0; index < entries.length; index++) {
            check();
            const entry = entries[index];
            progress(index, entries.length, nameOf(entry));
            const record = combine && staged.length ? staged[0] : await create();
            check();
            const file = await getFile(entry);
            if (!file) throw new Error(`${nameOf(entry)} is unavailable. Choose it again.`);
            check();
            const params = new URLSearchParams({ filename: file.name, index: ':',
                volumetric_precision: app.volumetricImportPrecision() });
            if (!combine && !/\.(vase|html?)$/i.test(file.name)) params.set('runtime_mode', app.state.vizOnly ? 'view' : 'edit');
            let result;
            try {
                result = await workspace.request(`/api/file/${combine ? 'append' : 'load'}/${record.state.session_id}?${params}`, {
                    method: 'POST', headers: { 'Content-Type': file.type || 'application/octet-stream' }, body: file
                });
            } catch (error) { throw new Error(`${file.name}: ${error.message}`); }
            if (combine && result.loaded_file?.source_kind === 'volumetric') {
                throw new Error(`${file.name} contains volumetric data. Open each file in a separate tab.`);
            }
            record.result = result;
            record.state.title = record.state.title === 'Untitled' ? file.name : record.state.title;
            if (!combine) record.provenance = projectProvenanceFromLoad(result, { file, handle: entry.handle });
            check();
        }
    } catch (error) {
        // Do not abort an in-flight upload: wait for it before deleting the
        // staging sessions, so the server cannot resurrect a cancelled import.
        const cleanup = await Promise.allSettled(staged.map(record => workspace.request(
            `/api/workspace/${workspace.workspaceId}/sessions/${record.state.session_id}/close`, { method: 'POST' })));
        if (cleanup.some(result => result.status === 'rejected')) {
            throw new Error(`${error.message} Some temporary imports could not close; reopen the workspace to inspect them.`);
        }
        throw error;
    }
    if (mode === 'append') {
        const id = staged[0].state.session_id;
        const url = `/api/workspace/${workspace.workspaceId}/sessions/`;
        try {
            check();
            progress(entries.length, entries.length, 'Adding frames');
            await app.appendStructureFile({ name: `${entries.length} files` }, '', ':', null, {
                throwErrors: true,
                commitBatch: () => workspace.request(`${url}${sourceSession}/append-batch/${id}`, { method: 'POST' })
            });
            return [sourceSession];
        } finally {
            await workspace.request(`${url}${id}/close`, { method: 'POST' });
        }
    }
    const result = [];
    for (const record of staged) {
        const entry = (workspace.addDocument || workspace.addTab).call(workspace, { ...record.state, empty: false });
        entry.pendingProvenance = entry.provenance = record.provenance;
        entry.pendingUnsaved = mode === 'trajectory';
        result.push(record.state.session_id);
    }
    const discardEmptySource = !app.hasScratchContent() && workspace.tabs.size > 1;
    (workspace.activateDocument || workspace.activate).call(workspace, result[0]);
    if (discardEmptySource) {
        const root = app.workspaceChild ? window.parent : window;
        const close = () => workspace.closeDocument(sourceSession).catch(console.error);
        if (root.__vaseFileOpenQueue?.running) (root.__vaseFileOpenQueue.deferredClose ||= []).push(close);
        else root.setTimeout(close, 0);
    }
    return result;
}

function showBatchChoice(group) {
    const { app } = group;
    const doc = app.renderer.domElement.ownerDocument;
    return new Promise(resolve => {
        app.showModal(`<h2>Open files</h2>
            <p class="modal-intro">Choose where to open these files.</p>
            <fieldset class="open-file-modes">
                <legend>Open as</legend>
                ${group.pair?'<label class="open-file-mode"><input type="radio" name="open-batch-mode" value="lammps" checked><span><strong>Attach LAMMPS data</strong><small>Open the trajectory and review metadata before applying.</small></span></label>':''}
                <label class="open-file-mode"><input type="radio" name="open-batch-mode" value="tabs" ${group.pair?'':'checked'}>
                    <span><strong>Separate tabs</strong><small>One new tab per file, keeping each file’s frames. Projects restore their saved mode and appearance.</small></span></label>
                ${app.hasLoadedAtoms() ? `<label class="open-file-mode"><input type="radio" name="open-batch-mode" value="volume">
                    <span><strong>Import volumetric data</strong><small>Attach grids to this frame. Review each file in order.</small></span></label>` : ''}
                ${app.hasLoadedAtoms() && group.entries.every(entry => /\.(vase|html?)$/i.test(nameOf(entry))) ? `<label class="open-file-mode"><input type="radio" name="open-batch-mode" value="overlay">
                    <span><strong>Add as Overlay</strong><small>Place each project beside the current structure.</small></span></label>` : ''}
                <label class="open-file-mode"><input type="radio" name="open-batch-mode" value="trajectory">
                    <span><strong>One trajectory</strong><small>Combine all files’ frames in one new tab for movie playback, in the order below. Imports structures only; save as a new project.</small></span></label>
                ${app.hasLoadedAtoms() ? `<label class="open-file-mode"><input type="radio" name="open-batch-mode" value="append">
                    <span><strong>Append to current tab</strong><small>Add these frames after the last frame in this tab. Keep its display settings.</small></span></label>` : ''}
            </fieldset>
            <div class="open-batch-heading"><strong id="open-batch-count"></strong><span id="open-batch-order-hint"></span></div>
            <p id="open-batch-announcement" role="status" aria-live="polite" aria-atomic="true"></p>
            <ol id="open-batch-files" class="open-batch-files" aria-label="Files in frame order"></ol>`,
            '<button id="open-batch-cancel" class="btn">Cancel</button><button id="open-batch-confirm" class="btn primary">Open separate tabs</button>');
        const confirm = doc.getElementById('open-batch-confirm');
        const list = doc.getElementById('open-batch-files');
        const rowEntries = new WeakMap();
        const focusMoveButton = (entry, direction) => {
            const row = [...list.children].find(row => rowEntries.get(row) === entry);
            if (!row) return;
            const buttons = [...row.querySelectorAll('button')];
            const preferred = buttons[Number(direction) < 0 ? 0 : 1];
            (preferred.disabled ? buttons.find(button => !button.disabled) : preferred)?.focus();
        };
        const syncChoice = () => {
            const mode = doc.querySelector('[name="open-batch-mode"]:checked').value;
            if(mode==='lammps') {confirm.textContent='Continue';doc.getElementById('open-batch-order-hint').textContent='Matched by file contents';return;}
            if (mode === 'volume' || mode === 'overlay') {
                confirm.textContent = mode === 'overlay' ? 'Add as Overlay' : 'Import volumetric data';
                doc.getElementById('open-batch-order-hint').textContent = 'Import order · Use arrows to reorder';
                list.setAttribute('aria-label', mode === 'overlay' ? 'Projects in import order' : 'Grids in import order');
                return;
            }
            const trajectory = mode === 'trajectory' || mode === 'append';
            confirm.textContent = mode === 'append' ? 'Append frames' : trajectory ? 'Open trajectory' : `Open ${group.entries.length} tabs`;
            doc.getElementById('open-batch-order-hint').textContent = trajectory
                ? 'File order in trajectory · Use arrows to reorder'
                : 'Tab order · Use arrows to reorder';
            doc.getElementById('open-batch-files').setAttribute('aria-label', trajectory ? 'Files in trajectory order' : 'Files in tab order');
        };
        group.refresh = () => {
            if(group.pair && group.entries.length!==2) {
                doc.querySelector('[name=open-batch-mode][value=lammps]')?.closest('label')?.remove();
                doc.querySelector('[name=open-batch-mode][value=tabs]').checked=true;group.pair=null;
            }
            const overlay = doc.querySelector('[name="open-batch-mode"][value="overlay"]');
            if (overlay && !group.entries.every(entry => /\.(vase|html?)$/i.test(nameOf(entry)))) {
                if (overlay.checked) doc.querySelector('[name="open-batch-mode"]').checked = true;
                overlay.closest('label').remove();
            }
            const focused = doc.activeElement;
            const focusedEntry = rowEntries.get(focused?.closest('#open-batch-files li'));
            const focusedDirection = focused?.dataset.orderDirection;
            doc.getElementById('open-batch-count').textContent = `${group.entries.length} files`;
            list.replaceChildren();
            group.entries.forEach((entry, index) => {
                const row = doc.createElement('li');
                rowEntries.set(row, entry);
                const name = doc.createElement('span'); name.textContent = nameOf(entry); name.title = name.textContent;
                row.append(name);
                for (const [direction, label, symbol] of [[-1, 'Move up', '↑'], [1, 'Move down', '↓']]) {
                    const button = doc.createElement('button'); button.type = 'button'; button.className = 'btn';
                    button.textContent = symbol; button.title = `${label}: ${nameOf(entry)}`;
                    button.dataset.orderDirection = String(direction);
                    button.setAttribute('aria-label', button.title);
                    button.disabled = index + direction < 0 || index + direction >= group.entries.length;
                    button.onclick = () => {
                        const next = index + direction;
                        [group.entries[index], group.entries[next]] = [group.entries[next], group.entries[index]];
                        group.orderEdited = true;
                        group.refresh();
                        focusMoveButton(entry, direction);
                        doc.getElementById('open-batch-announcement').textContent = `${nameOf(entry)}, position ${next + 1} of ${group.entries.length}`;
                    };
                    row.append(button);
                }
                list.append(row);
            });
            syncChoice();
            if (focusedEntry) focusMoveButton(focusedEntry, focusedDirection);
        };
        group.refresh();
        app.modalDismiss = () => { group.mergeable = false; group.refresh = null; resolve(null); };
        doc.getElementById('open-batch-cancel').onclick = () => app.closeModal();
        doc.querySelectorAll('[name="open-batch-mode"]').forEach(input => input.onchange = syncChoice);
        confirm.onclick = () => {
            const mode = doc.querySelector('[name="open-batch-mode"]:checked').value;
            app.modalDismiss = null; group.mergeable = false; group.refresh = null; app.closeModal(); resolve(mode);
        };
    });
}

async function runGroup(group) {
    const { app } = group;
    const doc = app.renderer.domElement.ownerDocument;
    // An OS open event must not replace a pending save/discard or edit dialog.
    while (!doc.getElementById('modal-container')?.classList.contains('hidden')) await pause();
    if (group.entries.length === 1) {
        const entry = group.entries[0];
        const file = await getFile(entry);
        if (group.entries.length === 1) {
            // An additional OS event can promote an unconfirmed single-file
            // reader into the same batch chooser, even after the debounce.
            group.mergeable = app.hasLoadedAtoms() || !/\.vase$/i.test(file.name);
            group.refresh = group.mergeable ? () => app.closeModal() : null;
            await app.showOpenFileModal(file, { ...group.options, chooseDestination: true, handle: entry.handle || null,
                onCommit: () => { group.mergeable = false; group.refresh = null; } });
            group.refresh = null;
            if (group.entries.length === 1 || !group.mergeable) return;
        }
    }
    if (group.entries.length===2 && group.entries.every(e=>!e.serverPath && (e.file || e.handle?.getFile))) {
        group.pair=await matchFiles(await Promise.all(group.entries.map(getFile)));
    }
    const mode = await showBatchChoice(group);
    if(mode==='lammps') {
        return app.showOpenFileModal(group.pair.dump,{paired:group.pair.data});
    }
    if (!mode) return;
    if (mode === 'overlay') {
        for (const entry of group.entries) if (!await app.addStructureOverlay(await getFile(entry))) break;
        return;
    }
    if (mode === 'volume') {
        app.stopPlayback();
        app.openEditorRoute('isosurfaces');
        for (const entry of group.entries) {
            if (!await app.addVolumetricFile(await getFile(entry))) break;
        }
        return;
    }
    let cancelled = false;
    app.showModal('<h2>Opening files</h2><p id="open-batch-progress" role="status" aria-live="polite"></p><progress id="open-batch-progress-bar" max="1" value="0"></progress>',
        '<button id="open-batch-stop" class="btn">Cancel</button>');
    const progress = doc.getElementById('open-batch-progress');
    const bar = doc.getElementById('open-batch-progress-bar');
    const stop = doc.getElementById('open-batch-stop');
    const cancel = () => { cancelled = true; progress.textContent = 'Cancelling after the current file finishes…'; stop.disabled = true; };
    app.modalDismiss = cancel;
    stop.onclick = cancel;
    try {
        const workspace = app.workspaceChild ? window.parent.__V_ASE_WORKSPACE__ : await app.ensureDirectWorkspace();
        await importFileBatch(workspace, app, group.entries, mode, { cancelled: () => cancelled,
            progress: (index, total, name) => { if (index === total) { stop.disabled = true; app.modalDismiss = () => {}; progress.textContent = name; bar.value = total; return; } progress.textContent = `Reading ${index + 1} of ${total}: ${name}`; bar.max = total; bar.value = index; } });
    } finally { app.modalDismiss = null; app.closeModal(); }
}

export function queueFileOpen(app, input, options = {}) {
    const entries = ordered(input.map(entry => entry instanceof Blob ? { file: entry } : entry));
    if (!entries.length) return Promise.resolve();
    const root = app.workspaceChild ? window.parent : window;
    const queue = root.__vaseFileOpenQueue ||= { pending: [], active: null, running: false };
    return new Promise(resolve => {
        if (queue.active?.mergeable) {
            // Explorer may deliver late processes after the first burst. Extend
            // the unconfirmed chooser, never overwrite it or lose those files.
            const active = queue.active;
            active.entries.push(...entries);
            if (!active.orderEdited) active.entries = ordered(active.entries);
            active.resolvers.push(resolve);
            queue.active.refresh?.(); return;
        }
        const group = { app, entries, options, resolvers: [resolve], refresh: null, mergeable: true };
        queue.pending.push(group);
        if (queue.running) return;
        queue.running = true;
        void (async () => {
            try {
                while (queue.pending.length) {
                    const current = queue.active = queue.pending.shift();
                    const workspace = root.__V_ASE_WORKSPACE__;
                    const active = workspace?.tabs.get(workspace.activeSessionId);
                    current.app = active?.pane?.contentWindow?.__ASE_APP__ || current.app;
                    try { await runGroup(current); }
                    catch (error) { if (error.name !== 'AbortError') current.app.toast(`Open files failed: ${error.message}`, 'error'); }
                    finally { current.resolvers.forEach(done => done()); queue.active = null; }
                }
            } finally {
                queue.running = false;
                const closes = queue.deferredClose || []; queue.deferredClose = [];
                closes.forEach(close => root.setTimeout(close, 0));
            }
        })();
    });
}

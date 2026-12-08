import { editorIcon } from './editor_interactions.js?v=0.6.3&ui=20261111.1';
import { floatingPanelRect, installFloatingPanelHandle } from './trajectory_energy.js?v=0.6.3';
import { rdfPlotlyTrace } from './distribution_plot.js?v=0.6.3';

const empty = [];
const byId = id => document.getElementById(id);
const components = [['showAtoms', 'Atoms', 'appearance'], ['showBonds', 'Bonds', 'bonds'],
    ['showCell', 'Unit cell', 'cell-replication']];

function offsetFields() {
    return `<div class="overlay-offsets">${['X', 'Y', 'Z'].map(axis =>
        `<label>${axis} (Å)<input type="number" required step="any"></label>`).join('')}</div>`;
}

function offsetInputs(offset) {
    const inputs = [...document.querySelectorAll('#modal-content .overlay-offsets input')];
    inputs.forEach((input, i) => { input.value = offset[i]; });
    return inputs;
}

function confirmImport(app, file, staged) {
    return new Promise(resolve => {
        app.showModal(`<h2>Add as Overlay</h2><strong class="overlay-source"></strong>
            <p class="modal-intro">Place the saved structure beside this frame. Its atoms, bonds and unit cell remain independent.</p>
            ${offsetFields()}
            <div class="analysis-status" data-state="warning"><strong>Shared scene settings</strong>
            <div id="overlay-warnings"></div></div>`,
            '<button id="modal-close" class="btn">Cancel</button><button id="overlay-confirm" class="btn primary">Add as Overlay</button>');
        const count = staged.rows.length - 1;
        document.querySelector('#modal-content .overlay-source').textContent = file.name +
            (count ? ` · ${count} nested structure${count === 1 ? '' : 's'}` : '');
        const inputs = offsetInputs(app.renderer.overlayOffset(staged.rows));
        const notes = [...staged.warnings];
        if (count + app.structureOverlays().length) notes.push('Match periodic cells is unavailable with multiple guests, including hidden ones.');
        for (const note of notes) {
            const line = document.createElement('p');
            line.textContent = note;
            byId('overlay-warnings').append(line);
        }
        app.modalDismiss = () => resolve(false);
        byId('overlay-confirm').onclick = () => {
            if (!inputs.every(input => input.reportValidity())) return;
            app.modalDismiss = null;
            app.closeModal();
            resolve(inputs.map(input => input.valueAsNumber));
        };
    });
}

function inspect(app, row) {
    app.showModal(`<h2>Structure overlay</h2><strong class="overlay-source"></strong>
        <p class="modal-intro">Move this structure and its children together. Analysis uses the original coordinates.</p>
        ${offsetFields()}`,
        `<button id="overlay-remove" class="btn">Remove overlay</button>
        <button id="overlay-rdf" class="btn">Distributions</button>
        <button id="modal-close" class="btn">Cancel</button>
        <button id="overlay-position" class="btn primary">Apply position</button>`);
    document.querySelector('#modal-content .overlay-source').textContent = row.name;
    const inputs = offsetInputs(row.offset);
    byId('overlay-remove').onclick = () => {
        app.closeModal();
        app.changeOverlay({ id: row.id, remove: true });
    };
    byId('overlay-position').onclick = () => {
        if (!inputs.every(input => input.reportValidity())) return;
        app.closeModal();
        app.changeOverlay({ id: row.id, offset: inputs.map(input => input.valueAsNumber) });
    };
    byId('overlay-rdf').onclick = () => {
        app.closeModal();
        app.openEditorRoute('rdf');
        byId('rdf-structure').value = row.id;
        byId('rdf-structure').dispatchEvent(new Event('change'));
    };
}

function makePlot(app, id, title, savedLayout) {
    const host = app.renderer.container;
    const panel = document.createElement('section');
    panel.className = 'analysis-floating overlay-distribution';
    panel.innerHTML = `<header class="analysis-floating-header"><strong tabindex="0"></strong>
        <div class="analysis-floating-actions">
        <button aria-label="Reset graph view" title="Reset graph view">${editorIcon('reset')}</button>
        <button aria-label="Save data as CSV" title="Save data as CSV">${editorIcon('save-data')}</button>
        <button aria-label="Close graph" title="Close graph">${editorIcon('close')}</button></div></header>
        <div class="analysis-floating-content"><div class="analysis-plot"></div></div>
        <button class="energy-overlay-resize" aria-label="Resize graph"></button>`;
    const header = panel.querySelector('strong');
    header.textContent = title;
    header.title = title;
    const plot = panel.querySelector('.analysis-plot');
    host.append(panel);
    const count = app.overlayPlots.size;
    let layout = { x: .03 + .06 * (count % 5), y: .15 + .09 * (count % 5), width: .43, height: .39 };
    if (savedLayout && Object.keys(layout).every(k => Number.isFinite(savedLayout[k]) && savedLayout[k] >= 0 && savedLayout[k] <= 1)) {
        layout = savedLayout;
    }
    const minimum = { width: 272, height: 184 };
    const place = (next = layout) => {
        const w = host.clientWidth, h = host.clientHeight;
        if (!w || !h) return layout;
        const rect = floatingPanelRect(next, w, h, minimum.width, minimum.height);
        for (const [key, value] of Object.entries(rect)) panel.style[key] = value + 'px';
        return { x: rect.left / w, y: rect.top / h, width: rect.width / w, height: rect.height / h };
    };
    place();
    for (const [handle, resize] of [[header, false], [panel.lastElementChild, true]]) {
        installFloatingPanelHandle(handle, host, { panel, resize, minimum, current: () => place(),
            preview: place, commit: next => { layout = next; } });
    }
    for (const event of ['pointerdown','pointermove','pointerup','click','dblclick','contextmenu','wheel']) {
        panel.addEventListener(event, e => e.stopPropagation());
    }
    const observer = new ResizeObserver(entries => {
        if (entries.some(entry => entry.target === host) && !panel.hasAttribute('data-panel-dragging')) place();
        if (plot._fullLayout && plot.clientWidth && plot.clientHeight) window.Plotly.Plots.resize(plot)?.catch(() => {});
    });
    observer.observe(host);
    observer.observe(plot.parentElement);
    const close = () => {
        observer.disconnect();
        window.Plotly?.purge(plot);
        panel.remove();
        app.overlayPlots.delete(id);
    };
    const [reset, csv, dismiss] = panel.querySelectorAll('.analysis-floating-actions button');
    reset.onclick = () => window.Plotly.relayout(plot, { 'xaxis.autorange': true, 'yaxis.autorange': true });
    dismiss.onclick = () => { close(); app.renderSceneNavigatorObjects(); };
    return { panel, plot, close, csv, title, id, header, layout: () => layout };
}

export function installStructureOverlays(App) {
    Object.assign(App.prototype, {
        structureOverlays() {
            const meta = this.state.atoms?.metadata;
            return meta?.structure_overlays?.[meta.current_frame || 0] || empty;
        },

        chooseStructureOverlay() {
            const picker = document.createElement('input');
            picker.type = 'file';
            picker.accept = '.vase,.html,.htm';
            picker.multiple = true;
            picker.onchange = async () => {
                for (const file of picker.files) if (!await this.addStructureOverlay(file)) break;
            };
            picker.click();
        },

        async addStructureOverlay(file) {
            this.stopPlayback();
            const frame = this.api.currentFrameIndex();
            let staged, imported = false;
            try {
                const params = new URLSearchParams({ filename: file.name, frame_index: frame });
                staged = await this.withBusy('Reading saved structure…', () =>
                    this.api.request('/api/overlays/read/{session_id}?' + params, { method: 'POST', body: file }));
                const offset = await confirmImport(this, file, staged);
                if (!offset) return false;
                if (frame !== this.api.currentFrameIndex()) throw new Error('The current frame changed. Choose the project again.');
                imported = await this.changeOverlay({ token: staged.token, offset });
                return imported;
            } catch (error) { this.toast(error.message, 'error'); return false; }
            finally {
                if (staged && !imported) {
                    await this.api.jsonPost('/api/overlays/discard/{session_id}', { token: staged.token }).catch(() => {});
                }
            }
        },

        async changeOverlay(patch) {
            this.stopPlayback();
            const frame = this.api.currentFrameIndex();
            const run = async () => {
                if (frame !== this.api.currentFrameIndex()) throw new Error('The current frame changed.');
                const result = await this.api.jsonPost('/api/overlays/change/{session_id}', this.api.framePayload(patch));
                const meta = this.state.atoms.metadata;
                (meta.structure_overlays ||= {})[frame] = result.rows;
                this.adoptScientificContentIdentity(result);
                this.renderSceneNavigatorObjects();
                if (patch.token) {
                    this.renderer.fitCameraToStructure();
                    if (this.state.exportPreviewFollowViewport) this.captureRenderAreaCamera();
                }
                return true;
            };
            this.overlayMutation = (this.overlayMutation || Promise.resolve()).then(run).catch(error => {
                this.toast(error.message, 'error');
                const root = byId('objects-list');
                if (root) delete root.dataset.signature;
                this.renderSceneNavigatorObjects();
                return false;
            });
            return this.overlayMutation;
        },

        addOverlayEntries(entries) {
            const rows = this.structureOverlays();
            if (this.hasLoadedAtoms()) entries.push({ id: 'add-overlay', label: 'Add as Overlay…',
                group: 'overlays', icon: 'add-atoms', activate: () => this.chooseStructureOverlay() });
            if (this.lastStructureRows !== rows) {
                this.lastStructureRows = rows;
                this.renderer.setStructureOverlays(rows);
                this.syncStructureChoices(rows);
            }
            for (const row of rows) {
                const id = 'structure:' + row.id;
                const entry = { group: 'overlays', activate: () => inspect(this, row) };
                const visibility = part => visible => this.changeOverlay({ id: row.id, part, visible });
                entries.push({ ...entry, id, label: row.name, collection: true, icon: 'appearance',
                    parent: row.parent ? 'structure:' + row.parent : null,
                    checked: () => row.visible !== false, setVisibility: visibility('visible') });
                for (const [part, label, icon] of components) {
                    entries.push({ ...entry, id: id + ':' + part, parent: id, label, icon,
                        checked: () => row.display[part] !== false, setVisibility: visibility(part) });
                }
            }
            for (const [id, graph] of this.overlayPlots || []) {
                entries.push({ id: 'overlay-rdf:' + id, label: graph.title, group: 'overlays',
                    icon: 'rdf', route: 'rdf', checked: () => true, setVisibility: () => graph.close(),
                    activate: () => { byId('rdf-structure').value = id; byId('rdf-structure').onchange(); } });
            }
        },

        syncStructureChoices(rows) {
            const select = byId('rdf-structure');
            const previous = select.value;
            const names = new Map();
            select.replaceChildren(new Option('Host structure', ''));
            for (const row of rows) {
                const n = 1 + (names.get(row.name) || 0);
                names.set(row.name, n);
                select.add(new Option(row.name + (n > 1 ? ' · ' + n : ''), row.id));
            }
            select.value = rows.some(row => row.id === previous) ? previous : '';
            select.parentElement.hidden = !rows.length;
            select.onchange = () => {
                const mode = byId('rdf-pair-mode');
                mode.querySelector('[value="selected"]').disabled = Boolean(select.value);
                if (!select.value) return this.syncRdfControls();
                const saved = this.overlayPlots?.get(select.value)?.options;
                byId('rdf-cutoff').value = saved?.cutoff ?? '';
                byId('rdf-bins').value = saved?.bins ?? 200;
                byId('rdf-use-pbc').checked = saved?.use_pbc ?? true;
                mode.value = saved?.pair_mode || 'active';
            };
            if (select.value !== previous) select.onchange();
            for (const [id, graph] of this.overlayPlots || []) {
                if (!rows.some(row => row.id === id)) graph.close();
            }
            const blocked = rows.length > 1;
            const guide = byId('chk-commensurate-guide');
            const mode = byId('commensurate-mode');
            const guestKey = rows.map(row => row.id).join('/');
            const changed = this.overlayGuestKey !== undefined && guestKey !== this.overlayGuestKey;
            this.overlayGuestKey = guestKey;
            if ((blocked || changed) && (guide.checked || this.state.display.commensurateGuide)) {
                this.state.display.commensurateGuide = guide.checked = false;
                this.clearCommensurateRotation({ clearSearch: true });
                this.clearCommensurateSupercellProposal();
            }
            guide.disabled = blocked;
            byId('overlay-match-note').hidden = !rows.length;
            byId('overlay-match-note').textContent = blocked
                ? 'Match periodic cells requires one guest. Remove extra overlays, including hidden ones.'
                : rows.length ? 'Guest · ' + rows[0].name : '';
            mode.disabled = Boolean(rows.length);
            if (rows.length) mode.value = 'host-guest';
            else mode.value = this.state.display.commensurateMode;
            for (const id of ['btn-load-commensurate-guest','btn-remove-commensurate-guest']) {
                byId(id).hidden = Boolean(rows.length);
            }
            this.syncCommensurateWorkspaceControls();
        },

        async restoreOverlayGraphs(saved) {
            if (!saved) return;
            for (const row of this.structureOverlays()) {
                const graph = saved[row.id];
                if (!graph?.options) continue;
                try { await this.calculateOverlayRdf(row.id, graph); }
                catch (error) { this.toast(row.name + ' · ' + error.message, 'error'); }
            }
        },

        async calculateOverlayRdf(id, saved = null) {
            const rows = this.structureOverlays();
            const row = rows.find(item => item.id === id);
            if (!row) throw new Error('Choose a structure on this frame.');
            const layer = this.renderer.structureLayers.get(id);
            const options = {
                overlay_id: id, frame_index: this.api.currentFrameIndex(), active_pairs: [],
                cutoff: saved ? saved.options.cutoff : byId('rdf-cutoff').value ? Number(byId('rdf-cutoff').value) : null,
                bins: Math.min(5000, Math.max(8, parseInt(saved?.options.bins ?? byId('rdf-bins').value, 10) || 200)),
                pair_mode: saved?.options.pair_mode ?? byId('rdf-pair-mode').value,
                use_pbc: saved?.options.use_pbc ?? byId('rdf-use-pbc').checked
            };
            if (options.pair_mode === 'active') {
                const pairs = row.display.bondMode === 'manual' ? row.display.manualBondPairs || [] :
                    layer.builtBonds ? layer.bondPairs : layer.inferCurrentBondTopology().pairs;
                const labels = row.atoms.symbols;
                const unique = new Map();
                for (const [i,j] of pairs) {
                    if (labels[i] && labels[j]) unique.set(this.labelPairKey(labels[i], labels[j]), [labels[i],labels[j]]);
                }
                options.active_pairs = [...unique.values()];
            }
            const name = [...byId('rdf-structure').options].find(o => o.value === id)?.text || row.name;
            const [result, Plotly] = await Promise.all([this.api.fetchRdf(options), this.ensurePlotly()]);
            if (this.structureOverlays() !== rows) return;
            if (!this.overlayPlots) {
                this.overlayPlots = new Map();
                this.cleanupCallbacks.push(() => this.overlayPlots.forEach(graph => graph.close()));
            }
            const title = name + ' · ' + result.title;
            const graph = this.overlayPlots.get(id) || makePlot(this, id, title, saved?.layout);
            graph.header.textContent = graph.header.title = graph.title = title;
            graph.options = options;
            graph.result = result;
            this.overlayPlots.set(id, graph);
            graph.csv.onclick = async () => {
                try {
                    const blob = await this.api.exportRdfCsv(options);
                    await this.savePreparedBlob(blob, row.name + '-distribution.csv', 'text/csv');
                } catch (error) { this.toast(error.message, 'error'); }
            };
            const traces = this.rdfSeriesStyles(result).map(series => rdfPlotlyTrace(series, result.radius,
                series.key === 'total' ? result.total : result.partial[series.key]));
            const theme = this.plotTheme();
            await Plotly.react(graph.plot, traces, {
                margin: { l: 55, r: 15, t: 14, b: 45 }, paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)', font: { color: theme.text, size: 11 },
                legend: { orientation: 'h', y: 1.02 }, xaxis: { title: { text: 'r / Å' }, gridcolor: theme.line },
                yaxis: { title: { text: result.y_label || 'g(r)' }, gridcolor: theme.line },
            }, { responsive: true, displaylogo: false, scrollZoom: true });
            if (!saved) this.setRdfReadyStatus(result);
            this.renderSceneNavigatorObjects();
        }
    });
}

import { MsdInspector } from './msd.js?v=0.6.9';
import { energyCaptureScale, energyCsv, energyPalette, energyPanelRect, energyPlot, normalizeEnergyOverlay,
    paintEnergyPanel, TrajectoryEnergyOverlay } from './trajectory_energy.js?v=0.6.9';
import { graphCapturePlacement } from './graph_export.js?v=0.6.9';
import { GraphSettingsInspector, installGraphActivation } from './graph_settings_ui.js?v=0.6.9';
import { editorIcon } from './editor_interactions.js?v=0.6.9&ui=20261211.1';

const energyPath = '/api/trajectory/energy/{session_id}';
const controlStyleFields = {
    'energy-reference': 'reference', 'energy-cursor': 'cursor', 'energy-tangent-scale': 'tangentScale',
};
const controlNebFields = {
    'energy-neb-fit': 'fit', 'energy-neb-tangents': 'tangents', 'energy-neb-images': 'images', 'energy-neb-mic': 'mic'
};
const nebImages = neb => neb?.fit || neb?.tangents ? neb.images ?? 0 : null;
const backdrop = app => app.state.display.viewportBackground === 'dark' ? '#30373a' : '#ffffff';

function canvasBlob(canvas) {
    return new Promise((resolve, reject) => canvas.toBlob(blob => {
        if (blob) resolve(blob);
        else reject(new Error('Could not encode the energy graph as PNG.'));
    }, 'image/png'));
}

// Paint frame provenance and playback progress on the same axis as the native thumb.
// The range input owns keyboard, focus, scrub and the playhead. Draw the
// two rails in their actual CSS pixel coordinates, including the thumb inset.
function paintRail(slider, count, generated, isRelax, origin) {
    const canvas = slider.nextElementSibling;
    canvas.hidden = count < 2;
    if (canvas.hidden) return;
    const width = slider.clientWidth;
    if (width < 16) return;
    const dpr = window.devicePixelRatio || 1;
    const current = Number(slider.value);
    const palette = getComputedStyle(slider);
    const accent = isRelax ? '#e78728' : palette.getPropertyValue('--ui-accent').trim() || '#477de6';
    const track = palette.getPropertyValue('--ui-track').trim() || '#bfc9d9';
    const key = [width,dpr,count,current,origin,accent,track,generated?.join(',')].join('/');
    if (canvas.dataset.signature === key) return;
    canvas.dataset.signature = key;
    canvas.width = Math.round(dpr*width);
    canvas.height = Math.round(dpr*20);
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr,dpr);
    const inserted = new Set(generated);
    const dx = (width-14)/(count-1);
    const x = i => 7+i*dx;
    const dot = (i,r,color) => {
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x(i),10,r,0,2*Math.PI);
        ctx.fill();
    };
    const line = (a,b,color) => {
        ctx.fillStyle=color;
        ctx.fillRect(x(a),8.5,x(b)-x(a),3);
    };
    line(0,current,accent);
    line(current,count-1,isRelax ? '#ebb57c' : track);
    const teal = '#007967', mint = '#71bfb3';
    for (const i of inserted) {
        const a = Math.max(i-1,0), b = Math.min(i+1,count-1);
        if (a < current) line(a,Math.min(b,current),teal);
        if (b > current) line(Math.max(current,a),b,mint);
    }
    // When frames outnumber pixels, keep the track readable and scrubbable.
    const stride = Math.max(1,Math.ceil(4/dx));
    for (let i=0; i<count; i+=stride) {
        if (inserted.has(i)) {
            // A dark rim and a light center stay distinct on either side of the thumb.
            const r = Math.min(5.5, Math.max(1.7, dx * stride * .43));
            dot(i, r, '#004f48');
            dot(i, r * .72, '#defff9');
            if (r >= 3.5) dot(i, r * .43, '#009883');
        }
        else dot(i,Math.min(4.5,Math.max(1.4,dx*.38)),i<=current ? accent : isRelax ? '#e6ab69' : '#879cb7');
    }
    if ((count-1)%stride) dot(count-1,3.5,isRelax ? '#e6ab69' : '#879cb7');
    if (origin != null) dot(origin,5.5,'#ed8a29');
    slider.dataset.timeline = isRelax ? 'relax' : 'loaded';
    slider.title = isRelax ? 'Relaxation started at source frame ' + (origin == null ? slider.dataset.origin : origin+1)
        : 'Source frames · Right-click a point to copy that frame to a new tab'
            + (inserted.size ? ' · Teal rings mark interpolated frames' : '');
    slider.setAttribute('aria-valuetext', (current+1)+' of '+count+
        (isRelax ? ', relaxation' : inserted.has(current) ? ', interpolated' : ', source'));
}

function drawTimelines(app) {
    const panel = document.getElementById('trajectory-panel');
    if (!panel || panel.classList.contains('hidden')) return;
    const sourceFirst = app.primaryTimelineSource()==='loaded';
    const primary = document.getElementById('frame-slider');
    const secondary = document.getElementById('secondary-frame-slider');
    const [source,relax] = sourceFirst ? [primary,secondary] : [secondary,primary];
    const paired = !!app.secondaryTimelineSource();
    const origin = paired ? app.state.relaxTrajectory.sourceFrame : null;
    const branch = document.getElementById('timeline-branch');
    branch.toggleAttribute('hidden', !paired);
    if (sourceFirst || paired) paintRail(source,app.loadedFrameCount(),app.state.atoms?.metadata?.interpolated_frames,false,origin);
    if (!sourceFirst || paired) {
        relax.dataset.origin = String((app.state.relaxTrajectory?.sourceFrame || 0)+1);
        paintRail(relax,app.relaxFrameCount(),null,true,null);
    }
    if (!paired) return;
    const a = source.getBoundingClientRect(), b = relax.getBoundingClientRect(), r = panel.getBoundingClientRect();
    const x = a.left-r.left+7+(a.width-14)*origin/(app.loadedFrameCount()-1);
    const y = a.top-r.top+a.height/2, end = b.top-r.top+b.height/2;
    const x2 = b.left-r.left+7;
    const mid = (y+end)/2;
    branch.setAttribute('width',r.width);
    branch.setAttribute('height',r.height);
    branch.querySelector('path').setAttribute('d', 'M'+x+' '+y+' V'+mid+' H'+x2+' V'+end);
    branch.querySelector('title').textContent = 'Relaxation of source frame '+(origin+1);
}

export function installTrajectoryTools(App) {
    Object.assign(App.prototype, {
        setupTrajectoryTools() {
            this.msdInspector = new MsdInspector(this);
            this.cleanupCallbacks.push(() => this.msdInspector.destroy());
            const redraw = () => drawTimelines(this);
            this.timelineResize = new ResizeObserver(redraw);
            for (const rail of document.querySelectorAll('.frame-rail input')) {
                this.timelineResize.observe(rail);
                rail.addEventListener('input',redraw);
            }
            document.getElementById('btn-match-trajectory').onclick = () => this.executeEditorCommand('match-trajectory');
            document.getElementById('btn-interpolate-trajectory-frames').onclick = () => this.editTrajectoryRange(true);
            this.graphSettings = new GraphSettingsInspector(this);
            if (this.editorRoute === 'rdf' || this.editorRoute === 'trajectory-energy') {
                this.graphSettings.show(this.editorRoute === 'rdf' ? 'rdf' : 'energy');
            }
            for (const [group, fields] of [['style', controlStyleFields], ['neb', controlNebFields]]) {
                for (const [id, key] of Object.entries(fields)) {
                    const control = document.getElementById(id);
                    const event = control.type === 'color' || control.type === 'number' && group === 'style' ? 'input' : 'change';
                    control.addEventListener(event, () => {
                        if (control.type === 'number' && control.value && !control.validity.valid) return;
                        const value = control.type === 'checkbox' ? control.checked
                            : control.type === 'number' ? (Number.isFinite(control.valueAsNumber) ? control.valueAsNumber : null)
                                : control.value;
                        if (group === 'style' && value === null) return;
                        const settings = this.energyOverlaySettings();
                        this.setEnergyOverlay({ ...settings, [group]: { ...settings[group], [key]: value } });
                    });
                }
            }
        },

        energyOverlaySettings() {
            return normalizeEnergyOverlay(this.state.display.energyOverlay, this.personalEnergyBackground);
        },

        setEnergyOverlay(value) {
            this.state.display.energyOverlay = normalizeEnergyOverlay(value, this.personalEnergyBackground);
            this.syncTrajectoryTools();
            this.syncEnergyInspector();
            this.scheduleVisualHistoryCommit('trajectory-energy');
        },

        async seekEnergyFrame(index) {
            await this.stopPlayback();
            if (this.primaryTimelineSource() !== 'loaded') await this.setTimelineSource('loaded');
            this.queueFrameLoad(index, 'loaded');
        },

        energyForStatus(meta) {
            const request = this.trajectoryEnergyRequest;
            if (this.state.displayedTimelineSource === 'relax'
                || !request?.data || request.key !== meta.scientific_content_identity) {
                return this.hasCurrentFrameResults(meta) ? meta.energy : null;
            }
            return request.data.relativeOnly ? null : request.data.values[meta.current_frame || 0];
        },

        hasCurrentFrameResults(meta) {
            // Position-only seeks keep the previous structure's scalar results in memory.
            // Interpolation inserts geometry only. Never carry a neighbour's results over.
            return (this.state.cachedResultFrame ?? 0) === (meta.current_frame ?? 0);
        },

        syncTrajectoryEnergyStatus() {
            if (this.state.isRelaxing) return; // Live per-step results arrive with positions.
            const meta = this.state.atoms?.metadata || {};
            const energy = this.energyForStatus(meta);
            const force = this.hasCurrentFrameResults(meta) ? this.state.cachedFmax : null;
            const fmax = document.getElementById('val-fmax');
            const text = Number.isFinite(force) ? force.toFixed(4) : '-';
            if (fmax && fmax.textContent !== text) fmax.textContent = text;
            const status = document.getElementById('val-energy');
            const value = Number.isFinite(energy) ? energy.toFixed(4) : '-';
            if (status && status.textContent !== value) status.textContent = value;
        },

        availableTrajectoryOverlays() {
            if (this.loadedFrameCount() < 2) return {};
            const key = this.energySeriesIdentity();
            if (this.trajectoryOverlayRequest?.key !== key) {
                const request = { key };
                this.trajectoryOverlayRequest = request;
                this.api.request('/api/trajectory/overlay-availability/{session_id}').then(data => {
                    if (this.trajectoryOverlayRequest !== request || this.disposed) return;
                    request.data = data;
                    this.renderSceneNavigatorObjects();
                }).catch(error => console.warn('Could not check saved trajectory overlays.', error.message));
            }
            return this.trajectoryOverlayRequest.data || {};
        },

        energySeriesIdentity() {
            const meta = this.state.atoms?.metadata || {};
            return meta.scientific_content_identity || `${this.structureGeneration}:${this.loadedFrameCount()}`;
        },

        energySeriesRequest(images = null, mic = true) {
            const identity = this.energySeriesIdentity();
            const field = images === null ? 'trajectoryEnergyRequest' : 'trajectoryNebRequest';
            const key = images === null ? identity : `${identity}:${images}:${mic}`;
            if (this[field]?.key === key) return this[field];
            const request = { key };
            this[field] = request;
            const path = images === null ? energyPath : `${energyPath}?neb_images=${images}&neb_mic=${mic}`;
            request.promise = this.api.request(path).then(data => {
                request.data = data;
            }).catch(error => {
                request.error = error;
            }).finally(() => {
                if (this[field] === request && !this.disposed) this.syncTrajectoryTools();
            });
            return request;
        },

        async energyDataFor(settings) {
            const images = nebImages(settings.neb);
            const basic = this.energySeriesRequest();
            if (images === null) {
                await basic.promise;
                if (basic.error) throw basic.error;
                return basic.data;
            }
            const fitting = this.energySeriesRequest(images, settings.neb.mic);
            await Promise.all([basic.promise, fitting.promise]);
            if (fitting.data) return fitting.data;
            if (basic.error) throw basic.error;
            return basic.data;
        },

        syncTrajectoryTools() {
            this.msdInspector?.sync();
            const meta = this.state.atoms?.metadata || {};
            const count = meta.frame_count || 1;
            const match = document.getElementById('btn-match-trajectory');
            match.hidden = count <= 1;
            const unavailable = this.trajectoryMatchingUnavailableReason();
            match.disabled = Boolean(unavailable);
            match.title = unavailable || 'Match atom indices to the first source frame.';
            const remove = document.getElementById('btn-delete-trajectory-frame');
            const deletionReason = this.trajectoryFrameDeletionReason();
            remove.hidden = count < 2;
            remove.disabled = Boolean(deletionReason && !this.state.vizOnly);
            remove.title = deletionReason || 'Delete frames…';
            const interpolate = document.getElementById('btn-interpolate-trajectory-frames');
            interpolate.hidden = remove.hidden;
            interpolate.disabled = remove.disabled;
            interpolate.title = deletionReason ? deletionReason.replace('delete a frame','interpolate frames')
                .replace('deleting a frame','interpolating frames') : 'Interpolate frames…';
            const source = this.primaryTimelineSource() === 'loaded';
            drawTimelines(this);
            document.getElementById('frame-label').toggleAttribute('data-interpolated',
                source && !!meta.interpolated_frames?.includes(this.timelineFrameIndex()));

            const settings = this.state.display.energyOverlay;
            this.syncTrajectoryEnergyStatus();
            const inspectorOpen = this.editorRoute === 'trajectory-energy';
            if (count < 2) this.syncEnergyNebStatus(null, count, settings.neb);
            if (count > 1 && (settings?.visible === true || inspectorOpen)) {
                const raw = this.energySeriesRequest();
                const images = nebImages(settings.neb);
                const fitting = images === null ? null : this.energySeriesRequest(images, settings.neb.mic);
                this.syncEnergyNebStatus(fitting, count, settings.neb);
                this.refreshEnergyOverlay(settings, raw, fitting);
            }
            if (count <= 1 || settings?.visible !== true) {
                if (this.trajectoryEnergyOverlay) this.trajectoryEnergyOverlay.root.hidden = true;
            }
        },

        refreshEnergyOverlay(settings, raw, fitting) {
            if (!settings.visible) return;
            if (raw.data && !raw.data.values.some(Number.isFinite) && !fitting?.data?.neb) {
                if (this.trajectoryEnergyOverlay) this.trajectoryEnergyOverlay.root.hidden = true;
                return;
            }
            if (!this.trajectoryEnergyOverlay) {
                this.trajectoryEnergyOverlay = new TrajectoryEnergyOverlay(this.renderer.container, {
                    seek: index => this.seekEnergyFrame(index).catch(error => this.toast(error.message, 'error')),
                    onLayout: layout => this.setEnergyOverlay({ ...this.energyOverlaySettings(), layout }),
                    backdrop: () => backdrop(this),
                });
                const graph = this.trajectoryEnergyOverlay;
                const open = () => this.openEditorRoute('trajectory-energy');
                const settingsButton = document.createElement('button');
                settingsButton.type = 'button';
                settingsButton.id = 'btn-energy-graph-settings';
                settingsButton.title = 'Graph settings';
                settingsButton.setAttribute('aria-label', settingsButton.title);
                settingsButton.innerHTML = editorIcon('properties');
                settingsButton.onpointerdown = event => event.stopPropagation();
                settingsButton.onclick = () => this.openEditorRoute('trajectory-energy', { focus: '#graph-series' });
                graph.header.append(settingsButton);
                graph.header.title = 'Click for graph settings. Drag or use arrow keys to move.';
                installGraphActivation(graph.header, open, true);
                installGraphActivation(graph.canvas, open);
                this.cleanupCallbacks.push(() => this.trajectoryEnergyOverlay.destroy());
            }
            const graph = this.trajectoryEnergyOverlay;
            if (graph.root.hidden || this.appliedGraphSettings !== settings) {
                graph.setSettings(settings);
                this.appliedGraphSettings = settings;
            }
            const data = fitting?.data || raw.data;
            const message = data ? '' : raw.error?.message || 'Reading saved energies…';
            if (graph.data !== data || graph.message !== message) graph.setData(data, message);
            graph.updateFrame(this.timelineFrameIndex('loaded'));
        },

        syncEnergyInspector({ open = false, force = false } = {}) {
            const {style, neb} = this.energyOverlaySettings();
            this.graphSettings?.sync('energy', force);
            for (const [fields, values] of [[controlStyleFields, style], [controlNebFields, neb]]) {
                for (const [id, key] of Object.entries(fields)) {
                    const input = document.getElementById(id);
                    if (!force && document.activeElement === input) continue;
                    if (input.type === 'checkbox') input.checked = values[key];
                    else input.value = values[key] ?? '';
                }
            }
            document.getElementById('energy-tangent-properties').hidden = !neb.tangents;
            document.getElementById('energy-neb-images').max = this.loadedFrameCount();
            if (open) {
                document.getElementById('energy-neb-settings').open = neb.fit || neb.tangents;
                this.syncTrajectoryTools();
            }

        },

        syncEnergyNebStatus(request, count, neb) {
            const status = document.getElementById('energy-neb-status');
            const enabled = neb?.fit || neb?.tangents;
            const error = request?.data?.nebError || request?.error?.message;
            const band = request?.data?.neb;
            const message = count < 2 ? 'Load a trajectory to fit an NEB band.' : error
                || (band ? `ASE fit · frames ${band.start + 1}–${band.start + band.path.length} · Stored energies and forces, without reapplying constraints.` : 'Reading and fitting saved forces…');
            status.hidden = !enabled;
            status.dataset.error = String(Boolean(error));
            if (enabled && status.textContent !== message) status.textContent = message;
        },

        async exportEnergyGraph(format) {
            const settings = this.energyOverlaySettings();
            const stem = this.workspaceDocumentTitle().replace(/\.[^.]+$/, '').replace(/[\\/:*?"<>|]/g, '_');
            const mime = format === 'csv' ? 'text/csv' : 'image/png';
            try {
                const saved = await this.saveBlobFromAction(async () => {
                    const data = await this.energyDataFor(settings);
                    if (!energyPlot(data, settings)) throw new Error('No saved trajectory energies to export.');
                    if (format === 'csv') return new Blob([energyCsv(data, settings)], { type: mime });
                    const { clientWidth, clientHeight } = this.renderer.container;
                    const panel = energyPanelRect(settings.layout, clientWidth, clientHeight);
                    const width = Math.max(200, Math.round(panel.width));
                    const height = Math.max(116, Math.round(panel.height));
                    const canvas = document.createElement('canvas');
                    canvas.width = width * 2;
                    canvas.height = height * 2;
                    paintEnergyPanel(canvas.getContext('2d'), {left: 0, top: 0, width: canvas.width, height: canvas.height},
                        data, settings, this.timelineFrameIndex('loaded'), energyPalette(settings.style, this.renderer.container, backdrop(this)), 2);
                    return await canvasBlob(canvas);
                }, `${stem || 'v_ase'}-energy.${format}`, mime, 'Preparing energy graph…');
                if (saved) this.toast(format === 'csv' ? 'Energy data exported.' : 'Energy graph exported.', 'success');
            } catch (error) { this.toast(error.message, 'error'); }
        },

        async captureHtmlEnergyGraph(contract) {
            if (!contract.options.includeGraph || this.loadedFrameCount() < 2) return null;
            const settings = this.energyOverlaySettings();
            const frame = this.timelineFrameIndex('loaded');
            const renderer = this.renderer;
            const { clientWidth: width, clientHeight: height } = renderer.container;
            if (!width || !height) return null;
            const panel = energyPanelRect(settings.layout, width, height);
            const placement = graphCapturePlacement(renderer, contract, panel);
            if (!placement) return null;
            const capture = {
                ...placement,
                palette: energyPalette(settings.style, renderer.container, contract.options.backgroundColor)
            };
            let data;
            try { data = await this.energyDataFor(settings); }
            catch { return null; }
            return energyPlot(data, settings) ? { capture, settings, data, frame } : null;
        },

        async compositeHtmlEnergyGraph(blob, width, height, graph) {
            const canvas = document.createElement('canvas');
            canvas.width = width;
            canvas.height = height;
            const context = canvas.getContext('2d');
            const bitmap = await createImageBitmap(blob);
            try { context.drawImage(bitmap, 0, 0, width, height); }
            finally { bitmap.close(); }
            const { capture, settings, data, frame } = graph;
            const rect = energyPanelRect(capture.layout, width, height, true);
            paintEnergyPanel(context, rect, data, settings, frame, capture.palette, energyCaptureScale(capture, width, height));
            return await canvasBlob(canvas);
        },

        trajectoryMatchingUnavailableReason() {
            const meta = this.state.atoms?.metadata;
            if (this.loadedFrameCount() < 2) return 'Load at least two source frames to match atom indices.';
            if (this.state.vizOnly) return 'Switch to Edit structure to match atom indices.';
            if (this.state.isRelaxing || meta?.relaxation?.active) return 'Finish the relaxation before matching atom indices.';
            if (!meta?.config?.trajectory_match_compatible) return 'All source frames must have the same element counts.';
            return '';
        },

        showTrajectoryMatching() {
            const unavailable = this.trajectoryMatchingUnavailableReason();
            if (unavailable) {
                this.toast(unavailable, 'warning');
                return;
            }
            this.showModal(`<h2>Match atom indices</h2>
                <p class="modal-intro">Reorder the loaded source frames against frame 1. Each element is matched separately. With SOAP + translation, the whole frame moves. Undo restores the previous coordinates and atom order.</p>
                <fieldset class="open-file-modes">
                    <legend>Matching method</legend>
                    <label class="open-file-mode"><input type="radio" name="trajectory-match" value="mic" checked>
                        <span><strong>Minimum image</strong><small>Match current positions across periodic boundaries.</small></span></label>
                    <label class="open-file-mode"><input type="radio" name="trajectory-match" value="cartesian">
                        <span><strong>Cartesian distance</strong><small>Match the coordinates as stored.</small></span></label>
                    <label class="open-file-mode"><input type="radio" name="trajectory-match" value="soap-translation">
                        <span><strong>SOAP + translation</strong><small>Translate each frame using SOAP environments and minimum-image distances. Stored results are cleared for moved frames.</small></span></label>
                </fieldset>`,
            '<button id="modal-close" class="btn">Cancel</button><button id="trajectory-match-apply" class="btn primary">Match indices</button>');
            document.getElementById('trajectory-match-apply').onclick = async () => {
                const mode = document.querySelector('[name="trajectory-match"]:checked').value;
                this.closeModal();
                try {
                    await this.stopPlayback();
                    if (this.primaryTimelineSource() !== 'loaded') await this.setTimelineSource('loaded');
                    await this.settleScientificMutations();
                    const data = await this.withBusy('Matching atom indices…',
                        () => this.api.jsonPost('/api/trajectory/match/{session_id}', { mode }));
                    this.setAtomsData(data, { clearSelection: true });
                    this.toast(`Matched ${data.metadata.frame_count} frames to frame 1.`, 'success');
                } catch (error) { this.toast(error.message, 'error'); }
            };
        },

        trajectoryFrameDeletionReason() {
            if (this.loadedFrameCount() < 2) return 'Open a trajectory with at least two source frames.';
            if (this.primaryTimelineSource() !== 'loaded') return 'Select Source frames to delete a frame.';
            if (this.state.atoms?.metadata?.relaxation?.active || !this.state.vizOnly && !this.canEditAtoms()) {
                return 'Finish the active editing operation before deleting a frame.';
            }
            if (this.state.vizOnly) return 'Switch to Edit structure to delete a frame.';
            return '';
        },

        deleteCurrentTrajectoryFrame() { return this.editTrajectoryRange(false); },

        async commitTrajectoryRange(add, payload) {
            const retainedLabels = this.uniqueAtomLabels();
            const route = add ? '/api/trajectory/interpolate/{session_id}' : '/api/trajectory/delete-frame/{session_id}';
            const data = await this.withBusy(add ? 'Interpolating frames…' : 'Deleting frames…',
                () => this.api.jsonPost(route, payload));
            this.state.display.retainedLabels = retainedLabels;
            this.clearViewIdentityOverrides();
            this.state.timelineSource = 'loaded';
            this.state.displayedTimelineSource = 'loaded';
            this.setAtomsData(data, { preserveDisplay: false });
        },

        async editTrajectoryRange(add) {
            const reason = this.trajectoryFrameDeletionReason();
            if (reason) return this.toast(add ? document.getElementById('btn-interpolate-trajectory-frames').title : reason, 'info');
            try {
                await this.stopPlayback();
                await this.frameCommitTask;
                await this.settleScientificMutations();
                const index = this.currentTrajectoryFrame();
                const count = this.loadedFrameCount();
                const first = add ? Math.min(index+1,count-1) : index+1;
                const confirmed = this.showConfirmModal({
                    title: add ? 'Interpolate frames' : 'Delete frames',
                    intro: add ? 'Linear interpolation follows atom indices between each consecutive pair. If the order differs, cancel and right-click the source timeline and choose Match trajectory atom indices.'
                        : 'Choose the first and last source frames to remove, inclusive. Undo restores their data.',
                    confirmText: add ? 'Interpolate' : 'Delete frames', cancelText:'Cancel', danger:!add,
                });
                const form = document.createElement('div');
                form.className = 'frame-edit-fields';
                form.innerHTML = `<label>From frame<input id="frame-range-start" type="number" required min="1" max="${count}" value="${first}"></label>
                    <label>Through frame<input id="frame-range-end" type="number" required min="1" max="${count}" value="${first+Number(add)}"></label>
                    ${add ? `<label>Images per pair (incl. ends)<input id="frame-images" type="number" required min="3" max="10002" value="5"></label>
                    <label>Constraints<select id="frame-constraints"><option value="auto">Check for conflicts</option><option value="yes">Apply</option><option value="no">Ignore</option></select></label>
                    <label class="frame-mic"><input id="frame-mic" type="checkbox"> Minimum image (MIC) on periodic axes</label>` : ''}
                    <output aria-live="polite"></output>`;
                document.querySelector('#modal-container .modal-intro').after(form);
                const action = document.getElementById('modal-confirm-action');
                let payload;
                form.oninput = () => {
                    const [a,b,n] = [...form.querySelectorAll('[type=number]')].map(el=>el.validity.valid ? el.valueAsNumber : NaN);
                    const change = add ? (b-a)*(n-2) : -(b-a+1);
                    const ok = Number.isInteger(change) && (add ? change>0 && change<=10000 : change<0 && count+change>0);
                    action.disabled = !ok;
                    form.querySelector('output').textContent = ok ?
                        `${count} → ${count+change} frames · ${Math.abs(change)} ${add?'inserted':'removed'}` :
                        add ? 'Select at least two ordered frames and insert 1 to 10,000 images.' : 'Choose a valid range and keep at least one frame.';
                    payload = {start:a-1,end:b-1,frame_index:index,frame_count:count};
                    if (add) Object.assign(payload,{images:n,mic:form.querySelector('#frame-mic').checked,
                        apply_constraint:({auto:null,yes:true,no:false})[form.querySelector('select').value]});
                };
                form.oninput();
                if (!await confirmed || action.disabled) return;
                await this.commitTrajectoryRange(add, payload);
                this.toast(`${add?'Interpolated':'Deleted'} frames ${payload.start+1}–${payload.end+1}.`, 'success');
            } catch (error) { this.toast(error.message, 'error'); }
        },

        async duplicateTrajectoryFrame(placement = 'next') {
            if (!this.canEditAtoms() || !this.hasLoadedAtoms()) {
                this.toast('Switch to Edit structure and load or build a structure first.', 'warning');
                return;
            }
            try {
                await this.stopPlayback();
                await this.frameCommitTask;
                await this.settleScientificMutations();
                const displayed = this.rdfFrameContext({ source: this.state.displayedTimelineSource });
                const payload = { placement, frame_index: displayed.backendFrameIndex };
                if (displayed.source === 'relax') payload.positions = displayed.positions;
                const data = await this.withBusy('Duplicating frame…', () =>
                    this.api.jsonPost('/api/trajectory/duplicate/{session_id}', payload));
                this.state.timelineSource = 'loaded';
                this.state.displayedTimelineSource = 'loaded';
                this.setAtomsData(data);
                this.toast(`Created frame ${data.metadata.current_frame + 1} of ${data.metadata.frame_count}.`, 'success');
            } catch (error) { this.toast(error.message, 'error'); }
        }
    });
}

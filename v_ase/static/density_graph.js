import * as THREE from 'three';
import {editorIcon} from './editor_interactions.js?v=0.6.7&ui=20261211.1';
import {floatingPanelRect, installFloatingPanelHandle} from './trajectory_energy.js?v=0.6.7';
import {displayFieldUnit, populateUnits} from './field_units.js?v=0.6.7';

const node = id => document.getElementById(id);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const modes = {
    average: ['Planar average', 'e/Å³', 'mean_e_per_angstrom3'],
    linear: ['Cross-section integral', 'e/Å', 'section_e_per_angstrom'],
    cumulative: ['Cumulative charge', 'e', 'cumulative_electrons']
};

function rangeOption(value) {
    return Array.isArray(value) && value.length === 2
        && value.every(entry => Number.isFinite(entry) && entry >= 0 && entry <= 100)
        && value[1] > value[0] ? value.slice() : [0, 100];
}

export function normalizeSectionPlot(value = {}) {
    const source = value || {};
    return {
        open: source.open === true,
        mode: Object.hasOwn(modes, source.mode) ? source.mode : 'section',
        extent: ['cell', 'periodic'].includes(source.extent) ? source.extent : 'viewport',
        placement: source.placement === 'viewport' ? 'viewport' : 'side',
        layout: Object.fromEntries(Object.entries({x: .49, y: .25, width: .48, height: .63})
            .map(([key, value]) => [key, Number.isFinite(source.layout?.[key]) ? source.layout[key] : value])),
        width: Number.isFinite(source.width) ? Math.min(8, Math.max(.25, source.width)) : 1,
        dash: ['solid', 'dash', 'dot'].includes(source.dash) ? source.dash : 'signed',
        ...Object.fromEntries(['background', 'positive', 'negative'].map(key =>
            [key, /^#[0-9a-f]{6}$/i.test(source[key]) ? source[key] : null])),
        // Store distances in Å independently of the displayed unit and zoom.
        references: (Array.isArray(source.references) ? source.references : [])
            .filter(pin => [0,1,2].includes(pin?.axis) && Number.isFinite(pin.distance) && pin.distance >= 0)
            .map(({axis,distance}) => ({axis,distance})),
        vacWidth: Number.isFinite(source.vacWidth) && source.vacWidth > 0 ? source.vacWidth : 1,
        vacEdiff: Number.isFinite(source.vacEdiff) && source.vacEdiff > 0 ? source.vacEdiff : .002,
        region: Number.isInteger(source.region) ? source.region : -1,
        windowScale: Number.isFinite(source.windowScale) ? Math.max(1, Math.min(8, source.windowScale)) : 2,
        lengthUnit: source.lengthUnit === 'bohr' ? 'bohr' : 'angstrom',
        valueUnit: typeof source.valueUnit === 'string' ? source.valueUnit : '',
        style: ['heatmap', 'both', 'contours'].includes(source.style) ? source.style : 'heatmap',
        axis: [0, 1, 2].includes(source.axis) ? source.axis : 2,
        atoms: source.atoms !== false,
        labels: source.labels ?? (source.atoms !== false),
        cell: source.cell === true,
        tolerance: Number.isFinite(source.tolerance) && source.tolerance >= 0 ? source.tolerance : 0.45,
        step: Number.isFinite(source.step) && source.step > 0 ? source.step : null,
        u: rangeOption(source.u),
        v: rangeOption(source.v)
    };
}

function polygonContainment(polygon) {
    const edges = polygon.map((point, index) => [point, polygon[(index + 1) % polygon.length]]);
    const area = edges.reduce((sum, [[x, y], [u, v]]) => sum + x * v - y * u, 0);
    const sign = area < 0 ? -1 : 1;
    return (u, v) => edges.every(([[x, y], [p, q]]) => sign * ((p - x) * (v - y) - (q - y) * (u - x)) >= -1e-7);
}

export function sectionGrid(payload, dataset, {lengthScale = 1, valueScale = 1} = {}) {
    const { header, values } = payload;
    const { width, height, polygon_uv: polygon, metadata } = header;
    const { basis_u: basisU, basis_v: basisV, centroid_angstrom: centroid } = metadata;
    const [uMin, uMax, vMin, vMax] = metadata.bounds_uv_angstrom;
    const relative = centroid.map((value, index) => value - dataset.origin[index]);
    const uOrigin = dot(basisU, relative);
    const vOrigin = dot(basisV, relative);
    const x = Array.from({length: width}, (_, i) => (uOrigin + uMin + (uMax - uMin) * i / (width - 1)) * lengthScale);
    const y = Array.from({length: height}, (_, j) => (vOrigin + vMin + (vMax - vMin) * j / (height - 1)) * lengthScale);
    const contains = polygonContainment(polygon);
    const z = y.map((_, j) => x.map((_, i) => (
        contains(i / (width - 1), j / (height - 1)) ? values[j * width + i] * valueScale : null
    )));
    const project = position => {
        const delta = position.map((value, index) => value - centroid[index]);
        const u = dot(delta, basisU);
        const v = dot(delta, basisV);
        return {
            x: (u + uOrigin) * lengthScale, y: (v + vOrigin) * lengthScale, distance: dot(delta, header.normal),
            inside: contains((u - uMin) / (uMax - uMin), (v - vMin) / (vMax - vMin))
        };
    };
    return { x, y, z, project };
}

// Integer fractional-coordinate planes cut the convex slice into
// primitive cells, including oblique cells and off-origin periodic windows.
export function sectionCellLines(header, dataset, project) {
    const inverse = new THREE.Matrix3().set(...dataset.cell.flat()).invert().transpose();
    const origin = new THREE.Vector3(...dataset.origin);
    const vertices = header.polygon_vertices.map(cart => ({
        ...project(cart), f: new THREE.Vector3(...cart).sub(origin).applyMatrix3(inverse).toArray()
    }));
    const x = [], y = [];
    for (let axis = 0; axis < 3; ++axis) {
        const values = vertices.map(vertex => vertex.f[axis]);
        const lo = Math.min(...values), hi = Math.max(...values);
        if (hi - lo < 1e-9) continue;
        const start = Math.ceil(lo - 1e-9), end = Math.floor(hi + 1e-9);
        if (end - start > 2048) throw new Error('Zoom in to show individual cell boundaries.');
        for (let k = start; k <= end; k++) {
            const hits = [];
            vertices.forEach((a, i) => {
                const b = vertices[(i + 1) % vertices.length];
                const da = a.f[axis] - k, db = b.f[axis] - k;
                if (Math.abs(da) < 1e-9) hits.push(a);
                else if (Math.abs(db) >= 1e-9 && da * db < 0) {
                    const t = da / (da - db);
                    hits.push({x:a.x + t * (b.x-a.x), y:a.y + t * (b.y-a.y)});
                }
            });
            if (hits.length === 2) {
                x.push(hits[0].x, hits[1].x, null);
                y.push(hits[0].y, hits[1].y, null);
            }
        }
    }
    return {x, y};
}

export function sectionContourLevels(min, max, requested) {
    const initial = requested ?? (max - min) / 14;
    // Keep the preview readable and bound the work for accidental tiny inputs.
    const step = Math.max(initial, (max - min) / 100);
    return {
        negative: [Math.ceil(min / step) * step, Math.min(-step, Math.floor(max / step) * step)],
        positive: [Math.max(step, Math.ceil(min / step) * step), Math.floor(max / step) * step],
        step
    };
}

function windowRange(coordinates, percent) {
    const start = coordinates[0];
    const span = coordinates.at(-1) - start;
    return percent.map(value => start + span * value / 100);
}

// Follow a moving isovalue on the same samples, without asking Plotly to
// rebuild every static contour, tick, atom and label for each pointer event.
function drawLevel(context, grid, xaxis, yaxis, level, color) {
    const xs = grid.x.map(x => xaxis._offset + xaxis.l2p(x));
    const ys = grid.y.map(y => yaxis._offset + yaxis.l2p(y));
    context.beginPath();
    context.strokeStyle = color;
    context.lineWidth = 3;
    for (let j = 1; j < ys.length; j++) {
        const top = grid.z[j - 1], bottom = grid.z[j];
        for (let i = 1; i < xs.length; i++) {
            const a = top[i - 1], b = top[i], c = bottom[i], d = bottom[i - 1];
            if (a == null || b == null || c == null || d == null
                || level <= Math.min(a, b, c, d) || level > Math.max(a, b, c, d)) continue;
            const x = xs[i - 1], y = ys[j - 1], dx = xs[i] - x, dy = ys[j] - y;
            const points = [];
            if ((a < level) !== (b < level)) points.push([x + dx * (level - a) / (b - a), y]);
            if ((b < level) !== (c < level)) points.push([xs[i], y + dy * (level - b) / (c - b)]);
            if ((c < level) !== (d < level)) points.push([x + dx * (level - d) / (c - d), ys[j]]);
            if ((d < level) !== (a < level)) points.push([x, y + dy * (level - a) / (d - a)]);
            // The sign of the bilinear saddle selects the connected pair.
            if (points.length === 4 && (a - level) * (c - level) < (b - level) * (d - level)) {
                points.push(points.shift());
            }
            for (let k = 1; k < points.length; k += 2) {
                context.moveTo(...points[k - 1]);
                context.lineTo(...points[k]);
            }
        }
    }
    context.stroke();
}

export class DensityGraph {
    constructor(viewer) {
        this.viewer = viewer;
        this.windows = new Map();
        this.dock = node('density-dock');
        this.installControls();
    }

    openPlanes() {
        const viewer = this.viewer;
        const planes = viewer.volumetricPlanes().filter(plane => plane.plot?.open && plane.visible
            && !viewer.state.volumetricFrameHiddenPlaneIds.has(plane.id));
        const profile = viewer.state.display.volumetricProfile;
        if (profile?.plot.open && viewer.volumetricPlaneInCurrentFrame(profile)
            && viewer.volumetricDatasetMatchesDisplayedCell(viewer.volumetricPlaneDataset(profile))) planes.push(profile);
        return planes;
    }

    activePlane() {
        const planes = this.openPlanes();
        return planes.find(item => item.id === this.activeId) || planes[0];
    }

    get current() { return this.windows.get(this.activePlane()?.id); }
    get root() { return this.current?.root; }
    get plot() { return this.current?.plot; }
    get lastExport() { return this.current?.lastExport; }
    get profileView() { return this.current?.profileView; }
    get probe() { return this.current?.probe; }
    get liveLevels() { return this.current?.liveLevels; }
    changeOptions(patch) { this.current?.changeOptions(patch); }
    exportCsv() { return this.current?.exportCsv(); }
    previewLevels(dataset) { for (const graph of this.windows.values()) graph.previewLevels(dataset); }

    plotTitle(plane) {
        return modes[plane.plot.mode]?.[0] || '2D slice';
    }

    selectedPlane() {
        const planes = this.viewer.selectedVolumetricPlaneList();
        return planes.length === 1 ? planes[0] : null;
    }

    inspect(plane, reveal = false) {
        if (!plane) return;
        const viewer = this.viewer;
        if (viewer.editorRoute !== 'volumetric') viewer.openEditorRoute('volumetric');
        this.activeId = plane.id;
        if (plane.profileOnly) {
            const dataset = viewer.volumetricPlaneDataset(plane);
            if (dataset && dataset.id !== viewer.state.display.volumetricDatasetId) {
                viewer.selectVolumetricSurfaceDataset(dataset, {resetLevel: true});
                viewer.renderVolumetricControls();
            }
        } else viewer.setVolumetricPlaneSelection([plane.id]);
        viewer.sceneSelectedId = 'plot:' + plane.id;
        node(plane.profileOnly ? 'average-category' : 'slice-category').open = true;
        this.refresh();
        if (reveal) requestAnimationFrame(() => node('density-inspector').scrollIntoView({block:'nearest'}));
    }

    toggle(plane, visible) {
        plane.plot.open = visible;
        if (visible) {
            this.activeId = plane.id;
            if (plane.profileOnly) node('average-category').open = true;
        }
        this.refresh();
        this.viewer.scheduleVisualHistoryCommit('section-graph-visibility');
    }

    refresh() {
        const selected = this.selectedPlane();
        const button = node('volume-open-section');
        const shown = selected?.visible && selected.plot.open;
        button.textContent = shown ? 'Close 2D slice plot' : 'Open 2D slice plot';
        button.setAttribute('aria-pressed', String(Boolean(shown)));
        const profile = this.viewer.state.display.volumetricProfile;
        const profileShown = profile?.plot.open && profile.datasetId === this.viewer.selectedVolumetricDataset()?.id;
        node('volume-open-average').textContent = profileShown ? 'Close planar average' : 'Open planar average';
        node('volume-open-average').setAttribute('aria-pressed', String(Boolean(profileShown)));
        node('density-plane-pick-atom').disabled = !selected;

        const planes = this.openPlanes();
        const active = this.activePlane();
        this.activeId = active?.id;
        for (const [id, graph] of this.windows) {
            if (!planes.some(plane => plane.id === id)) {
                this.windows.delete(id);
                graph.destroy();
            } else graph.markActive(false);
        }
        const docked = planes.some(plane => plane.plot.placement !== 'viewport');
        this.dock.hidden = !docked;
        document.body.classList.toggle('density-graph-open', docked);
        node('density-inspector').hidden = !active;
        if (active) node('density-inspector-title').textContent = this.plotTitle(active) + ' · '
            + (active.name || this.viewer.volumetricPlaneDataset(active)?.name || '');
        for (const plane of planes) {
            if (!this.windows.has(plane.id)) this.windows.set(plane.id, new DensityWindow(this, plane.id));
            const graph = this.windows.get(plane.id);
            if (active === plane) graph.markActive(true);
            graph.place(plane);
            graph.refresh();
        }
        this.viewer.renderSceneNavigatorObjects();
    }

    updateOffset(plane, offset) {
        const metrics = this.viewer.volumetricPlaneMetrics(plane);
        if (!metrics) return;
        plane.offsetAngstrom = this.viewer.clampVolumetricPlaneOffset(plane, metrics, offset);
        this.viewer.syncVolumetricPlaneTransformControls();
    }

    async settle(plane) {
        try {
            await this.viewer.renderAllVolumetricPlanes({planeIds: [plane.id]});
            this.viewer.scheduleVisualHistoryCommit('section-plane-position');
        } catch (error) {
            this.viewer.toast(error.message, 'warning');
        }
    }

    setPick(plane) {
        this.pickPlaneId = plane?.id || null;
        node('density-plane-pick-atom').setAttribute('aria-pressed', String(Boolean(plane)));
        node('app-viewport').classList.toggle('density-pick-atom', Boolean(plane));

    }

    pickAtom(reference) {
        if (!this.pickPlaneId) return false;
        if (reference === null) {
            this.viewer.toast('Click an atom to place the plane, or press Esc.', 'info');
            return true;
        }
        const plane = this.viewer.volumetricPlanes().find(candidate => candidate.id === this.pickPlaneId);
        const position = this.viewer.selectionReferencePosition(reference);
        const dataset = this.viewer.volumetricPlaneDataset(plane);
        const metrics = plane && this.viewer.volumetricPlaneMetrics(plane);
        this.setPick(null);
        if (position && dataset && metrics) {
            this.updateOffset(plane, metrics.normal.dot(position.clone().sub(new THREE.Vector3(...dataset.origin))));
            this.settle(plane);
        }
        return true;
    }

    installControls() {
        const viewer = this.viewer;
        node('density-plane-pick-atom').onclick = () => {
            const plane = this.selectedPlane();
            if (!plane || this.pickPlaneId) {
                this.setPick(null);
                return;
            }
            viewer.activateViewportTool('select');
            this.setPick(plane);
            viewer.toast('Click an atom to place the plane through its center.', 'info');
        };
        document.querySelectorAll('[data-density-plane-axis]').forEach(button => {
            button.onclick = () => {
                const plane = this.selectedPlane();
                if (!plane) return;
                const axis = Number(button.dataset.densityPlaneAxis);
                const old = viewer.state.volumetricPlanePayloads.get(plane.id)?.header;
                plane.hkl = [0, 1, 2].map(index => Number(index === axis));
                const metrics = viewer.volumetricPlaneMetrics(plane);
                if (!metrics) return;
                const dataset = viewer.volumetricPlaneDataset(plane);
                const offset = old ? metrics.normal.dot(
                    new THREE.Vector3(...old.centroid).sub(new THREE.Vector3(...dataset.origin))
                ) : (metrics.minimum + metrics.maximum) / 2;
                this.updateOffset(plane, offset);
                this.settle(plane);
            };
        });
        for (const key of ['dash', 'width', 'background', 'positive', 'negative']) {
            node('density-' + key).oninput = event =>
                this.changeOptions({[key]: key === 'width' ? event.target.valueAsNumber : event.target.value});
        }
        node('density-reset-colors').onclick = () => this.changeOptions({background: null, positive: null, negative: null});
        node('vac-width').onchange = event => this.changeOptions({vacWidth: event.target.valueAsNumber, region: -1});
        node('vac-ediff').onchange = event => this.changeOptions({vacEdiff: event.target.valueAsNumber, region: -1});
        node('vac-region').onchange = event => this.changeOptions({region: Number(event.target.value)});
        node('density-graph-mode').onchange = event => this.changeOptions({mode: event.target.value});
        node('density-graph-style').onchange = event => this.changeOptions({style: event.target.value});
        node('density-graph-axis').onchange = event => this.changeOptions({axis: Number(event.target.value), region: -1});
        node('density-graph-step').onchange = event => {
            const plane = this.activePlane();
            const field = viewer.volumetricPlaneDataset(plane);
            const {factor} = displayFieldUnit(viewer.fieldUnits.catalog, field?.units, plane?.plot.valueUnit);
            this.changeOptions({step: event.target.valueAsNumber / factor});
        };
        node('density-graph-extent').onchange = event => this.changeOptions({extent: event.target.value});
        node('density-graph-window-scale').onchange = event => this.changeOptions({windowScale: event.target.valueAsNumber});
        node('density-graph-length-unit').onchange = event => this.changeOptions({lengthUnit: event.target.value});
        node('density-graph-value-unit').onchange = event => this.changeOptions({valueUnit: event.target.value});
        node('density-labels').onchange = event => this.changeOptions({labels: event.target.checked});
        node('density-cell').onchange = event => this.changeOptions({cell: event.target.checked});
        node('density-graph-atoms').onchange = event => this.changeOptions({atoms: event.target.checked});
        node('density-graph-tolerance').onchange = event => this.changeOptions({tolerance: Number(event.target.value)});
        for (const axis of ['u', 'v']) {
            const min = node('density-' + axis + '-min');
            const max = node('density-' + axis + '-max');
            const update = () => {
                const parsed = [min.valueAsNumber, max.valueAsNumber];
                if (parsed.some(value => !Number.isFinite(value) || value < 0 || value > 100) || parsed[0] >= parsed[1]) {
                    viewer.toast('Use a minimum below the maximum, from 0 to 100%.', 'warning');
                    const settings = this.activePlane()?.plot[axis] || [0, 100];
                    min.value = settings[0];
                    max.value = settings[1];
                    return;
                }
                this.changeOptions({[axis]: parsed});
            };
            min.onchange = update;
            max.onchange = update;
        }
        node('density-graph-csv').onclick = () => this.exportCsv();
        node('density-graph-png').onclick = async () => {
            try {
                await viewer.saveBlobFromAction(async () => {
                    const Plotly = await viewer.ensurePlotly();
                    const url = await Plotly.toImage(this.plot, {format: 'png', scale: 2});
                    return (await fetch(url)).blob();
                }, 'field-section.png', 'image/png');
            } catch (error) { viewer.toast(error.message, 'error'); }
        };

    }

}

// A window retains its own Plotly axes and pending sampling work. Resolve
// the plane by ID on each access because undo replaces display objects.
class DensityWindow {
    constructor(manager, id) {
        this.manager = manager;
        this.viewer = manager.viewer;
        this.id = id;
        this.root = node('density-window').content.firstElementChild.cloneNode(true);
        this.root.dataset.plotId = id;
        this.parts = new Map();
        for (const element of [this.root, ...this.root.querySelectorAll('[id]')]) {
            this.parts.set(element.id, element);
            element.classList.add(element.id);
            element.removeAttribute('id');
        }
        this.sideHost = manager.dock;
        this.part('density-graph-close').onclick = () => manager.toggle(this.activePlane(), false);
        this.part('density-reset').innerHTML = editorIcon('reset');
        this.part('density-reset').onclick = () => this.resetView();
        this.part('density-settings').innerHTML = editorIcon('settings');
        this.part('density-settings').onclick = () => manager.inspect(this.activePlane(), true);
        this.part('density-graph-title').onclick = () => manager.inspect(this.activePlane());
        this.root.addEventListener('pointerdown', () => {
            if (!this.root.classList.contains('density-floating')) return;
            for (const other of manager.windows.values()) other.root.classList.toggle('density-front', other === this);
        }, true);
        this.plot = this.part('density-graph-plot');
        this.installProfileCursor();
        this.installSectionZoom();
        this.plot.addEventListener('pointerdown', () => {
            if (manager.activeId !== id) manager.inspect(this.activePlane());
        });
        this.viewRevision = 0;
        this.profileCache = new Map();
        this.extendedSections = new Map();
        this.periodicView = null;
        this.installPlacement();
        this.pickPlaneId = null;
        this.generation = 0;
        this.plotObserver = new ResizeObserver(entries => {
            const {width, height} = entries[0].contentRect;
            if (this.root.hidden || !this.plot._fullLayout || !width || !height) return;
            const key = width + ':' + height;
            if (this.plotSize === key) return;
            this.plotSize = key;
            window.Plotly?.Plots.resize(this.plot);
            if (!this.zoom && this.activePlane()?.plot.mode === 'section' && !this.periodicView) this.refresh();
        });
        this.plotObserver.observe(this.plot);
    }

    part(name) { return this.parts.get(name); }
    activePlane() { return this.manager.openPlanes().find(plane => plane.id === this.id); }
    plotTitle(plane) { return this.manager.plotTitle(plane); }
    markActive(active) {
        this.root.dataset.active = String(active);
        for (const [id, part] of this.parts) {
            if (active) part.id = id;
            else part.removeAttribute('id');
        }
    }

    destroy() {
        this.generation++;
        this.disposed = true;
        clearTimeout(this.periodicRefillTimer);
        this.probeListeners.abort();
        this.clearProbe();
        this.clearReferences();
        this.plotObserver.disconnect();
        this.hostObserver.disconnect();
        if (this.plot._fullLayout) window.Plotly.purge(this.plot);
        this.root.remove();
    }

    installSectionZoom() {
        // Plotly constrains its drag box to the original axis ratio when
        // scaleanchor is set. Select in screen space, then fit the *new*
        // rectangle into the available domain at the same scale on both axes.
        const plot = this.plot;
        plot.addEventListener('pointerdown', event => {
            const layout = plot._fullLayout;
            const zooming = layout?.dragmode === 'zoom' ? !event.shiftKey
                : layout?.dragmode === 'pan' && event.shiftKey;
            if (!this.sectionRaster || !zooming ||
                !event.isPrimary || event.button !== 0 ||
                !event.target.closest('.nsewdrag')) return;
            const {xaxis: x, yaxis: y} = layout;
            const rect = event.target.getBoundingClientRect();
            const host = plot.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            event.preventDefault(); // suppress the built-in constrained mousedown
            const box = document.createElement('div');
            box.className = 'section-zoom-box';
            plot.append(box);
            const start = [event.clientX, event.clientY];
            const bounds = e => {
                const u = Math.max(rect.left, Math.min(rect.right, e.clientX));
                const v = Math.max(rect.top, Math.min(rect.bottom, e.clientY));
                return [Math.min(start[0], u), Math.max(start[0], u),
                        Math.min(start[1], v), Math.max(start[1], v)];
            };
            const pointer = event.pointerId;
            const controller = new AbortController();
            const opts = {signal:controller.signal};
            const cancel = () => {
                controller.abort();
                box.remove();
                if (plot.hasPointerCapture(pointer)) plot.releasePointerCapture(pointer);
            };
            plot.setPointerCapture(pointer);
            plot.addEventListener('pointermove', e => {
                if (e.pointerId !== pointer) return;
                const [l,r,t,b] = bounds(e);
                Object.assign(box.style, {left:(l-host.left)+'px',top:(t-host.top)+'px',
                    width:(r-l)+'px',height:(b-t)+'px'});
            }, opts);
            plot.addEventListener('lostpointercapture', cancel, opts);
            plot.addEventListener('pointercancel', cancel, opts);
            window.addEventListener('keydown', e => {
                if (e.key === 'Escape') { e.stopPropagation(); cancel(); }
            }, {capture:true, ...opts});
            plot.addEventListener('pointerup', e => {
                if (e.pointerId !== pointer) return;
                const [l,r,t,b] = bounds(e);
                cancel();
                if (plot._fullLayout !== layout || this.disposed) return;
                if (r-l < 4 || b-t < 4) {
                    const now = performance.now();
                    if (r-l < 4 && b-t < 4 && now - this.lastSectionClick < 360) this.resetView();
                    this.lastSectionClick = now;
                    return;
                }
                const u = px => x.p2d((px-rect.left)*x._length/rect.width);
                const v = px => y.p2d((px-rect.top)*y._length/rect.height);
                window.Plotly.relayout(plot, {
                    'xaxis.domain':[0,1], 'yaxis.domain':[0,1],
                    'xaxis.range':[u(l),u(r)], 'yaxis.range':[v(b),v(t)]
                });
            }, opts);
        }, true);
    }

    resetView() {
        clearTimeout(this.periodicRefillTimer);
        this.periodicView = this.periodicAxes = this.zoom = null;
        this.viewRevision++;
        this.refresh();
    }

    installPlacement() {
        const host = this.viewer.renderer.container;
        const minimum = {width: 282, height: 246};
        const layout = (settings = this.activePlane()?.plot.layout) => {
            if (this.root.parentElement !== host || !settings || !host.clientWidth || !host.clientHeight) return null;
            const rect = floatingPanelRect(settings, host.clientWidth, host.clientHeight, minimum.width, minimum.height);
            for (const [key, value] of Object.entries(rect)) this.root.style[key] = value + 'px';
            return {x: rect.left / host.clientWidth, y: rect.top / host.clientHeight,
                width: rect.width / host.clientWidth, height: rect.height / host.clientHeight};
        };
        this.layout = layout;
        for (const [id, resize] of [['density-graph-title', false], ['density-resize', true]]) {
            installFloatingPanelHandle(this.part(id), host, {panel: this.root, minimum, resize,
                current: () => layout(), preview: layout, commit: next => this.changeOptions({layout: next})});
        }
        this.hostObserver = new ResizeObserver(() => {
            if (!this.root.hasAttribute('data-panel-dragging')) layout();
        });
        this.hostObserver.observe(host);
        this.part('density-placement').onclick = () => {
            const plane = this.activePlane();
            const placement = this.root.parentElement === host ? 'side' : 'viewport';
            const layout = {...plane.plot.layout};
            if (placement === 'viewport') {
                const others = this.manager.openPlanes().filter(p => p.plot.placement === 'viewport');
                // Only arrange new windows when their default position is taken.
                // A deliberately positioned panel keeps its saved rectangle.
                if (others.some(({plot}) => Math.abs(layout.x - plot.layout.x) < .02
                    && Math.abs(layout.y - plot.layout.y) < .02)) {
                    const candidates = [0.01, 1 - layout.width - .01].flatMap(x =>
                        [.06, 1 - layout.height - .01].map(y => ({x, y})));
                    const overlap = ({x, y}) => others.reduce((sum, {plot:{layout:r}}) => sum +
                        Math.max(0, Math.min(x+layout.width, r.x+r.width) - Math.max(x,r.x)) *
                        Math.max(0, Math.min(y+layout.height, r.y+r.height) - Math.max(y,r.y)), 0);
                    Object.assign(layout, candidates.sort((a, b) => overlap(a) - overlap(b))[0]);
                }
            }
            this.manager.activeId = plane.id;
            this.changeOptions({placement, layout});
        };
        for (const type of ['pointerdown', 'pointermove', 'pointerup', 'click', 'dblclick', 'contextmenu', 'wheel']) {
            this.root.addEventListener(type, event => event.stopPropagation());
        }
    }

    previewLevels(dataset) {
        const plane = this.activePlane();
        if (!plane || plane.plot.mode !== 'section' || plane.datasetId !== dataset.id) return;
        const raster = this.sectionRaster;
        const layout = this.plot._fullLayout;
        if (!layout || !raster || raster.payload.header.dataset_id !== dataset.id || !this.lastExport) return;
        if (!this.liveLevels) {
            this.liveLevels = document.createElement('canvas');
            this.liveLevels.className = 'section-live-levels';
            this.plot.append(this.liveLevels);
            for (const group of this.plot.querySelectorAll('g.contour')) {
                if (group.__data__?.[0]?.trace?.name?.startsWith('Isovalue ')) group.classList.add('level-suspended');
            }
            if (this.manager.current === this) node('density-graph-png').disabled = true;
        }
        const canvas = this.liveLevels;
        const ratio = window.devicePixelRatio || 1;
        canvas.width = Math.round(this.plot.clientWidth * ratio);
        canvas.height = Math.round(this.plot.clientHeight * ratio);
        const ctx = canvas.getContext('2d');
        ctx.scale(ratio, ratio);
        const {xaxis, yaxis} = layout;
        ctx.rect(xaxis._offset, yaxis._offset, xaxis._length, yaxis._length);
        ctx.clip();
        const surface = this.viewer.surfaceOptions(dataset);
        const levels = this.viewer.volumetricSurfaceLevels(surface).map(level => level * raster.valueScale);
        for (const level of levels) {
            const color = level < 0 ? plane.plot.negative || surface.volumetricNegativeColor
                : plane.plot.positive || surface.volumetricPositiveColor;
            drawLevel(ctx, raster.grid, xaxis, yaxis, level, color);
        }
        this.status('Isovalue ' + levels.map(level => Number(level.toPrecision(5))).join(' / ') + ' ' + this.lastExport.units);
    }

    clearLevelPreview() {
        if (!this.liveLevels) return;
        this.liveLevels.remove();
        this.liveLevels = null;
        this.plot.querySelectorAll('.level-suspended').forEach(group => group.classList.remove('level-suspended'));
    }

    refresh() {
        if (this.disposed) return;
        this.generation++;
        this.lastExport = null;
        if (this.manager.current === this) node('density-graph-png').disabled = true;
        if (this.manager.current === this) node('density-graph-csv').disabled = true;
        if (!this.paintQueued) {
            this.paintQueued = true;
            requestAnimationFrame(() => {
                this.paintQueued = false;
                const generation = this.generation;
                this.render(generation).catch(error => {
                    if (generation === this.generation) {
                        this.clearLevelPreview();
                        this.status(error.message);
                    }
                });
            });
        }
    }

    status(message) {
        const status = this.part('density-graph-status');
        status.title = status.textContent = message;
    }

    async render(generation) {
        const viewer = this.viewer;
        const plane = this.activePlane();
        if (this.disposed) return;
        this.root.hidden = !plane;
        this.clearProbe();
        this.clearReferences();
        this.profileView = null;
        viewer.renderSceneNavigatorObjects();
        if (!plane) {
            this.clearLevelPreview();
            this.lastExport = null;
            this.sectionRaster = null;
            return;
        }
        const dataset = viewer.volumetricPlaneDataset(plane);
        if (!dataset) return;
        const options = { ...plane.plot };
        const density = dataset.units === '1/angstrom^3'
            && ['charge_density', 'charge_density_difference'].includes(dataset.quantity);
        if (!density && ['linear', 'cumulative'].includes(options.mode)) options.mode = 'average';
        const vacuum = dataset.source_format === 'vasp-potential' && dataset.quantity === 'electrostatic_potential'
            && options.mode === 'average';

        const isSection = options.mode === 'section';
        const periodic = dataset.pbc.some(Boolean);
        if (!periodic && options.extent === 'periodic') options.extent = 'viewport';
        const catalog = await viewer.fieldUnits.load().catch(() => null);
        if (generation !== this.generation) return;
        const useBohr = options.lengthUnit === 'bohr' && catalog?.bohr_angstrom > 0;
        const lengthScale = useBohr ? 1 / catalog.bohr_angstrom : 1;
        const lengthLabel = useBohr ? 'bohr' : 'Å';
        const lengthId = useBohr ? 'bohr' : 'angstrom';
        const unit = displayFieldUnit(catalog, dataset.units, options.valueUnit);
        const title = this.part('density-graph-title');
        title.textContent = (isSection ? '2D slice · ' + plane.name : modes[options.mode][0] + ' · ' + dataset.name);
        title.title = title.textContent;
        if (this.manager.current === this) {
            node('density-vacuum').hidden = !vacuum;
            this.syncControls(options, isSection, density, periodic, unit);
        }
        const viewportPayload = viewer.state.volumetricPlanePayloads.get(plane.id);
        if (isSection && viewportPayload?.header.dataset_id !== dataset.id) {
            if (this.plot._fullLayout) {
                window.Plotly.purge(this.plot);
                this.watchingGraph = false;
            }
            this.lastExport = null;
            if (this.manager.current === this) node('density-graph-png').disabled = true;
            if (this.manager.current === this) node('density-graph-csv').disabled = true;
            this.status('Sampling the section…');
            return;
        }
        const axisKey = JSON.stringify([plane.id, dataset.id, plane.hkl, options.u, options.v,
            options.extent, options.windowScale, lengthId, viewportPayload?.header.repetitions]);
        const extended = isSection && options.extent === 'periodic';
        const view = extended && this.periodicView?.key === axisKey ? this.periodicView : null;
        const bounds = extended ? view?.bounds || this.initialPeriodicBounds(viewportPayload, dataset, options) : null;
        let payload = viewportPayload;
        if (extended) payload = await this.periodicSection(viewportPayload, options, bounds);
        if (isSection && options.extent === 'cell' && viewportPayload.header.repetitions.some(n => n > 1)) {
            payload = await this.periodicSection(viewportPayload, options, null);
        }
        if (generation !== this.generation) return;
        const Plotly = await viewer.ensurePlotly();
        const palette = isSection ? await viewer.volumetricPlanePalette(plane) : null;
        if (generation !== this.generation) return;
        const styles = getComputedStyle(this.root);
        const background = options.background || styles.backgroundColor;
        const color = options.background ? (new THREE.Color(background).getHSL({}).l > .32 ? '#192231' : '#f4f7fc') : styles.color;
        const border = styles.getPropertyValue('--ui-line').trim() || '#aab7ca';
        const layout = {
            autosize: true, dragmode: extended ? 'pan' : 'zoom',
            paper_bgcolor: background, plot_bgcolor: background,
            margin: {l: 53, r: 18, t: 11, b: 44},
            font: {size: 11, color}, showlegend: false,
            xaxis: {automargin: true, gridcolor: border, zeroline: false},
            yaxis: {automargin: true, gridcolor: border, zerolinecolor: border}
        };
        const units = unit.label;
        const display = viewer.state.display;
        const datasetColors = dataset.id === display.volumetricDatasetId
            ? null : display.volumetricDatasetColors?.[dataset.id];
        const positive = options.positive || datasetColors?.positive || display.volumetricPositiveColor;
        const negative = options.negative || datasetColors?.negative || display.volumetricNegativeColor;
        let traces;
        let exported;
        let status;
        let nextPeriodicAxes = null;
        if (isSection) {
            const cachedGrid = this.sectionRaster;
            const grid = cachedGrid?.payload === payload && cachedGrid.lengthScale === lengthScale
                && cachedGrid.valueScale === unit.factor
                ? cachedGrid.grid : sectionGrid(payload, dataset, {lengthScale, valueScale: unit.factor});
            this.sectionRaster = {payload, lengthScale, valueScale: unit.factor, grid};
            const range = viewer.volumetricPlaneColorRange(plane, payload);
            const minimum = range.minimum * unit.factor;
            const maximum = range.maximum * unit.factor;
            const xRange = windowRange(grid.x, view ? [0, 100] : options.u);
            const yRange = windowRange(grid.y, view ? [0, 100] : options.v);
            layout.uirevision = axisKey;
            Object.assign(layout.xaxis, {title: {text: 'u (' + lengthLabel + ')', standoff: 9}, range: xRange, constrain: 'domain'});
            Object.assign(layout.yaxis, {title: {text: 'v (' + lengthLabel + ')', standoff: 9}, range: yRange, scaleanchor: 'x', scaleratio: 1, constrain: 'domain'});
            const {x, y, z} = grid;
            const data = {x, y, z, connectgaps: false, hoverongaps: false};
            traces = [];
            if (options.style !== 'contours') {
                const colorscale = palette.map((entry, index) => [index / (palette.length - 1), entry]);
                traces.push({ ...data, type: 'heatmap', colorscale, zmin: minimum, zmax: maximum,
                    colorbar: {title: {text: units}, thickness: 8},
                    hovertemplate: '%{x:.4g}, %{y:.4g} ' + lengthLabel + '<br>%{z:.5g} ' + units + '<extra></extra>' });
            }
            const contours = sectionContourLevels(minimum, maximum,
                options.step === null ? null : options.step * unit.factor);
            if (options.style !== 'heatmap') {
                for (const [range, lineColor, dash] of [
                    [contours.negative, negative, 'dot'], [contours.positive, positive, 'solid']
                ]) {
                    if (range[0] > range[1]) continue;
                    traces.push({ ...data, type: 'contour', autocontour: false,
                        contours: {start: range[0], end: range[1], size: contours.step, coloring: 'none', showlines: true},
                        line: {color: lineColor, width: options.width, dash: options.dash === 'signed' ? dash : options.dash, smoothing: 0}, showscale: false,
                        hovertemplate: '%{z:.5g} ' + units + '<extra></extra>' });
                }
            }
            const surface = viewer.surfaceOptions(dataset);
            const isovalueLevels = surface.showVolumetric && !display.volumetricHidden
                && viewer.volumetricPlaneInCurrentFrame(plane)
                && Number(payload.header.metadata.smearing_sigma || 0) === viewer.volumetricPlaneSmearing(dataset.id)
                ? viewer.volumetricSurfaceLevels(surface) : [];
            for (const level of isovalueLevels) {
                if (!(level > payload.header.minimum && level < payload.header.maximum)) continue;
                const threshold = level * unit.factor;
                traces.push({...data, type: 'contour', name: 'Isovalue ' + Number(threshold.toPrecision(5)) + ' ' + units,
                    autocontour: false, contours: {start: threshold, end: threshold, size: contours.step,
                        coloring: 'none', showlines: true},
                    line: {color: level < 0 ? negative : positive, width: 3, smoothing: 0},
                    showscale: false, hoverinfo: 'skip'});
            }
            if (options.cell) {
                const lines = sectionCellLines(payload.header, dataset, grid.project);
                traces.push({...lines, type: 'scatter', mode: 'lines', name: 'Unit cell',
                    line: {color, width: 1.5, dash: 'dash'}, hoverinfo:'skip'});
            }
            if (options.atoms || options.labels) {
                const {atoms, limited} = this.sectionAtoms(payload, grid.project, options.tolerance, dataset);
                if (limited) layout.annotations = [{
                    text: 'Too many atom images to show', xref: 'paper', yref: 'paper',
                    x: 0, y: 1, showarrow: false
                }];
                traces.push({type: 'scatter', mode: [options.atoms && 'markers', options.labels && 'text'].filter(Boolean).join('+'), name: 'Atoms',
                    x: atoms.map(atom => atom.x), y: atoms.map(atom => atom.y),
                    text: atoms.map(atom => atom.symbol), customdata: atoms.map(atom => atom.distance),
                    textposition: 'top center', marker: {size: 7, color: '#c79c58', line: {width: 1, color}},
                    hovertemplate: '%{text} · %{customdata:.3f} Å from plane<extra></extra>'});
            }
            exported = {grid, units, lengthId};
            if (extended) nextPeriodicAxes = {
                key: axisKey, lengthScale, view,
                raster: [grid.x[0], grid.x.at(-1), grid.y[0], grid.y.at(-1)]
            };
            const hkl = payload.header.hkl.map(value => Number(value.toPrecision(4))).join(' ');
            status = '(' + hkl + ') · ' + (payload.header.offset_angstrom * lengthScale).toFixed(3) + ' ' + lengthLabel;
            if (options.extent === 'periodic') status += ' · periodic fill';
            if (isovalueLevels.length) status += ' · isovalue ' + isovalueLevels
                .map(level => Number((level * unit.factor).toPrecision(5))).join(' / ') + ' ' + units;
            if (options.style !== 'heatmap') status += ' · interval ' + Number(contours.step.toPrecision(3)) + ' ' + units;
        } else {
            const params = options.mode === 'average' ? {average: true} : {};
            if (vacuum) Object.assign(params, {vacuum: true, width: options.vacWidth, threshold: options.vacEdiff});
            const key = JSON.stringify([dataset.id, options.axis, params]);
            if (!this.profileCache.has(key)) {
                const request = viewer.api.fetchDensityProfile(dataset.id, options.axis, params);
                this.profileCache.set(key, request);
                request.catch(() => this.profileCache.delete(key));
                if (this.profileCache.size > 12) this.profileCache.delete(this.profileCache.keys().next().value);
            }
            const profile = await this.profileCache.get(key);
            if (generation !== this.generation) return;
            const [label, , column] = modes[options.mode];
            const x = profile.distance_angstrom.map(distance => distance * lengthScale);
            this.profileView = {profile, dataset, lengthScale};
            const series = profile.mean ? {mean: profile.mean.map(value => value * unit.factor)} : {
                mean_e_per_angstrom3: profile.mean_e_per_angstrom3.map(value => value * unit.factor),
                section_e_per_angstrom: profile.section_e_per_angstrom.map(value => value / lengthScale),
                cumulative_electrons: profile.cumulative_electrons
            };
            const ordinate = {average: units, linear: 'e/' + lengthLabel, cumulative: 'e'}[options.mode];
            traces = [{type: 'scatter', mode: 'lines', x, y: series.mean || series[column],
                line: {color: positive, width: 2,
                    shape: profile.quadrature === 'left-voxel' && options.mode !== 'cumulative' ? 'hv' : 'linear'},
                hovertemplate: '%{x:.4g} ' + lengthLabel + '<br>%{y:.5g} ' + ordinate + '<extra></extra>'}];
            layout.xaxis.title = {text: 'Distance from grid origin (' + lengthLabel + ')'};
            layout.yaxis.title = {text: label + ' (' + ordinate + ')'};
            layout.uirevision = JSON.stringify([dataset.id, options.mode, options.axis, lengthId, unit.unit]);
            const metrics = plane.profileOnly ? null : viewer.volumetricPlaneMetrics(plane);
            const projection = metrics ? dot(metrics.normal.toArray(), profile.normal) : 0;
            if (Math.abs(projection) > 0.999999) {
                const position = plane.offsetAngstrom * Math.sign(projection) * lengthScale;
                if (position >= x[0] && position <= x.at(-1)) {
                    layout.shapes = [{type: 'line', x0: position, x1: position, y0: 0, y1: 1, yref: 'paper',
                        line: {color: negative, width: 1, dash: 'dot'}}];
                }
            }
            for (const pin of this.visibleReferences()) {
                const x0 = pin.distance * lengthScale;
                (layout.shapes ||= []).push({type:'line', x0, x1:x0, xref:'x', yref:'paper',
                    y0:0,y1:1,line:{color:'#000000',width:1.65}});
                this.pinMeshes.push(this.makeProbe(pin.distance));
            }
            if (vacuum) this.vacuumControls(profile, options, layout, x, unit);
            exported = {profile: {...series, distance: x}, units, lengthId};
            status = 'Cross-section area ' + Number((profile.area_angstrom2 * lengthScale ** 2).toPrecision(5))
                + ' ' + lengthLabel + '²';
        }
        layout.uirevision += ':' + this.viewRevision;
        const zoom = this.zoom?.key === layout.uirevision ? this.zoom : null;
        if (zoom && isSection) {
            layout.xaxis.range = zoom.x.slice();
            layout.yaxis.range = zoom.y.slice();
        }
        this.periodicAxes = null;
        await Plotly.react(this.plot, traces, layout, {
            displayModeBar: false, responsive: true, scrollZoom: true, doubleClick: false
        });
        if (generation !== this.generation) return;
        // Keep the physical scale linked for the lifetime of a section.
        // Plotly adjusts the domains to fit the chosen ranges, including resize.
        this.clearLevelPreview();
        this.periodicAxes = nextPeriodicAxes;
        if (!this.watchingGraph) {
            this.plot.on('plotly_doubleclick', () => this.resetView());
            this.plot.on('plotly_relayout', update => {
                if (Object.keys(update).some(k => /^[xy]axis[.]range/.test(k)) && this.sectionRaster) {
                    const {xaxis, yaxis, uirevision} = this.plot._fullLayout;
                    this.zoom = {key: uirevision, x:xaxis.range.slice(), y:yaxis.range.slice()};
                }
                this.refillPeriodicView(update);
            });
            this.watchingGraph = true;
        }
        this.lastExport = exported;
        if (this.manager.current === this) node('density-graph-png').disabled = false;
        if (this.manager.current === this) node('density-graph-csv').disabled = false;
        this.status(status);
    }

    initialPeriodicBounds(payload, dataset, options) {
        const metadata = payload.header.metadata;
        const [u0, u1, v0, v1] = metadata.bounds_uv_angstrom;
        const offset = metadata.centroid_angstrom.map((value, i) => value - dataset.origin[i]);
        const centerU = (u0 + u1) / 2 + dot(offset, metadata.basis_u);
        const centerV = (v0 + v1) / 2 + dot(offset, metadata.basis_v);
        let width = (u1 - u0) * options.windowScale;
        let height = (v1 - v0) * options.windowScale;
        // Fit the data window to the usable plotting rectangle while
        // retaining a physical 1:1 axis scale on oblique sections.
        const colorbar = options.style === 'contours' ? 0 : 55;
        const widthPx = Math.max(100, this.plot.clientWidth - 71 - colorbar);
        const heightPx = Math.max(100, this.plot.clientHeight - 55);
        const desiredAspect = widthPx / heightPx * (options.v[1] - options.v[0]) / (options.u[1] - options.u[0]);
        if (width / height < desiredAspect) width = height * desiredAspect;
        else height = width / desiredAspect;
        // A tiny cropped interval must not create a pathological full raster.
        const length = dataset.cell.reduce((sum, axis) => sum + Math.hypot(...axis), 0);
        width = Math.min(width, 32 * length);
        height = Math.min(height, 32 * length);
        return [centerU - width / 2, centerU + width / 2, centerV - height / 2, centerV + height / 2];
    }

    refillPeriodicView(update) {
        if (!this.periodicAxes) return;
        const {key, raster, lengthScale, view} = this.periodicAxes;
        const axes = ['xaxis', 'yaxis'];
        const auto = axes.some(axis => update[axis + '.autorange'] === true);
        const rangeChange = axes.some(axis => update[axis + '.range'] || Object.hasOwn(update, axis + '.range[0]'));
        if (!auto && !rangeChange) return;
        clearTimeout(this.periodicRefillTimer);
        this.periodicRefillTimer = null;
        if (auto) {
            if (this.periodicView?.key === key) {
                this.periodicView = null;
                this.refresh();
            }
            return;
        }
        const bounds = axes.flatMap(axis => update[axis + '.range'] || [
            update[axis + '.range[0]'] ?? this.plot.layout[axis]?.range?.[0],
            update[axis + '.range[1]'] ?? this.plot.layout[axis]?.range?.[1]
        ]);
        if (!bounds.every(Number.isFinite) || bounds[0] >= bounds[1] || bounds[2] >= bounds[3]) return;
        const grows = [0, 2].some(i => {
            const eps = (raster[i + 1] - raster[i]) * 1e-6;
            return bounds[i] < raster[i] - eps || bounds[i + 1] > raster[i + 1] + eps;
        });
        if (!grows) {
            if (this.periodicView !== view && this.periodicView?.key === key) {
                this.periodicView = view;
                this.refresh();
            }
            return;
        }
        // A pan can arrive while a previous raster is still being computed.
        // Mark the old render obsolete before waiting for the new bounds.
        this.generation++;
        this.periodicRefillTimer = setTimeout(() => {
            this.periodicRefillTimer = null;
            if (this.periodicAxes?.key !== key) return;
            this.periodicView = {key, bounds: bounds.map(value => value / lengthScale)};
            this.refresh();
        }, 110);
    }

    periodicSection(payload, options, bounds) {
        const {header} = payload;
        const key = JSON.stringify([header.dataset_id, header.hkl, header.offset_angstrom, header.repetitions,
            header.metadata.requested_resolution, header.metadata.smearing_sigma, options.extent, options.windowScale, bounds]);
        if (!this.extendedSections.has(key)) {
            const request = this.viewer.api.fetchVolumetricPlane({
                dataset_id: header.dataset_id,
                hkl: header.hkl,
                offset_angstrom: header.offset_angstrom,
                repetitions: options.extent === 'cell' ? [1, 1, 1] : header.repetitions,
                extent: options.extent === 'cell' ? 'viewport' : 'periodic',
                window_scale: options.windowScale,
                window_bounds: bounds,
                smearing_sigma: header.metadata.smearing_sigma || 0,
                resolution: header.metadata.requested_resolution
            }).then(buffer => this.viewer.decodeVolumetricPlane(buffer));
            this.extendedSections.set(key, request);
            request.catch(() => this.extendedSections.delete(key));
            if (this.extendedSections.size > 4) this.extendedSections.delete(this.extendedSections.keys().next().value);
        }
        return this.extendedSections.get(key);
    }

    sectionAtoms(payload, project, tolerance, dataset) {
        const viewer = this.viewer;
        const symbols = viewer.state.atoms?.elements || viewer.state.atoms?.symbols || [];
        const positions = viewer.currentPositionsFromScene();
        const {header} = payload;
        const {metadata, repetitions} = header;
        const [a, b, c] = dataset.cell;
        const atoms = [];
        let periodicBounds = null;
        if (metadata.extent === 'periodic') {
            const reciprocal = new THREE.Matrix3().set(...dataset.cell.flat()).invert().transpose();
            const fractional = point => point.clone().applyMatrix3(reciprocal).toArray();
            const centroid = new THREE.Vector3(...metadata.centroid_angstrom);
            const u = new THREE.Vector3(...metadata.basis_u);
            const v = new THREE.Vector3(...metadata.basis_v);
            const normal = new THREE.Vector3(...header.normal);
            const [u0, u1, v0, v1] = metadata.bounds_uv_angstrom;
            const corners = [u0, u1].flatMap(x => [v0, v1].flatMap(y => [-tolerance, tolerance]
                .map(z => fractional(centroid.clone().addScaledVector(u, x).addScaledVector(v, y).addScaledVector(normal, z)))));
            const mins = [0, 1, 2].map(axis => Math.min(...corners.map(point => point[axis])));
            const maxs = [0, 1, 2].map(axis => Math.max(...corners.map(point => point[axis])));
            periodicBounds = position => {
                const base = fractional(new THREE.Vector3(...position));
                return base.map((value, axis) => dataset.pbc[axis]
                    ? [Math.ceil(mins[axis] - value - 1e-8), Math.floor(maxs[axis] - value + 1e-8)]
                    : [0, 0]);
            };
        }
        const imageBounds = repetitions.map(n => {
            const offsets = viewer.renderer.supercellAxisOffsets(n);
            return [offsets[0], offsets.at(-1)];
        });
        let candidates = 0;
        for (const [index, position] of positions.entries()) {
            const bounds = periodicBounds ? periodicBounds(position) : imageBounds;
            candidates += bounds.reduce((count, [low, high]) => count * Math.max(0, high - low + 1), 1);
            if (candidates > 30000) return {atoms: [], limited: true};
            const [[i0, i1], [j0, j1], [k0, k1]] = bounds;
            for (let i = i0; i <= i1; i++) {
                for (let j = j0; j <= j1; j++) {
                    for (let k = k0; k <= k1; k++) {
                        const atom = project(position.map((value, axis) => value + a[axis] * i + b[axis] * j + c[axis] * k));
                        if (atom.inside && Math.abs(atom.distance) <= tolerance) {
                            atoms.push({...atom, symbol: symbols[index] || ''});
                        }
                    }
                }
            }
        }
        return {atoms, limited: false};
    }

    syncControls(options, section, canProfile, periodic, unit) {
        const set = (id, value) => {
            const input = node(id);
            if (input !== document.activeElement) input.value = value;
        };
        set('density-graph-mode', options.mode);
        set('density-dash', options.dash);
        set('density-width', options.width);
        set('density-positive', options.positive || this.viewer.state.display.volumetricPositiveColor);
        set('density-negative', options.negative || this.viewer.state.display.volumetricNegativeColor);
        set('density-background', options.background || '#ffffff');
        set('vac-width', options.vacWidth);
        set('vac-ediff', options.vacEdiff);
        node('density-graph-mode').querySelector('[value=section]').disabled = this.activePlane()?.profileOnly === true;
        set('density-graph-axis', options.axis);
        set('density-graph-style', options.style);
        set('density-graph-step', options.step === null ? '' : options.step * unit.factor);
        node('density-graph-step-label').textContent = 'Interval (' + unit.label + ')';
        set('density-graph-extent', options.extent);
        node('density-graph-extent-control').hidden = !section;
        node('density-graph-extent').querySelector('[value=periodic]').disabled = !periodic;
        set('density-graph-window-scale', options.windowScale);
        node('density-graph-window-scale-control').hidden = options.extent !== 'periodic';
        set('density-graph-length-unit', options.lengthUnit);
        populateUnits(node('density-graph-value-unit'), unit.choices, unit.unit);
        node('density-graph-value-unit').disabled = unit.choices.length < 2;
        set('density-graph-tolerance', options.tolerance);
        node('density-graph-atoms').checked = options.atoms;
        node('density-labels').checked = options.labels;
        node('density-cell').checked = options.cell;
        node('density-graph-mode').closest('label').hidden = section;
        node('density-graph-mode').querySelector('[value=section]').hidden = true;
        [...node('density-graph-mode').options].forEach(option => { option.disabled = !canProfile && ['linear', 'cumulative'].includes(option.value); });
        node('density-graph-axis-control').hidden = section;
        node('density-graph-style-control').hidden = !section;
        node('density-graph-section-settings').hidden = !section;
        for (const axis of ['u', 'v']) {
            set('density-' + axis + '-min', options[axis][0]);
            set('density-' + axis + '-max', options[axis][1]);
        }
    }

    changeOptions(patch) {
        const plane = this.activePlane();
        if (!plane) return;
        if (['mode', 'extent', 'windowScale', 'u', 'v', 'lengthUnit'].some(key => Object.hasOwn(patch, key))) {
            clearTimeout(this.periodicRefillTimer);
            this.periodicRefillTimer = null;
            this.periodicView = null;
            this.periodicAxes = this.zoom = null;
        }
        plane.plot = normalizeSectionPlot({ ...plane.plot, ...patch });
        this.manager.refresh();
        this.viewer.scheduleVisualHistoryCommit('section-graph-settings');
    }

    place(plane) {
        const floating = plane?.plot.placement === 'viewport';
        const host = floating ? this.viewer.renderer.container : this.sideHost;
        if (this.root.parentElement !== host) host.appendChild(this.root);

        this.root.classList.toggle('density-floating', floating);
        if (!floating) this.root.classList.remove('density-front');
        this.part('density-resize').hidden = !floating;
        const button = this.part('density-placement');
        button.title = floating ? 'Dock beside viewport' : 'Move graph into viewport';
        button.setAttribute('aria-label', button.title);
        button.innerHTML = editorIcon(floating ? 'plot-dock' : 'plot-float');
        if (!floating) this.root.removeAttribute('style');
        else if (!this.root.hasAttribute('data-panel-dragging')) this.layout();
    }

    visibleReferences() {
        const profile = this.profileView?.profile;
        return profile ? (this.activePlane()?.plot.references || []).filter(pin =>
            pin.axis === profile.axis && pin.distance <= profile.height_angstrom) : [];
    }

    installProfileCursor() {
        this.pinMeshes = [];
        this.probeListeners = new AbortController();
        const options = {capture:true,signal:this.probeListeners.signal};
        const rule = this.rule = document.createElement('span');
        rule.className = 'profile-rule';
        const remove = this.removePin = document.createElement('button');
        remove.type = 'button';
        remove.className = 'profile-remove';
        remove.textContent = '−';
        remove.title = 'Remove reference plane';
        remove.setAttribute('aria-label',remove.title);
        remove.hidden = rule.hidden = true;
        this.root.append(rule,remove);
        remove.addEventListener('click', event => {
            event.stopPropagation();
            const plane = this.activePlane();
            const pin = this.nearest;
            if (!plane || !pin) return;
            this.clearProbe();
            this.changeOptions({references:plane.plot.references.filter(r =>
                r.axis !== pin.axis || r.distance !== pin.distance)});
        });
        const hit = event => {
            const view = this.profileView, layout = this.plot._fullLayout;
            if (!view || !layout || this.disposed) return;
            const {xaxis:x, yaxis:y} = layout;
            const box = this.plot.getBoundingClientRect();
            const px = event.clientX - box.left - x._offset;
            const py = event.clientY - box.top - y._offset;
            if (px < 0 || py < 0 || px > x._length || py > y._length) return;
            const distance = x.p2d(px) / view.lengthScale;
            if (!(distance >= 0 && distance <= view.profile.height_angstrom)) return;
            const bounds = this.root.getBoundingClientRect();
            return {distance,axis:view.profile.axis,px,x,top:box.top+y._offset-bounds.top,
                left:box.left+x._offset-bounds.left,height:y._length};
        };
        this.plot.addEventListener('pointermove', event => {
            const h = hit(event);
            if (!h || event.buttons) return this.clearProbe();
            const pixel = pin => h.x.d2p(pin.distance * this.profileView.lengthScale);
            const pins = this.visibleReferences().map(pin => ({pin,gap:Math.abs(pixel(pin)-h.px)}));
            const near = pins.sort((a,b) => a.gap-b.gap)[0];
            this.nearest = near?.gap <= 10 ? near.pin : null;
            remove.hidden = !this.nearest;
            if (this.nearest) Object.assign(remove.style,{left:(h.left+pixel(this.nearest))+'px',top:(h.top+6)+'px'});
            rule.hidden = false;
            Object.assign(rule.style,{left:(h.left+h.px)+'px',top:h.top+'px',height:h.height+'px'});
            this.probe ||= this.makeProbe(0);
            this.positionProbe(this.probe,h.distance);
            this.viewer.renderer.requestRender();
        },options);
        this.plot.addEventListener('pointerleave',event => {
            if (event.relatedTarget !== remove) this.clearProbe();
        });
        this.root.addEventListener('pointerleave',() => this.clearProbe());
        let down;
        this.plot.addEventListener('pointerdown', event => {
            const h = hit(event);
            down = h && event.button === 0 ? {id:event.pointerId,x:event.clientX,y:event.clientY,view:this.profileView} : null;
        },options);
        window.addEventListener('pointermove', event => {
            if (down && Math.hypot(event.clientX-down.x,event.clientY-down.y)>4) down = null;
        },options);
        window.addEventListener('pointercancel',() => { down = null; },options);
        window.addEventListener('pointerup',event => {
            const press = down;
            down = null;
            if (!press || press.id !== event.pointerId || press.view !== this.profileView ||
                Math.hypot(event.clientX-press.x,event.clientY-press.y)>4) return;
            const h = hit(event);
            if (!h || this.visibleReferences().some(r => Math.abs(h.x.d2p(r.distance*this.profileView.lengthScale)-h.px)<3)) return;
            const references = this.activePlane().plot.references || [];
            this.clearProbe();
            this.changeOptions({references:[...references,{distance:h.distance,axis:h.axis}]});
        }, options);
    }

    disposeProbe(mesh) {
        mesh.removeFromParent();
        mesh.traverse(item => {
            item.geometry?.dispose();
            item.material?.dispose();
        });
    }

    clearReferences() {
        for (const mesh of this.pinMeshes) this.disposeProbe(mesh);
        if (this.pinMeshes.length) this.viewer.renderer.requestRender();
        this.pinMeshes = [];
    }

    clearProbe() {
        this.rule.hidden = this.removePin.hidden = true;
        this.nearest = null;
        if (!this.probe) return;
        this.disposeProbe(this.probe);
        this.probe = null;
        this.viewer.renderer.requestRender();
    }

    positionProbe(mesh,distance) {
        const {profile,dataset} = this.profileView;
        mesh.position.copy(this.viewer.renderer.visualTranslationVector())
            .addScaledVector(new THREE.Vector3(...dataset.cell[profile.axis]),distance/profile.height_angstrom);
    }

    makeProbe(distance) {
        const {profile,dataset} = this.profileView;
        const [a,b] = dataset.cell.filter((_,i) => i !== profile.axis).map(row => new THREE.Vector3(...row));
        const start = new THREE.Vector3(...dataset.origin);
        const geometry = new THREE.BufferGeometry().setFromPoints([start, start.clone().add(a),
            start.clone().add(a).add(b), start.clone().add(b)]);
        geometry.setIndex([0,1,2,0,2,3]);
        const mesh = new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({
            color:'#43bfc9', side:THREE.DoubleSide,transparent:true,opacity:.42,depthWrite:false
        }));
        // Keep the sampled surface and its exported corners exactly at the cursor.
        // Only the rim has thickness, along the plane normal even for skew cells.
        const normal = new THREE.Vector3().crossVectors(a,b).normalize();
        const half = Math.min(.08, Math.min(a.length(), b.length())*.012);
        const rim = new THREE.BufferGeometry();
        const corners = [start,start.clone().add(a),start.clone().add(a).add(b),start.clone().add(b)];
        rim.setFromPoints([-half,half].flatMap(d=>corners.map(p=>p.clone().addScaledVector(normal,d))));
        rim.setIndex(corners.flatMap((_,i)=>{
            const j=(i+1)%4;
            return [i,j,j+4, i,j+4,i+4];
        }));
        const edge = new THREE.Mesh(rim,new THREE.MeshBasicMaterial({
            color:'#008999', side:THREE.DoubleSide,transparent:true,opacity:.88,depthWrite:false
        }));
        edge.name = 'Planar average · display rim';
        mesh.add(edge);
        this.positionProbe(mesh,distance);
        this.viewer.renderer.scene.add(mesh);
        this.viewer.renderer.requestRender();
        return mesh;
    }

    referenceCorners() {
        return this.pinMeshes.map(mesh => Array.from({length:4},(_,i) =>
            new THREE.Vector3().fromBufferAttribute(mesh.geometry.attributes.position,i)
                .add(mesh.position).sub(this.viewer.renderer.visualTranslationVector()).toArray()));
    }

    vacuumControls(profile, options, layout, x, unit) {
        if (this.manager.current !== this) return;
        const menu = node('vac-region');
        const regions = profile.regions || [];
        menu.replaceChildren(new Option('Select region…', '-1'));
        regions.forEach(({side, start, end}, i) => menu.add(new Option(
            (side === 'lower' ? 'Lower' : 'Upper') + ' · ' + x[start].toFixed(3) + ' – ' + x[end].toFixed(3)
            + (options.lengthUnit === 'bohr' ? ' bohr' : ' Å'), i)));
        const chosen = regions[options.region];
        menu.value = chosen ? String(options.region) : '-1';
        node('vac-result').textContent = regions.length ? 'Choose a plateau outside the slab.' : 'No flat interval outside the slab.';
        node('vac-legend').hidden = !chosen;
        if (!chosen) return;
        node('vac-result').textContent = 'Mean ' + (chosen.mean_eV * unit.factor).toPrecision(7) + ' ' + unit.label
            + ' · span ' + (chosen.span_eV * unit.factor).toPrecision(3) + ' ' + unit.label;
        (layout.shapes ||= []).push({type: 'rect', x0: x[chosen.start], x1: x[chosen.end], y0: 0, y1: 1,
            xref: 'x', yref: 'paper', fillcolor: 'rgba(239,163,36,.24)',
            line: {color:'rgba(184,113,10,.82)',width:1,dash:'dot'}, layer: 'below'});
    }

    async exportCsv() {
        const result = this.lastExport;
        if (!result) return;
        try {
            await this.viewer.saveBlobFromAction(() => {
                const rows = [];
                if (result.profile?.mean) {
                    rows.push('distance_' + result.lengthId + ',mean [' + result.units + ']');
                    result.profile.distance.forEach((x, i) => rows.push([x, result.profile.mean[i]].join(',')));
                } else if (result.profile) {
                    const p = result.profile;
                    const densityUnit = result.units === 'e/bohr³' ? 'bohr' : 'angstrom';
                    rows.push('distance_' + result.lengthId + ',mean_e_per_' + densityUnit + '3,section_e_per_'
                        + result.lengthId + ',cumulative_electrons');
                    p.distance.forEach((x, i) => {
                        rows.push([x, p.mean_e_per_angstrom3[i], p.section_e_per_angstrom[i], p.cumulative_electrons[i]].join(','));
                    });
                } else {
                    const {x, y, z} = result.grid;
                    rows.push('u_' + result.lengthId + ',v_' + result.lengthId
                        + ',"value [' + result.units.replace(/"/g, '""') + ']"');
                    y.forEach((v, row) => x.forEach((u, column) => {
                        if (z[row][column] !== null) rows.push([u, v, z[row][column]].join(','));
                    }));
                }
                return new Blob([rows.join('\n') + '\n'], {type: 'text/csv'});
            }, 'field-section.csv', 'text/csv');
        } catch (error) { this.viewer.toast(error.message, 'error'); }
    }
}

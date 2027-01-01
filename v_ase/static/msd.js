// Lag k maps to movie frame k+1. All-origin means are not single-frame observables.
const el = name => document.getElementById('msd-' + name);
const number = x => x == null ? '—' : Number(x.toPrecision(5)).toString();
const between = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const timeScale = data => data.frame_interval_fs == null ? 1 : data.frame_interval_fs / 1000;
const tick = x => Number(x.toPrecision(3)).toString();

function parseIndices(text, size) {
    const seen = new Set();
    for (const part of text.trim().split(/[,\s]+/)) {
        const m = part.match(/^(\d+)(?:-(\d+))?$/);
        if (!m) throw new Error('Use zero-based indices or ranges, e.g. 0, 2, 5-10.');
        const lo = Number(m[1]), hi = Number(m[2] ?? m[1]);
        if (hi < lo || hi >= size) throw new Error('Check the atom index range.');
        for (let i = lo; i <= hi; i++) {
            if (seen.has(i)) throw new Error('An atom index occurs more than once.');
            seen.add(i);
        }
    }
    return [...seen];
}

function csv(data) {
    const f = data.fit;
    const columns = ['frame','lag_frames','lag_ps','origins','atoms','axes','MSD_A2','RMSD_A','TMSD_A2',
        'in_fit','fit_MSD_A2','D_A2_ps','D_cm2_s','D_m2_s','intercept_A2','R2','log_slope',
        'origin_mode','mic_requested','mic_applied','mapping','selection_frame',
        'indices_zero_based_first_row_only',
        'interval_fs','slope_A2_per_ps','slope_A2_per_frame','fit_flags','coordinate_source'];
    const rows = data.msd.map((v, i) => {
        const inside = !!f && i >= f.start - 1 && i < f.end;
        return [i+1, i, data.frame_interval_fs == null ? null : i*timeScale(data), data.n_origins[i],
            data.atom_count, data.axes, v, data.rmsd[i], v*data.atom_count, +inside,
            inside ? f.slope*i*timeScale(data)+f.intercept : null,
            f?.d_A2_ps, f?.d_cm2_s, f?.d_m2_s, f?.intercept, f?.r_squared, f?.log_slope,
            data.origins, +data.mic, +data.mic_applied, data.mapping, data.selection_frame+1,
            i === 0 ? data.indices.join(' ') : null,
            data.frame_interval_fs, data.frame_interval_fs == null ? null : f?.slope,
            data.frame_interval_fs == null ? f?.slope : null, data.flags.join(' '),data.coordinate_source].join(',');
    });
    return [columns.join(','), ...rows, ''].join('\n');
}

function lines(root, parts, error=false) {
    root.dataset.error = String(error);
    root.replaceChildren(...parts.map(text => {
        const p = document.createElement('p');
        p.textContent = text;
        return p;
    }));
}

export class MsdInspector {
    constructor(app) {
        this.app = app;
        this.serial = 0;
        this.listeners = new AbortController();
        this.root = document.createElement('div');
        this.root.id = 'msd-plot';
        this.root.hidden = true;
        this.root.innerHTML = `<header><strong></strong>
            <button type="button" id="msd-slope" aria-pressed="false">Local slope</button>
            <button type="button" id="msd-close" aria-label="Close MSD plot">×</button></header>
            <canvas role="slider" aria-label="Seek source trajectory by lag" tabindex="0"></canvas>
            <div id="msd-marker"></div><footer><span id="msd-now"></span>
            <span class="msd-key"></span></footer>`;
        app.renderer.container.append(this.root);
        this.canvas = this.root.querySelector('canvas');
        this.on(el('open'), 'click', () => this.calculate(true));
        this.on(el('close'), 'click', () => this.close());
        this.on(el('slope'), 'click', () => {
            this.derivative = !this.derivative;
            el('slope').setAttribute('aria-pressed', String(this.derivative));
            this.paint();
        });
        this.on(el('clear'), 'click', () => {
            this.fullRange();
            this.calculate();
        });
        this.on(el('csv'), 'click', () => {
            if (!this.data) return;
            const file = new Blob([csv(this.data)], {type:'text/csv;charset=utf-8'});
            app.downloadBlob(file, 'msd-' + this.data.axes + '.csv', 'text/csv');
        });
        for (const name of ['scope','label','indices','axes','origins','dt','mic','enable-fit','start','end']) {
            this.on(el(name), 'change', () => {
                this.controls();
                if (!el('fit-controls').hidden) this.calculate(['scope','label','indices'].includes(name));
            });
        }
        this.on(el('label'), 'focus', () => this.labels());
        this.on(el('controls'), 'focusin', () => this.labels());
        this.on(this.root, 'pointerdown', event => event.stopPropagation());
        this.on(this.root, 'mousedown', event => event.stopPropagation());
        this.on(this.root, 'wheel', event => event.stopPropagation());
        this.on(this.root, 'contextmenu', event => event.preventDefault());
        this.bindPlot();
        this.resize = new ResizeObserver(() => { this.clamp(); this.paint(); });
        // Keep the viewport's only canvas selectable until the user opens a plot.
        this.canvas.remove();
        this.resize.observe(this.canvas);
        this.resize.observe(this.root.parentNode);
        this.theme = new MutationObserver(() => this.paint());
        this.theme.observe(document.documentElement, {attributes:true, attributeFilter:['data-ui-theme','data-ui-palette']});
        this.controls();
        this.sync();
    }

    on(node, name, fn) {
        node.addEventListener(name, fn, {signal:this.listeners.signal});
    }

    destroy() {
        ++this.serial;
        this.listeners.abort();
        this.resize.disconnect();
        this.theme.disconnect();
        this.root.remove();
    }

    close(message='') {
        ++this.serial;
        this.cohort = this.data = null;
        el('enable-fit').checked = false;
        el('range').hidden = true;
        this.fullRange();
        this.root.hidden = el('fit-controls').hidden = true;
        this.canvas.remove();
        el('open').textContent = 'Open MSD plot';
        el('open').disabled = false;
        lines(el('status'), message ? [message] : []);
    }

    labels() {
        const choices = [...new Set(this.app.state.atoms?.symbols || [])];
        const list = el('label');
        if (choices.length === list.length && choices.every((c,i) => list.options[i].value === c)) return;
        const old = list.value;
        list.replaceChildren(...choices.map(c => new Option(c, c)));
        if (choices.includes(old)) list.value = old;
    }

    fullRange() {
        el('start').value = 1;
        el('end').value = this.app.loadedFrameCount();
    }

    controls() {
        for (const name of ['indices','label']) el(name).parentElement.hidden = el('scope').value !== name;
        const enabled = el('enable-fit').checked;
        el('range').hidden = !enabled;
        if (!enabled) this.fullRange();
        el('mic-note').textContent = el('mic').checked
            ? 'Each step uses the nearest periodic image. Save frames often enough to resolve crossings.'
            : 'Use unwrapped Cartesian coordinates. Boundary jumps will count as motion.';
    }

    sync() {
        const n = this.app.loadedFrameCount();
        const revision = this.app.state.atoms?.metadata?.scientific_content_identity;
        el('controls').hidden = n < 2;
        if (n !== this.count || (revision && revision !== this.revision)) {
            if (this.count !== undefined) {
                this.close(!el('fit-controls').hidden ? 'Trajectory changed. Reopen the plot.' : '');
                for (const name of ['dt','indices']) el(name).value = '';
            }
            this.fullRange();
            el('enable-fit').disabled = n < 3;
            this.count = n;
            this.revision = revision;
            el('start').max = el('end').max = n;
            this.labels();
        }
        this.cursor();
    }

    selection() {
        const app = this.app;
        const options = {selection_frame: app.currentTrajectoryFrame()};
        const scope = el('scope').value;
        if (scope === 'label') {
            options.label = el('label').value;
            options.frame_labels = [...app.state.atoms.symbols];
        } else if (scope === 'indices') {
            options.indices = parseIndices(el('indices').value, app.state.atoms.symbols.length);
        } else if (scope === 'selection') {
            options.indices = [...app.selectedAtomIndices()];
            if (!options.indices.length) throw new Error('Select one or more atoms in the viewport.');
        }
        return options;
    }

    async calculate(reselect=false) {
        const token = ++this.serial;
        el('fit-controls').hidden = false;
        el('result').hidden = true;
        el('csv').disabled = el('open').disabled = true;
        this.data = null;
        this.root.dataset.wait = 'true';
        lines(el('status'), ['Calculating MSD…']);
        try {
            if (reselect || !this.cohort) {
                this.cohort = null;
                await this.app.stopPlayback();
                await this.app.frameCommitTask;
                await this.app.settleScientificMutations();
                if (token !== this.serial) return;
                this.cohort = this.selection();
            }
            const query = {...this.cohort, revision:this.revision, axes:el('axes').value,
                mic:el('mic').checked, origins:el('origins').value};
            const input = name => {
                if (!el(name).validity.valid) throw new Error('Check the highlighted numeric fields.');
                return el(name).value === '' ? null : el(name).valueAsNumber;
            };
            query.frame_interval_fs = input('dt');
            const fit = el('enable-fit').checked;
            const start = fit ? input('start') : null, end = fit ? input('end') : null;
            if (start != null && end != null) Object.assign(query, {fit_start:start, fit_end:end});
            const data = await this.app.api.jsonPost('/api/analysis/msd/{session_id}', query, {emitMutation:false});
            if (token !== this.serial || this.app.disposed) return;
            this.root.dataset.wait = 'false';
            this.data = data;
            if (!this.canvas.isConnected) this.root.querySelector('header').after(this.canvas);
            this.root.hidden = false;
            el('csv').disabled = false;
            el('open').textContent = 'Update MSD from current frame';
            const dt = data.frame_interval_fs;
            el('cohort').textContent = [data.label, data.atom_count + ' atoms', 'selected at frame ' + (data.selection_frame+1),
                dt == null ? 'frame units' : number(dt) + ' fs/frame', data.mic_applied ? 'MIC'
                    : ({images:'Image flags',unwrapped:'Unwrapped'})[data.coordinate_source] || 'Cartesian']
                .filter(Boolean).join(' · ');
            if ((start == null) !== (end == null)) data.warnings.unshift('Set both ends of the fit interval.');
            if (data.origins === 'all') {
                data.warnings.push('Fewer frame pairs contribute at long lags. The final point uses only the first and last frames.');
            }
            this.summary(data);
            this.paint();
        } catch (e) {
            if (token !== this.serial) return;
            this.root.hidden = true;
            el('cohort').textContent = '';
            lines(el('status'), [e.message], true);
        } finally {
            if (token === this.serial) el('open').disabled = false;
        }
    }

    summary(data) {
        const f = data.fit, box = el('result');
        lines(el('status'), data.warnings);
        box.replaceChildren();
        box.hidden = !f;
        const add = (text, tag='span') => {
            const e = document.createElement(tag);
            e.textContent = text;
            box.append(e);
        };
        if (f) {
            const unit = data.frame_interval_fs == null ? 'frames' : 'ps';
            if (f.d_cm2_s != null) {
                add('D (fit) = ' + f.d_cm2_s.toExponential(2) + ' cm²/s', 'strong');
                add(f.d_m2_s.toExponential(2) + ' m²/s · ' + Number(f.d_A2_ps.toPrecision(3)) + ' Å²/ps');
                const flags = data.flags;
                const caution = flags.includes('msd_reversal') ? 'Later MSD reversal. Check for oscillatory motion.'
                    : flags.includes('near_mic_boundary') ? 'Check the saved interval for missed cell crossings.'
                    : flags.includes('nonlinear_log_slope') ? 'Check the local slope. This window may not be diffusive.'
                    : flags.length ? 'Check the fit limits before using D.' : '';
                if (caution) {
                    add(caution);
                    box.lastChild.className = 'msd-caution';
                }
            } else add('D unavailable', 'strong');
            add([f.start-1, f.end-1].map(i => number(i*timeScale(data))).join(' – ') + ' ' + unit + ' · ' + f.points + ' points');
            add('Slope ' + number(f.slope) + ' ' + f.slope_unit + ' · ÷ ' + (2*f.dimensions));
            add('Intercept ' + number(f.intercept) + ' Å²');
            add('R² ' + number(f.r_squared) + ' · log slope ' + number(f.log_slope));
            add('R² measures linearity. Overlapping origins are correlated.');
        }
    }

    clamp() {
        const r = this.root;
        if (r.hidden || !r.style.left) return;
        r.style.left = between(r.offsetLeft, 0, r.parentNode.clientWidth-r.offsetWidth) + 'px';
        r.style.top = between(r.offsetTop, 0, r.parentNode.clientHeight-r.offsetHeight) + 'px';
    }

    bindPlot() {
        const plot = this.canvas, head = this.root.querySelector('header');
        let drag;
        this.on(head, 'pointerdown', e => {
            if (e.button !== 0 || e.target.closest('button')) return;
            drag = [e.clientX-this.root.offsetLeft, e.clientY-this.root.offsetTop];
            head.setPointerCapture(e.pointerId);
        });
        this.on(head, 'pointermove', e => {
            if (!drag || !head.hasPointerCapture(e.pointerId)) return;
            Object.assign(this.root.style, {right:'auto',bottom:'auto',left:(e.clientX-drag[0])+'px',top:(e.clientY-drag[1])+'px'});
            this.clamp();
        });
        this.on(head, 'lostpointercapture', () => { drag = null; });
        const seek = i => {
            if (!this.data) return;
            this.app.seekEnergyFrame(between(i, 0, this.count-1)).catch(err => this.app.toast(err.message,'error'));
        };
        const select = e => {
            if (!this.data || !this.bounds) return;
            const {left,w} = this.bounds;
            seek(Math.round((e.clientX-plot.getBoundingClientRect().left-left)/w*(this.count-1)));
        };
        this.on(plot, 'pointerdown', e => {
            if (e.button !== 0) return;
            plot.focus({preventScroll:true});
            plot.setPointerCapture(e.pointerId);
            select(e);
        });
        this.on(plot, 'pointermove', e => {
            if (plot.hasPointerCapture(e.pointerId) && (e.buttons & 1)) select(e);
        });
        this.on(plot, 'keydown', e => {
            const i = this.app.currentTrajectoryFrame();
            const keys = {Home:0, End:this.count-1, ArrowLeft:i-1, ArrowRight:i+1};
            if (Object.hasOwn(keys, e.key)) {
                e.preventDefault(); e.stopPropagation(); seek(keys[e.key]);
            }
        });
    }

    cursor() {
        if (!this.data || !this.bounds || this.root.hidden) return;
        const {left, w, top, h} = this.bounds;
        const i = this.app.currentTrajectoryFrame(), d = this.data;
        const marker = el('marker');
        marker.hidden = this.app.state.displayedTimelineSource === 'relax';
        Object.assign(marker.style, {left:(left+w*i/(d.frame_count-1))+'px',
            top:(this.canvas.offsetTop+top)+'px',height:h+'px'});
        const lag = d.frame_interval_fs == null ? 'lag '+i : number(i*timeScale(d))+' ps';
        const label = 'Frame '+(i+1)+' · '+lag+' · MSD '+number(d.msd[i])+' Å²';
        this.root.querySelector('.msd-key').textContent = d.origins === 'all'
            ? d.n_origins[i] + (d.n_origins[i] === 1 ? ' origin' : ' origins') : 'First frame';
        el('now').textContent = marker.hidden ? 'Source movie paused' : label;
        this.canvas.setAttribute('aria-valuenow', i+1);
        this.canvas.setAttribute('aria-valuetext', label);
    }

    paint() {
        const d = this.data, surface = this.canvas;
        if (!d || this.root.hidden || !surface.clientWidth) return;
        const W = surface.clientWidth, H = surface.clientHeight, ratio = window.devicePixelRatio || 1;
        surface.width = Math.round(W*ratio);
        surface.height = Math.round(H*ratio);
        const ctx = surface.getContext('2d');
        ctx.scale(ratio, ratio);
        const style = getComputedStyle(this.root);
        const color = name => style.getPropertyValue('--ui-'+name).trim();
        const blue = color('accent') || '#3369ca', ink = color('ink') || '#343b46';
        const orange = document.documentElement.dataset.uiTheme === 'dark' ? '#ffb864' : '#b65004';
        const grid = color('line') || '#d7dce1', fit = d.fit;
        const n = d.frame_count, dt = timeScale(d), unit = d.frame_interval_fs == null ? 'frames' : 'ps';
        const span = Math.max(1, Math.floor((n-1)/200));
        const values = this.derivative ? d.msd.map((_,i,y) => {
            const a = Math.max(0, i-span), b = Math.min(n-1, i+span);
            return (y[b]-y[a])/((b-a)*dt);
        }) : d.msd;
        const fitted = i => this.derivative ? fit.slope : fit.intercept + fit.slope*i*dt;
        let lo = 0, hi = 0;
        for (const x of values) {lo = Math.min(lo,x); hi = Math.max(hi,x);}
        if (fit) {
            lo = Math.min(lo, fitted(fit.start-1), fitted(fit.end-1));
            hi = Math.max(hi, fitted(fit.start-1), fitted(fit.end-1));
        }
        hi = hi === lo ? hi+1 : hi+(hi-lo)*.06;
        const left = 58, top = 26, w = W-left-20, h = H-top-39;
        if (h <= 0 || w <= 0) return;
        this.bounds = {left, top, w, h};
        const X = i => left+w*i/(n-1), Y = v => top+h*(hi-v)/(hi-lo);
        const line = (a,b,c,e,stroke,width=1, dash=[]) => {
            ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,e);
            ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.stroke();
        };
        ctx.font='11px system-ui';ctx.fillStyle=ink;
        ctx.fillText(this.derivative ? 'ΔMSD / Δt  (Å²/'+unit+')  ±'+span+' frames' : 'MSD (Å²)', left, 16);
        if (fit) {
            ctx.fillStyle=orange;ctx.textAlign='right';ctx.fillText('━  Fit',W-20,16);
        }
        ctx.fillStyle=ink;ctx.textAlign='right';
        for (let k=0; k<=4; ++k) {
            const y=top+h*k/4;
            line(left,y,left+w,y,grid);
            ctx.fillText(tick(hi-(hi-lo)*k/4),left-7,y+3,49);
        }
        ctx.textAlign='center';
        const ticks=Math.min(n-1, W<340 ? 3 : 5);
        for (let k=0;k<=ticks;k++) {
            const i=Math.round((n-1)*k/ticks);
            ctx.fillText(tick(i*dt),X(i),top+h+15,40);
        }
        ctx.fillText('Lag ('+unit+')',left+w/2,H-5);
        if (fit) {
            const a=X(fit.start-1), b=X(fit.end-1);
            ctx.fillStyle=orange;ctx.globalAlpha=.1;ctx.fillRect(a,top,b-a,h);ctx.globalAlpha=1;
            for (const x of [a,b]) line(x,top,x,top+h,orange,1,[2,4]);
        }
        ctx.strokeStyle=blue;ctx.setLineDash([]);ctx.lineWidth=1.8;ctx.beginPath();
        values.forEach((y,i) => ctx.lineTo(X(i),Y(y)));
        ctx.stroke();
        if (fit) line(X(fit.start-1),Y(fitted(fit.start-1)),X(fit.end-1),Y(fitted(fit.end-1)),orange,2.25);
        this.root.querySelector('strong').textContent = 'MSD · '+d.axes.toUpperCase()+' · '+(d.label || d.atom_count+' atoms');
        surface.setAttribute('aria-valuemin','1');
        surface.setAttribute('aria-valuemax',n);
        this.cursor();
    }
}

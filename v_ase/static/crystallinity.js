import { editorIcon } from './editor_interactions.js?v=0.6.9&ui=20261211.1';
import { floatingPanelRect, installFloatingPanelHandle } from './trajectory_energy.js?v=0.6.9';

// Temporary renderer layer. Never write scores into the host Atoms or a project.
const markup = `
<div class="lc-head"><label for="lc-method">Method</label><button id="lc-clear" type="button">Clear</button></div>
<select id="lc-method">
  <option value="averaged">Averaged bond order</option>
  <option value="steinhardt">Steinhardt bond order</option>
  <option value="coherence">Orientational coherence</option>
  <option value="ptm">PTM · RMSD</option>
</select>
<div id="lc-bond">
<label for="lc-neighbors">Neighbors</label>
<select id="lc-neighbors">
  <option value="nearest">Nearest neighbors</option>
  <option value="cutoff">Distance cutoff</option>
  <option value="voronoi">Voronoi</option>
  <option value="area">Voronoi · face area</option>
</select>
<div class="lc-pair">
<label>Degree ℓ<input type="number" min="1" max="12" step="1" id="lc-degree" value="6"></label>
<label id="lc-k-field">Neighbors k<input type="number" min="1" max="64" step="1" id="lc-k" value="12"></label>
<label id="lc-cut-field" hidden>Cutoff / Å<input type="number" min="0.001" max="50" step="any" id="lc-cutoff" value="3.5"></label>
</div></div>
<p id="lc-help"></p>
<div class="lc-pair">
<button type="button" id="lc-frame">Current frame</button>
<button type="button" id="lc-run">Run trajectory</button>
</div>
<p id="lc-status" role="status"></p>
<section id="lc-result" hidden>
<div class="lc-head"><b id="lc-label">Mean</b><span id="lc-count"></span></div>
<div class="lc-head"><strong id="lc-mean"></strong><span id="lc-quartiles"></span></div>
<p id="lc-note"></p>
<div class="lc-head"><button id="lc-float" type="button" aria-controls="lc-floating">Show in viewport</button>
<label><input type="checkbox" id="lc-color" checked> Color atoms</label></div>
<div id="lc-inline">
<div id="lc-charts">
<div id="lc-series" hidden>
<div class="lc-head"><b>Mean &amp; middle 50%</b><span id="lc-index"></span></div>
<canvas id="lc-plot" tabindex="0" role="slider" aria-label="Trajectory frame"></canvas>
</div>
<div id="lc-distribution">
<div class="lc-head"><b>Distribution</b><span id="lc-population"></span></div>
<canvas id="lc-hist" role="img" aria-label="Histogram of local values"></canvas>
<div id="lc-ramp"></div>
</div></div></div>
<div class="lc-pair">
<label>Low<input type="number" step="any" id="lc-low" value="0.14"></label>
<label>High<input type="number" step="any" id="lc-high" value="0.53"></label></div>
<div class="lc-pair">
<button type="button" id="lc-atoms">Atoms CSV</button>
<button type="button" id="lc-frames">Frames CSV</button></div>
</section>
<details id="lc-shells"><summary>Inspect neighbor distances</summary>
<p>Median over all atoms in the current frame. The gap is the distance to the next neighbor minus this one.</p>
<div id="lc-ranks"></div>
<button type="button" id="lc-rdf">Open distributions</button></details>`;

const palette = [[177,77,27],[232,153,84],[232,227,208],[104,171,199],[24,77,137]];
function tint(t, reverse=false) {
    if (reverse) t=1-t;
    const a = Math.min(1,Math.max(0,t))*4;
    const i = Math.min(3,Math.floor(a));
    return '#' + palette[i].map((v,j) => Math.round(v+(a-i)*(palette[i+1][j]-v))
        .toString(16).padStart(2,'0')).join('');
}
const fmt = n => Number.isFinite(n) ? n.toFixed(3) : '—';
const methods = {
    averaged: 'Blue marks higher local order. Compare the same scale across frames.',
    steinhardt: 'Order around one atom. A liquid can have high local order.',
    coherence: 'Compare the orientations of nearby environments. Values near 1 indicate alignment.',
    ptm: 'Fit FCC, HCP and BCC. Blue marks lower RMSD and a closer fit. Unmatched sites appear gray.'
};
const left=39, right=15;
const seriesX = (i,n,w) => left + (w-left-right)*i/Math.max(1,n-1);

function draw(canvas) {
    const w=canvas.clientWidth, h=canvas.clientHeight, ratio=window.devicePixelRatio || 1;
    const width=Math.ceil(w*ratio), height=Math.ceil(h*ratio);
    if (canvas.width!==width) canvas.width=width;
    if (canvas.height!==height) canvas.height=height;
    const ctx=canvas.getContext('2d');
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.clearRect(0,0,w,h);
    ctx.font='11px system-ui';
    ctx.textAlign='left';
    ctx.fillStyle=getComputedStyle(canvas).color;
    return [ctx,w,h];
}

function timeline(el,series,idx) {
    el.setAttribute('aria-valuenow',String(idx+1));
    el.setAttribute('aria-valuemin','1'); el.setAttribute('aria-valuemax',String(series.length));
    const [c,w,h]=draw(el), text=c.fillStyle, bottom=h-24;
    let lo=Infinity, hi=-Infinity;
    for (const row of series) if (row.valid) {
        lo=Math.min(lo,row.q25,row.mean);
        hi=Math.max(hi,row.q75,row.mean);
    }
    if (!Number.isFinite(lo)) {c.fillText('No valid sites',left,20);return;}
    const pad=Math.max(.01,(hi-lo)*.08);
    lo-=pad; hi+=pad;
    const x=i=>seriesX(i,series.length,w), y=v=>bottom-(bottom-10)*(v-lo)/(hi-lo);
    const steps=h>180 ? 4 : 2;
    for (let j=0;j<=steps;j++) {
        const v=lo+(hi-lo)*j/steps;
        c.fillStyle=text; c.fillText(v.toFixed(2),0,y(v)+4);
        c.fillStyle='#8d9cad55'; c.fillRect(left,y(v),w-left-right,1);
    }
    c.fillStyle=text; c.fillText('1',left-2,h-6);
    c.textAlign='center'; c.fillText('Frame',x((series.length-1)/2),h-6);
    c.textAlign='right'; c.fillText(String(series.length),w-right+4,h-6);
    c.strokeStyle='#4289dc'; c.lineWidth=1.8;
    for (let i=1;i<series.length;i++) {
        const a=series[i-1], b=series[i];
        if (!a.valid || !b.valid) continue;
        c.fillStyle='#468dea3f';c.beginPath();
        c.moveTo(x(i-1),y(a.q25)); c.lineTo(x(i),y(b.q25));
        c.lineTo(x(i),y(b.q75)); c.lineTo(x(i-1),y(a.q75));c.fill();
        c.beginPath();c.moveTo(x(i-1),y(a.mean));c.lineTo(x(i),y(b.mean));c.stroke();
    }
    c.fillStyle=text;c.fillRect(x(idx),6,1,bottom-3);
    if (series[idx]?.valid) {
        c.beginPath();c.arc(x(idx),y(series[idx].mean),3.7,0,Math.PI*2);c.fill();
    }
}

function histogram(canvas,bins,lo,hi) {
    const [c,w,h]=draw(canvas), text=c.fillStyle;
    const peak=Math.max(...bins), bottom=h-20, width=(w-left-right)/bins.length;
    c.fillText(String(peak),0,12);
    c.fillText('0',0,bottom+3);
    c.fillStyle='#8d9cad55'; c.fillRect(left,9,w-left-right,1);
    bins.forEach((n,i)=>{
        const height=(bottom-9)*n/Math.max(1,peak);
        c.fillStyle=tint((i+.5)/bins.length,canvas.dataset.metric==='RMSD');
        c.fillRect(left+width*i,bottom-height,Math.max(1,width-1),height);
    });
    c.fillStyle=text;
    c.fillText(String(lo),left,h-3);
    c.textAlign='center'; c.fillText(canvas.dataset.metric,left+(w-left-right)/2,h-3);
    c.textAlign='right'; c.fillText(String(hi),w-right,h-3);
    canvas.title='32 bins. End bins include values outside the color range. Peak count '+peak+'.';
}

// Move a single chart pair between inspector and viewport. The viewport
// uses the same drag, resize, snapping and keyboard controls as RDF.
function installCharts(app,$,paint,save) {
    const host=app.renderer.container, panel=document.createElement('section');
    panel.id='lc-floating';
    panel.className='analysis-floating';
    panel.hidden=true;
    panel.setAttribute('aria-labelledby','lc-title');
    panel.innerHTML=`<header class="analysis-floating-header">
        <strong id="lc-title" tabindex="0" title="Drag or use arrow keys to move the graph">Local crystallinity</strong>
        <div class="analysis-floating-actions"></div></header>
        <div class="analysis-floating-content" id="lc-content"></div>
        <button id="lc-resize" class="energy-overlay-resize" type="button" aria-label="Resize graph" title="Resize graph"></button>`;
    host.append(panel);
    const minimum={width:304,height:296};
    let layout=null;
    function position(next=layout) {
        const w=host.clientWidth,h=host.clientHeight;
        if (panel.hidden || !w || !h) return;
        const rect=floatingPanelRect(next || {
            width:Math.min(460/w,.385),height:Math.min(400/h,.65),
            x:1-Math.min(460/w,.385)-14/w,y:1-Math.min(400/h,.65)-52/h
        },w,h,minimum.width,minimum.height);
        for (const [k,v] of Object.entries(rect)) panel.style[k]=v+'px';
        return {x:rect.left/w,y:rect.top/h,width:rect.width/w,height:rect.height/h};
    }
    function place(floating) {
        const target=$(floating?'content':'inline');
        if ($('charts').parentNode!==target) target.append($('charts'));
        panel.hidden=!floating;
        $('inline').hidden=floating;
        $('float').textContent=floating?'Dock in panel':'Show in viewport';
        $('float').setAttribute('aria-expanded',String(floating));
        position();
        paint();
    }
    $('float').onclick=()=>place(panel.hidden);
    const dock=()=>{
        app.openEditorRoute('crystallinity');
        place(false);
        $('float').focus();
    };
    for (const [name,icon,title,fn] of [
        ['save','save-data','Save graph data as CSV',save],
        ['dock','plot-dock','Dock graphs in Local crystallinity',dock],
        ['close','close','Close viewport graphs',()=>place(false)],
    ]) {
        const button=document.createElement('button');
        button.id='lc-'+name;button.type='button';button.className='btn icon-btn';
        button.title=title;button.setAttribute('aria-label',title);button.innerHTML=editorIcon(icon);
        button.onclick=fn;panel.querySelector('.analysis-floating-actions').append(button);
    }
    for (const [id,resize] of [['title',false],['resize',true]]) {
        installFloatingPanelHandle($(id),host,{panel,resize,minimum,
            current:()=>position(),preview:rect=>position(rect),commit:rect=>{layout=rect;}});
    }
    for (const event of ['pointerdown','pointermove','pointerup','mousedown','click','dblclick','contextmenu','wheel']) {
        panel.addEventListener(event,e=>e.stopPropagation());
    }
    const observer=new ResizeObserver(entries=>{
        if (!panel.hasAttribute('data-panel-dragging') && entries.some(e=>e.target===host)) position();
        paint();
    });
    for (const item of [host,$('plot'),$('hist')]) observer.observe(item);
    const theme=new MutationObserver(paint);
    theme.observe(document.documentElement,{attributes:true,attributeFilter:['data-ui-theme','data-ui-palette']});
    app.cleanupCallbacks.push(()=>{observer.disconnect();theme.disconnect();panel.remove();});
    return place;
}

export function mountCrystallinity(app) {
    const root=document.getElementById('lc-panel');
    if (!root) return null;
    root.innerHTML=markup;
    const $=id => document.getElementById('lc-'+id);
    const value=id => $(id).value;
    const number=id => $(id).valueAsNumber;
    const idx=()=>Number(app.state.atoms?.metadata?.current_frame ?? 0);
    const length=()=>Number(app.state.atoms?.metadata?.frame_count || 1);
    const request=body => app.api.jsonPost('/api/analysis/crystallinity/{session_id}',body,{emitMutation:false});
    let job=0, revision=null, active=false, row=null, series=[], pending=null, options=null;
    let busy=false, caps=null;
    const cache=new Map();
    let bins=null;
    function paint() {
        if (!row || !bins || !$('charts').clientWidth) return;
        if (series.length>1) timeline($('plot'),series,row.frame);
        histogram($('hist'),bins,number('low'),number('high'));
    }
    const place=installCharts(app,$,paint,()=>csv(series.length<2));
    function status(message='',error=false) {
        $('status').textContent=message;
        $('status').classList.toggle('lc-error',error);
    }
    function colors(next) {
        const renderer=app.renderer;
        if (!renderer || (!next && !renderer.crystallinityColors)) return;
        renderer.crystallinityColors=next;
        renderer.setAtomColorScaleColors(renderer.atomColorScaleColors);
    }
    let inspection=0, inspected=-1;
    async function inspect() {
        if (!$('shells').open || idx()===inspected) return;
        if (!validSource()) { $('ranks').textContent='Choose the loaded trajectory first.';return; }
        const frame=idx(), check=++inspection;
        inspected=frame;
        $('ranks').textContent='Reading distances…';
        try {
            const {radii,gaps}=await request({inspect:true,frame});
            if (check!==inspection || frame!==idx()) return;
            $('ranks').innerHTML='<table><thead><tr><th>k</th><th>r / Å</th><th>Gap / Å</th></tr></thead><tbody>'+
                radii.map((r,i)=>'<tr><td>'+(i+1)+'</td><td>'+fmt(r)+'</td><td>'+fmt(gaps[i])+'</td></tr>').join('')+'</tbody></table>';
        } catch(e) {
            if (check===inspection) { $('ranks').textContent=e.message; inspected=-1; }
        }
    }
    $('shells').ontoggle=inspect;
    $('rdf').onclick=()=>app.openEditorRoute('rdf');
    function reset() {
        inspected=-1; inspection++; $('shells').open=false; $('ranks').textContent='';
        job++; active=false; pending=null; row=null; series=[]; revision=null; cache.clear();
        busy=false; $('run').textContent='Run trajectory';$('frame').disabled=false;
        if (drag && plot.hasPointerCapture(drag.id)) plot.releasePointerCapture(drag.id);
        drag=null; bins=null; place(false);
        $('result').hidden=true; colors(null); status();
    }
    function configure(defaults=false) {
        const method=value('method'), nb=value('neighbors'), ptm=method==='ptm';
        $('bond').hidden=ptm;
        $('k-field').hidden=nb!=='nearest';
        $('cut-field').hidden=nb!=='cutoff';
        $('help').textContent=methods[method];
        if (defaults) {
            const [lo,hi]=({ptm:[0,.3],coherence:[-.1,1],steinhardt:[0,.7]})[method] || [.14,.53];
            $('low').value=lo; $('high').value=hi;
        }
        const absent=ptm && caps?.mdapy===false;
        $('frame').disabled=absent||busy; $('run').disabled=absent;
        if (absent) status('PTM requires mdapy 2.2.1.'+
            ' Use a Python installation with the crystallinity extra.',true);
    }
    function render() {
        if (!row || row.frame!==idx()) return;
        $('result').hidden=false;
        $('label').textContent=options.method==='ptm'?'Mean RMSD':'Mean score';
        $('count').textContent=row.valid+' / '+row.n+' atoms';
        $('mean').textContent=fmt(row.mean);
        $('quartiles').textContent='Q₁ '+fmt(row.q25)+' · Q₃ '+fmt(row.q75);
        $('note').textContent=[row.ties ? 'Equal distances at '+row.ties+' sites. Tied neighbors share weight.' : '',
            options.neighbors==='nearest' && options.method!=='ptm'
                ? 'A partial neighbor shell can cause abrupt jumps. Check k against the shell gaps (12 for close-packed FCC/HCP).' : '',
            row.n-row.valid ? (row.n-row.valid)+' unavailable sites excluded.' : ''].filter(Boolean).join(' ');
        $('index').textContent='Frame '+(idx()+1)+' / '+length();
        $('population').textContent=row.valid+' atoms';
        $('hist').dataset.metric=options.method==='ptm'?'RMSD':'Score';
        $('title').textContent='Local crystallinity · '+$('hist').dataset.metric+' '+fmt(row.mean);
        $('charts').classList.toggle('lc-single',series.length<2);
        $('ramp').style.transform=options.method==='ptm'?'scaleX(-1)':'';
        $('atoms').disabled=busy;
        $('save').disabled=busy;
        $('series').hidden=series.length<2;

        $('frames').disabled=busy;
        const lo=number('low'),hi=number('high');
        if (!(lo<hi)) {
            bins=null;
            draw($('hist'));
            if (series.length>1) timeline($('plot'),series,idx());
            colors(null);status('High must exceed Low.',true);return;
        }
        if (!busy) status();
        bins=new Uint32Array(32);
        let clippedLow=0, clippedHigh=0;
        const codes=row.values.map(v=>{
            if (v===null) return '#93989e';
            if (v<lo) clippedLow++;
            if (v>hi) clippedHigh++;
            const u=Math.min(1,Math.max(0,(v-lo)/(hi-lo)));
            bins[Math.min(bins.length-1,Math.floor(u*bins.length))]++;
            return tint(u,options.method==='ptm');
        });
        if (clippedLow || clippedHigh)
            $('note').textContent += ' Outside color range: '+clippedLow+' below, '+clippedHigh+' above.';
        paint();
        colors($('color').checked ? codes : null);
    }
    function validSource() {
        return (!app.state.displayedTimelineSource || app.state.displayedTimelineSource==='loaded')
            && !app.state.isRelaxing && !app.state.atoms?.metadata?.is_relaxing;
    }
    function fail(e) { reset(); status(e.message||String(e),true); }
    function syncFrame() {
        if ($('shells').open) void inspect();
        if (!active) return;
        if (!validSource()) {reset(); return;}
        const f=idx(), token=job;
        if (row?.frame===f) return;
        if (pending?.frame===f) return pending.task;
        const work={frame:f};
        pending=work;
        work.task=(async()=>{
            try {
                let local=cache.get(f);
                if (!local) {
                    // Keep the captured timeline mounted, but never show an old
                    // frame's scores, histogram or colors on the new geometry.
                    row=null;bins=null;colors(null);
                    for (const id of ['mean','count','quartiles','population','note'])
                        $(id).textContent='';
                    $('index').textContent='Frame '+(f+1)+' / '+length();
                    $('title').textContent='Local crystallinity · Loading frame '+(f+1)+'…';
                    $('atoms').disabled=$('save').disabled=$('frames').disabled=true;
                    draw($('hist'));$('hist').title='';
                    if (series.length>1) timeline($('plot'),series,f);
                    const result=await request({options,frames:[f],revision});
                    if (job!==token || pending!==work || idx()!==f) return;
                    revision=result.revision;
                    local=result.frames[0];cache.set(f,local);
                    if (cache.size>Math.max(1,Math.min(48,Math.floor(150000/local.n))))
                        cache.delete(cache.keys().next().value);
                }
                if (local.n!==app.state.atoms.positions.length) throw Error('Frame mismatch. Recalculate.');
                row=local;render();
            } catch(e) { if (token===job && work===pending) fail(e); }
            finally { if (work===pending) pending=null; }
        })();
        return work.task;
    }
    async function run(all=false) {
        if (busy) {reset();return;}
        reset();
        if (!validSource() || app.transform?.mode!=='IDLE') {
            status('Finish the edit and choose the loaded trajectory first.',true);return;
        }
        if (!app.state.atoms?.positions?.length) {status('Open a periodic structure first.',true);return;}
        const token=job;
        options={method:value('method')};
        if (options.method!=='ptm') {
            options.degree=number('degree'); options.neighbors=value('neighbors');
            if (options.neighbors==='nearest') options.k=number('k');
            if (options.neighbors==='cutoff') options.cutoff=number('cutoff');
        }
        active=true;busy=true;$('frame').disabled=true;$('run').textContent='Cancel';
        status('Computing local order…');
        await syncFrame();
        if (token!==job) return;
        try {
            if (all) {
                const n=length(), rows=[];
                const detail=n<=48 && n*app.state.atoms.positions.length<=150000;
                for (let i=0;i<n;i+=16) {
                    status('Analyzing '+i+' / '+n+' frames…');
                    const frames=Array.from({length:Math.min(16,n-i)},(_,j)=>i+j);
                    const result=await request({options,frames,revision,detail});
                    if (token!==job) return;
                    for (const entry of result.frames) {
                        if (detail) cache.set(entry.frame,entry);
                        const {frame,n,valid,ties,mean,q25,median,q75}=entry;
                        rows.push({frame,n,valid,ties,mean,q25,median,q75});
                    }
                }
                series=rows;
            }
            busy=false;configure();$('run').textContent='Run trajectory';status();render();
            if (series.length>1) place(true);
        } catch(e) { if (token===job) fail(e); }
    }
    function csv(atoms) {
        if (!row || row.frame!==idx()) return;
        const names=Object.keys(options), meta=Object.values(options);
        const headers=atoms ? ['frame','atom','score','directions','shell_tie','ptm_type']
            : ['frame','n','valid','ties','mean','q25','median','q75'];
        const records=atoms?row.values.map((v,i)=>[row.frame,i,v,row.counts?.[i],Number(row.tied[i]),
            row.templates ? (['unmatched','FCC','HCP','BCC'][row.templates[i]]||'unknown'):''])
            :(series.length?series:[row]).map(r=>headers.map(key=>r[key]));
        const contents=[names.concat(headers).join(','),...records.map(r=>meta.concat(r).join(','))].join('\n')+'\n';
        const a=document.createElement('a');
        a.href=URL.createObjectURL(new Blob([contents],{type:'text/csv'}));
        a.download='crystallinity-'+(atoms?'atoms-'+row.frame:'frames')+'.csv';
        a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    }
    const plot=$('plot');
    let drag=null;
    function jump(i) {
        if (series.length<2) return;
        const next=Math.max(0,Math.min(series.length-1,i));
        if (app.state.trajectoryTimer) void app.stopPlayback();
        app.queueFrameLoad(next,'loaded');
    }
    function scrub(e) {
        const box=plot.getBoundingClientRect();
        const u=(e.clientX-box.left-left)/Math.max(1,box.width-left-right);
        const frame=Math.round(Math.max(0,Math.min(1,u))*(series.length-1));
        if (drag?.last===frame) return;
        if (drag) drag.last=frame;
        jump(frame);
    }
    plot.onpointerdown=e=>{
        if (e.button!==0 || drag || series.length<2) return;
        e.preventDefault();
        plot.focus({preventScroll:true});
        plot.setPointerCapture(e.pointerId);
        drag={id:e.pointerId};
        scrub(e);
    };
    plot.onpointermove=e=>{ if (e.pointerId===drag?.id) scrub(e); };
    plot.onpointerup=e=>{
        if (e.pointerId!==drag?.id) return;
        scrub(e);
        drag=null;
        plot.releasePointerCapture(e.pointerId);
    };
    plot.onpointercancel=plot.onlostpointercapture=e=>{if (e.pointerId===drag?.id) drag=null;};
    // Assistive and tutorial clicks have no preceding pointer sequence.
    plot.onclick=e=>{if (e.detail===0) scrub(e);};
    plot.onkeydown=e=>{
        const frame=app.pendingFrameIndex ?? idx();
        const keys={ArrowLeft:frame-1,ArrowRight:frame+1,Home:0,End:series.length-1};
        if (!Object.hasOwn(keys,e.key)) return;
        e.preventDefault();e.stopPropagation();jump(keys[e.key]);
    };
    $('clear').onclick=()=>{reset();configure();};
    $('frame').onclick=()=>run(false);
    $('run').onclick=()=>run(true);
    $('atoms').onclick=()=>csv(true);
    $('frames').onclick=()=>csv(false);
    for (const id of ['method','neighbors','k','degree','cutoff']) $(id).onchange=()=>{reset();configure(id==='method');};
    for (const id of ['low','high','color']) $(id).onchange=render;

    let checked=false;
    const panel=root.closest('details');
    function check() {
        if (checked || !panel.open || !app.sessionId) return;
        checked=true;
        request({capabilities:true}).then(reply=>{caps=reply;configure();}).catch(()=>{checked=false;});
    }
    panel.addEventListener('toggle',check);
    configure();
    return {run,clear:reset,syncFrame,check,get current(){return row;},get series(){return series;}};
}

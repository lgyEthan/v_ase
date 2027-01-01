const el = id => document.getElementById(id);
const units = ['metal','real','si','cgs','electron','micro','nano','lj'];
const options = values => values.map(v=>'<option>'+v+'</option>').join('');
const physical = u => units.includes(u) && u !== 'lj';

export async function probeLammps(file) {
    if (!file?.slice || !file.size) return {};
    const header = await file.slice(0,65536).text().catch(()=>'');
    if (/^ITEM: TIMESTEP\s*$/m.test(header) && /^ITEM: ATOMS /m.test(header)) {
        return {dump:true, unit:header.match(/^ITEM: UNITS\s+(\w+)/m)?.[1]};
    }
    return {data:/^\s*\d+\s+atoms\b/m.test(header) && /^\s*\d+\s+atom types\b/m.test(header)
        && (/^\s*Atoms\s*(?:#.*)?$/m.test(header) || /^\s*(?:Masses|Atom Type Labels|Pair Coeffs)\s*$/m.test(header))};
}

export async function matchFiles(files) {
    const kinds=await Promise.all(files.map(probeLammps));
    if (!kinds.some(k=>k.dump) || !kinds.some(k=>k.data)) return null;
    return {dump:files[kinds.findIndex(k=>k.dump)], data:files[kinds.findIndex(k=>k.data)]};
}

export function setupReader(app,file,probe,paired) {
    const reader=el('open-file-format'), group=reader.closest('div');
    if (probe.dump) reader.value='lammpstrj';
    if (probe.data) {
        if (![...reader.options].some(o=>o.value==='lammps-data')) reader.add(new Option('LAMMPS data','lammps-data'));
        reader.value='lammps-data';
    }
    if (probe.data && app.state.atoms?.metadata?.lammps_dump) {
        const modes=document.querySelector('.open-file-modes');
        modes.querySelector('legend').insertAdjacentHTML('afterend','<label class="open-file-mode"><input type="radio" name="open-file-mode" value="lammps"><span><strong>Attach LAMMPS data</strong><small id="lm-attach-hint"></small></span></label>');
        el('lm-attach-hint').textContent='Review types, masses and static topology for '+(app.workspaceDocumentTitle() || 'this trajectory')+'.';
        modes.querySelector('[value=lammps]').checked=true;
    }
    group.nextElementSibling.insertAdjacentHTML('afterend',`<section id="lm-open" hidden>
        <strong>LAMMPS settings</strong>
        <label>Unit style <select id="lm-unit"><option value="">Read from file</option>${options(units)}</select></label>
        <label>Data file <button type="button" class="btn" id="lm-browse">Browse…</button></label>
        <span id="lm-pair"></span><input type="file" id="lm-file" hidden>
        <small>You can also drop a data file into the viewport later.</small>
    </section>`);
    if (units.includes(probe.unit)) el('lm-unit').options[0].textContent+=' · '+probe.unit;
    function choose(f) {
        paired=f;
        el('lm-pair').textContent=f?.name || 'None (optional)';
        el('lm-browse').textContent=f ? 'Remove' : 'Browse…';
    }
    choose(paired);
    el('lm-browse').onclick=()=>paired ? choose(null) : el('lm-file').click();
    el('lm-file').onchange=e=>choose(e.target.files[0]);
    function sync(){
        const mode=document.querySelector('[name=open-file-mode]:checked')?.value;
        el('lm-open').hidden=reader.value!=='lammpstrj' || !['replace','new-tab',undefined].includes(mode);
    }
    reader.addEventListener('change',sync);
    return {sync,paired:()=>el('lm-open').hidden ? null : paired,format:()=>reader.value==='lammpstrj' && el('lm-unit').value ? 'lammpstrj:'+el('lm-unit').value : reader.value};
}

export function syncLammps(app,meta) {
    const active=!!meta.lammps_dump;
    const btn=el('btn-lammps');
    if (!btn) return;
    btn.hidden=!active;
    btn.onclick=()=>settings(app);
    const select=el('rdf-group');
    if (!select) return;
    select.querySelector('[value=type]').disabled=!app.state.atoms?.lammps_types?.length;
    if (!active && select.value==='type') select.value='label';
    const reduced=meta.lammps_units==='lj';
    document.querySelector('label[for=rdf-cutoff]').textContent=reduced?'Cutoff / σ':'Cutoff / Å';
    el('rdf-lm-fix').hidden=!active || physical(meta.lammps_units) || reduced;
    el('rdf-lm-settings').onclick=()=>settings(app);
    // Unit changes also refresh the RDF cache. The preview must not open
    // while that operation is still isolating the editor from input.
    el('rdf-lm-apply').onclick=()=>{
        if (app.lammpsUnitsTask) return app.lammpsUnitsTask;
        app.lammpsUnitsTask=changeUnits().finally(()=>{app.lammpsUnitsTask=null;});
        return app.lammpsUnitsTask;
    };
    async function changeUnits() {
        const unit=el('rdf-lm-unit').value;
        if (!unit) return;
        try {
            const preview=await app.api.jsonPost('/api/lammps/preview/{session_id}',{units:unit});
            if (preview.warnings.length) return settings(app,null,unit);
            await applyLammps(app,{units:unit,identity:preview.identity});
            await app.calculateRdf();
        } catch(e){app.toast(e.message,'error');}
    }
    let note=el('lm-notice');
    const missing=[meta.lammps_unknown?'Elements':'',meta.lammps_units==='unknown'?'unit style':''].filter(Boolean);
    if (!active || !missing.length || app.lmDismissed || document.body.classList.contains('tutorial-running')) note?.remove();
    else {
        if (!note) {
            note=document.createElement('aside'); note.id='lm-notice';
            note.innerHTML='<span></span><button class="btn">LAMMPS settings…</button><button class="btn">Dismiss</button>';
            const [open,dismiss]=note.querySelectorAll('button');
            open.onclick=()=>settings(app);
            dismiss.onclick=()=>{app.lmDismissed=true;note.remove();};
            el('app-viewport').append(note);
        }
        note.firstChild.textContent='LAMMPS · '+missing.join(' and ')+' missing. Drop a data file or set them here.';
    }
    if (active) {
        let pending;
        try { pending=window.parent.__vaseLammps?.get(app.sessionId); }
        catch { return; } // An embedded editor may have a cross-origin parent.
        if (pending) {
            window.parent.__vaseLammps.delete(app.sessionId);
            setTimeout(()=>settings(app,pending),100);
        }
    }
}

export async function applyLammps(app,body) {
    await app.settleScientificMutations();
    const resume=!!app.state.trajectoryTimer;
    await app.stopPlayback();
    await app.frameCommitTask;
    try {
    const data=await app.api.jsonPost('/api/lammps/apply/{session_id}',body);
    app.clearRdfFrameCache();
    app.setAtomsData(data,{preserveDisplay:true,clearSelection:false,refreshRdf:false});
    app.updateProjectDirtyState();
    if (app.state.activeAnalysisPlot==='rdf' && body.units!=='unknown') await app.calculateRdf({quiet:true}).catch(e=>app.toast(e.message,'warning'));
    } finally { if (resume&&!app.state.trajectoryTimer) app.togglePlayback(); }
}

export async function settings(app,file=null,chosen=null) {
    if (el('lm-settings')?.open) return;
    el('lm-settings')?.remove();
    const playing=!!app.state.trajectoryTimer;
    app.stopPlayback();
    const d=document.createElement('dialog');
    d.id='lm-settings';
    d.setAttribute('aria-labelledby','lm-title');
    d.innerHTML=`<header><div><h2 id="lm-title">LAMMPS trajectory settings</h2><div id="lm-trajectory"></div></div><button class="btn" id="lm-cancel-x" aria-label="Close">×</button></header>
      <main>
      <div class="lm-row lm-file"><b>Data file</b><span id="lm-name"></span>
        <button class="btn" id="lm-change">Change…</button><button class="btn" id="lm-detach">Detach</button></div>
      <input type="file" hidden id="lm-choose">
      <div class="lm-row"><label>Unit style <select id="lm-units"><option value="unknown">Unknown</option>${options(units)}</select></label>
        <label>Atom style <select id="lm-style"><option value="auto">Auto detect</option>${options(['atomic','charge','molecular','full','bond','angle'])}</select></label>
        <button id="lm-script" class="btn" title="Literal directives only. Scripts are never run.">Read input…</button><input type="file" hidden id="lm-input"></div>
      <div id="lm-validation" role="status"></div><div id="lm-alert" role="alert"></div>
      <section><h3>Atom types</h3><div class="lm-table"><table><thead><tr><th>Type</th><th>Count</th><th>Element</th><th>Label</th><th id="lm-mass-col">Mass</th><th>ASE mass (u)</th><th>Source</th></tr></thead><tbody id="lm-rows"></tbody></table></div>
      <p id="lm-custom"></p></section>
      <fieldset><legend>Import properties</legend>
      ${Object.entries({masses:'Atomic masses',types:'Atom types and elements',charges:'Atomic charges',molecules:'Molecule IDs',bonds:'Static bond topology'}).map(([k,v])=>'<label><input type="checkbox" value="'+k+'">'+v+'</label>').join('')}
      </fieldset>
      <small>Dump values take priority. Static bonds are stored by ID, separately from distance-based display bonds. Check that the topology stays valid.</small>
      <label id="lm-ack" hidden><input type="checkbox"> I have reviewed the warnings</label></main>
      <div class="lm-actions"><button class="btn" id="lm-restore">Restore settings</button><button class="btn" id="lm-cancel">Cancel</button><button class="btn primary" id="lm-apply" disabled>Apply</button></div>`;
    document.body.append(d);
    d.showModal();
    const close=()=>{ d.close(); d.remove(); };
    d.onclose=()=>{
        d.remove();
        if (playing && app.sessionId===original && !app.state.trajectoryTimer && !el('lm-settings')) app.togglePlayback();
    };
    el('lm-cancel-x').onclick=el('lm-cancel').onclick=close;
    const request={mapping:{}};
    if (chosen) request.units=chosen;
    const boxes=[...d.querySelectorAll('fieldset input')],ack=el('lm-ack').firstChild,save=el('lm-apply');
    const report=e=>{if (d.open) el('lm-alert').textContent=e.message;};
    const original=app.sessionId;
    let serial=0;
    function render(r) {
        const ko=document.documentElement.lang==='ko';
        request.identity=r.identity;
        el('lm-trajectory').textContent=(app.workspaceDocumentTitle() || 'Trajectory')+' · '+r.atoms+' atoms · '+r.frames+' frames';
        el('lm-name').textContent=r.name?r.name+' · '+r.data_atoms+' atoms':'None (optional)';
        el('lm-detach').disabled=!r.name;
        el('lm-units').value=r.units;
        el('lm-style').value=r.style;
        el('lm-mass-col').textContent=r.physical?'Mass (u)':r.units==='lj'?'Mass / m₀':'Mass (native)';
        el('lm-validation').classList.toggle('matched',!!(r.name && r.matched));
        el('lm-validation').textContent=r.name && r.matched ? (ko?'✓ '+r.frames+'개 프레임에서 원자 '+r.atoms+'개의 ID와 type이 모두 일치합니다.':'✓ All '+r.atoms+' atom IDs and types matched across '+r.frames+' frames.') : 'Type assignments apply to all frames.';
        el('lm-alert').textContent=r.warnings.join(' ');
        el('lm-ack').hidden=!r.warnings.length;ack.checked=false;
        const tbody=el('lm-rows');tbody.replaceChildren();
        function showCustom() {
            const custom=[...tbody.rows].filter(row=>row.querySelector('.custom')).map(row=>row.cells[0].textContent);
            el('lm-custom').textContent=custom.length?(ko?'Type '+custom.join(', ')+'의 질량은 ASE 기준값과 다릅니다. 원소를 바꿔도 입력 질량은 유지됩니다.':'Custom mass · Type '+custom.join(', ')+'. Changing the element keeps the simulation mass.') : '';
        }
        for(const row of r.table) {
            const tr=tbody.insertRow(),k=row.type;
            const patch=()=>request.mapping[k]??={};
            tr.insertCell().textContent=k;tr.insertCell().textContent=row.count;
            const elem=document.createElement('select');
            elem.add(new Option('Unknown','X'));
            for(const symbol of Object.keys(r.elements)) elem.add(new Option(symbol,symbol));
            elem.value=row.element;elem.setAttribute('aria-label','Type '+k+' element');tr.insertCell().append(elem);
            const label=document.createElement('input');label.value=row.label;label.maxLength=100;
            label.setAttribute('aria-label','Type '+k+' label');label.oninput=()=>patch().label=label.value;tr.insertCell().append(label);
            const mass=document.createElement('input');mass.type='number';mass.step='any';mass.placeholder=row.variable?'Varies':'—';
            if(row.mass!=null && !row.variable) mass.value=Number(row.mass.toPrecision(10));
            mass.setAttribute('aria-label','Type '+k+' mass');
            const m=tr.insertCell();m.append(mass);
            const ref=tr.insertCell(),source=tr.insertCell();
            source.textContent=({element:'Explicit',type_label:'Type label',mass_comment:'Masses comment',mass_inferred:'Mass estimate',user:'User assigned',potential:'Input mapping',unknown:'Unknown'})[row.source];
            const reset=document.createElement('button');reset.textContent='Reset';reset.title='Reset to ASE mass';reset.setAttribute('aria-label','Reset to ASE mass');reset.className='lm-reset';m.append(reset);
            function update(notify=true) {
                const refMass=r.elements[elem.value];
                ref.textContent=refMass??'—';reset.disabled=!r.physical || !refMass;
                mass.classList.toggle('custom',!!(r.physical && refMass && mass.value && Math.abs(+mass.value-refMass)>Math.max(.005,.001*refMass)));
                if (notify) showCustom();
            }
            update(false);

            elem.onchange=()=>{patch().element=elem.value;source.textContent='User assigned';update();};
            mass.oninput=()=>{patch().mass=mass.value===''?null:Number(mass.value);patch().reset=false;update();};
            reset.onclick=()=>{mass.value=r.elements[elem.value];patch().mass=Number(mass.value);patch().reset=false;update();};
        }
        showCustom();
        for (const box of boxes) {
            box.disabled=!['masses','types'].includes(box.value) && (!r.matched || !r[box.value]);
            box.checked=!box.disabled && r.properties.includes(box.value);
        }
        save.textContent=ko?r.frames+'개 프레임에 적용':'Apply to all '+r.frames+' frames';save.disabled=false;
    }
    async function refresh(){
        const ticket=++serial;
        el('lm-validation').classList.remove('matched');
        save.disabled=true;el('lm-alert').textContent='';el('lm-validation').textContent='Checking frames…';
        try{
            const result=await app.api.jsonPost('/api/lammps/preview/{session_id}',request);
            if(d.open && ticket===serial) render(result);
        }catch(e){if(d.open&&ticket===serial){report(e);el('lm-validation').textContent='';}}
    }
    async function attach(f) {
        const text=await f.text();if(!d.open)return;
        request.data=text;request.name=f.name;request.detach=false;
        delete request.properties;request.atom_style='auto';await refresh();
    }
    el('lm-change').onclick=()=>el('lm-choose').click();
    el('lm-choose').onchange=e=>{if(e.target.files[0]) attach(e.target.files[0]).catch(report);};
    el('lm-script').onclick=()=>el('lm-input').click();
    el('lm-input').onchange=async e=>{if(e.target.files[0]) {request.input=await e.target.files[0].text();await refresh();}};
    el('lm-detach').onclick=()=>{delete request.data;delete request.input;delete request.properties;request.detach=true;refresh();};
    el('lm-restore').onclick=()=>{for(const k of Object.keys(request)) delete request[k];request.mapping={};refresh();};
    el('lm-units').onchange=e=>{request.units=e.target.value;refresh();};
    el('lm-style').onchange=e=>{request.atom_style=e.target.value;refresh();};
    for(const box of boxes) box.onchange=()=>{request.properties=boxes.filter(b=>b.checked).map(b=>b.value);refresh();};
    save.onclick=async()=>{
        if(!el('lm-ack').hidden && !ack.checked) {ack.focus();return;}
        if(app.sessionId!==original) return close();
        save.disabled=true;
        try {await applyLammps(app,{...request,confirm:ack.checked});close();}
        catch(e){report(e);save.disabled=false;}
    };
    if(file) await attach(file).catch(report);else await refresh();
}

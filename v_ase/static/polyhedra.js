// GUI and typed tools share the same explicit coordination rules.
const clone = value => JSON.parse(JSON.stringify(value));
const styleFields = new Set(['name','color','opacity','showFaces','showEdges','edgeColor','edgeRadius']);
const geometryRules = rules => (rules || []).map(rule => Object.fromEntries(Object.entries(rule).filter(([key])=>!styleFields.has(key))));
const bondSettings = d => Object.fromEntries(['bondMode','bondCutoffScale','pairwiseBondCutoffs','pairwiseBondRanges','manualBondPairs','showPeriodicBonds'].map(key=>[key,d[key]]));
const signature = app => JSON.stringify([app.polyhedraRuntime.generation,geometryRules(app.state.display.polyhedraRules),
    Boolean(app.state.display.polyhedraBondedOnly),app.state.display.polyhedraBondedOnly ? [bondSettings(app.state.display),app.renderer.atomsData?.constraints?.hookean] : null,app.renderer.atomsData?.symbols]);
const input = id => document.getElementById(`poly-${id}`);
const parsedNumbers = text => text.trim().split(/[\s,]+/).filter(Boolean).map(value => {
    if (!/^\d+$/.test(value)) throw new Error('Atom indices must be nonnegative integers separated by commas.');
    return Number(value);
});
function selector(kind,value) {
    if (value.trim()==='*') return {};
    return {[kind]:kind==='indices' ? parsedNumbers(value) : value.split(',').map(x=>x.trim()).filter(Boolean)};
}
function selectorText(value={}) {
    const entries=Object.entries(value);
    return entries.length ? [entries[0][0],entries[0][1].join(', ')] : ['elements','*'];
}
const methodNotes = {
    distance:'Include ligand images within the chosen distance range.',
    covalent:'Multiply the sum of the two covalent radii by this factor for each pair. Check the shell against the listed distances.',
    crystalnn:'Neutral-site CrystalNN chooses the most likely coordination before ligand filtering. Open surface cells may be unresolved.',
    voronoi:'Keep neighbors whose shared face subtends at least this fraction of the largest solid angle. Zero keeps all faces.',
    exact:'Identify the center by index and enter each vertex with its periodic image below.'
};
const issues = {
    'center-outside-hull':'The center lies outside the hull.',
    'nonvertex-neighbors':'Some neighbors are not hull vertices.',
    'coincident-ligands':'Coincident ligands were counted once.',
    'open-voronoi-cell':'The Voronoi cell is open. Try a distance cutoff.',
    'unresolved-voronoi-cell':'A closed Voronoi cell could not be verified. Try a distance cutoff.',
    'coordination-outside-range':'The ligand count is outside this rule’s coordination range.',
    'bonded-neighbors-outside-range':'Too few or too many ligands remain after bond filtering.',
    'planar-disabled':'Allow planar coordination to show this site.',
    'collinear-or-coincident':'These sites do not enclose an area.',
    'numerically-degenerate':'The hull is numerically degenerate.'
};
const methodFields = () => {
    const method=input('method').value;
    for (const [id,show] of Object.entries({min:['distance','covalent'].includes(method),
        max:method==='distance',scale:method==='covalent',tolerance:method==='voronoi'})) {
        input(id).closest('.prop-row').hidden=!show;
    }
    input('vertices').hidden=method!=='exact';
    input('vertices').open=method==='exact';
    input('method-note').textContent=methodNotes[method];
};
const siteRows = data => [...data.polyhedra,...data.diagnostics];
const warningText = row => (row.warnings || [row.status]).map(w=>issues[w]||w).join(' ');
function displaySite(data) {
    const row=siteRows(data)[input('site').selectedIndex];
    if (!row) return;
    const measure=input('measurements');
    measure.replaceChildren();
    const add=(name,value)=>{
        const key=document.createElement('dt'), val=document.createElement('dd');
        key.textContent=name;val.textContent=value??'—';measure.append(key,val);
    };
    input('warning').textContent=warningText(row);
    input('warning').hidden=!input('warning').textContent;
    if (row.cnWeights) {
        add('CrystalNN before filters',row.crystalCN);
        add('CN weights',Object.entries(row.cnWeights).map(([k,v])=>k+' · '+(100*v).toFixed(1)+'%').join(', '));
    }
    if (row.voronoiCN!=null) add('Voronoi faces',row.voronoiCN);
    add('Neighbors (CN)',row.neighborCount);
    add('Hull vertices',row.hullVertexCount);
    const list=input('neighbors');
    list.textContent='';
    list.parentElement.hidden=!row.vertices;
    if (!row.vertices) return;
    const fmt=(x,suffix='')=>x==null?'—':Number(x.toPrecision(7))+suffix;
    add('Center in hull',row.centerInside?'Yes':'No');
    add('Volume',fmt(row.volume,' Å³'));
    add(row.rank===2?'Polygon area':'Surface area',fmt(row.area,' Å²'));
    add('Mean distance',fmt(row.meanBondLength,' Å'));
    add('Distortion index',fmt(row.distortionIndex));
    add('Reference',row.referenceShape);
    add('Quadratic elongation',fmt(row.quadraticElongation));
    add('Bond-angle variance',fmt(row.bondAngleVariance,' °²'));
    const counts=row.sharingCounts;
    add('Corner / edge / face',['corner','edge','face'].map(k=>counts[k]||0).join(' / '));
    if(counts.other)add('Other overlaps',counts.other);
    const sites=new Set(row.faces.flat());
    list.textContent=[
        ...row.vertices.map((v,i)=>v.element+' #'+v.index+' ['+v.cellOffset.join(' ')+'] · '+fmt(v.distance,' Å')+(sites.has(i)?'':' · nonvertex')),
        ...row.sharing.map(x=>x.kind+' · #'+x.center+' ['+x.cellOffset.join(' ')+'] · '+x.ruleId)
    ].join('\n');
}
function siteCSV(data) {
    const fields=['center','centerLabel','ruleId','method','status','neighborCount','hullVertexCount','centerInside',
        'duplicateVertexCount','volume','area','meanBondLength','minBondLength','maxBondLength','distortionIndex',
        'referenceShape','quadraticElongation','bondAngleVariance','crystalCN','voronoiCN'];
    const units={volume:'_A3',area:'_A2',meanBondLength:'_A',minBondLength:'_A',maxBondLength:'_A',bondAngleVariance:'_deg2'};
    const kinds=['corner','edge','face','other'];
    const header=['frame',...fields.map(k=>k+(units[k]||'')),...kinds,'warnings','cnWeights','ligands','sharing','rule','bondedOnly'];
    const csv=x=>{
        let value=String(x??'');
        if (typeof x==='string' && /^\s*[=+@-]/.test(value)) value="'"+value;
        return '"'+value.replaceAll('"','""')+'"';
    };
    const rules=new Map(data.rules.map(rule=>[rule.id,JSON.stringify(rule)]));
    const lines=siteRows(data).map(r=>[data.frame,...fields.map(k=>r[k]),...kinds.map(k=>r.sharingCounts?.[k]??(r.vertices?0:null)),
        r.warnings?.join('|'),JSON.stringify(r.cnWeights),JSON.stringify(r.vertices),JSON.stringify(r.sharing),
        rules.get(r.ruleId),data.bondedOnly].map(csv).join(','));
    return [header.join(','),...lines,''].join('\r\n');
}
function updateSites(data) {
    const select=input('site'), previous=select.value, rows=siteRows(data);
    input('results').hidden=!rows.length;
    const flagged=data.polyhedra.filter(r=>r.warnings.length).length;
    const unresolved=data.diagnostics.filter(r=>r.neighborCount==null).length;
    input('alert').dataset.issues=flagged||unresolved?'1':'';
    input('alert').hidden=!flagged&&!unresolved;
    input('alert').textContent=[flagged?flagged+' hulls with warnings':'', unresolved?unresolved+' unresolved cells':'',
        'Check Site analysis.'].filter(Boolean).join(' · ');
    const names=new Map(data.rules.map(r=>[r.id,r.name||r.id]));
    select.replaceChildren(...rows.map(r=>new Option((r.warnings?.length||!r.vertices?'⚠ ':'')+
        r.centerLabel+' #'+r.center+' · '+names.get(r.ruleId), JSON.stringify([r.ruleId,r.center]))));
    if (previous) select.value=previous;
    if (select.selectedIndex<0) select.selectedIndex=0;
    displaySite(data);
}

export function installPolyhedra(App) {
    const proto=App.prototype;
    proto.ensurePolyhedra = function () {
        if (this.polyhedraRuntime) return;
        this.polyhedraRuntime={generation:0,key:null,data:null,pending:null,timer:null,error:null,wasEnabled:false};
        this.renderer.onPolyhedraChange=kind=>{
            if (kind!=='display') {
                this.polyhedraRuntime.generation++;
                this.polyhedraRuntime.preview=kind==='preview';
                if(this.renderer.polyhedraSelectionGroup)this.renderer.polyhedraSelectionGroup.visible=false;
                this.renderer.polyhedraDataValid=false;
                this.renderer.polyhedraRendered=[];
            }
            this.schedulePolyhedra();
        };
        this.renderer.preparePolyhedraCapture=async()=>{
            for(let retry=0;retry<4;retry++) {
                await this.refreshPolyhedra();
                if(!this.state.display.showPolyhedra || this.polyhedraRuntime.key===signature(this))return;
            }
            throw new Error('The geometry keeps changing. Pause playback or finish the edit before rendering.');
        };
        for(const id of ['inherit','color','opacity','faces','edges','edge-color','edge-radius']) {
            input(id)?.addEventListener('change',()=>{
                if(id==='color')input('inherit').checked=false;
                const i=(this.state.display.polyhedraRules||[]).findIndex(r=>r.id===this.polyhedraDraft?.id);
                if(i<0)return;
                const opacity=Number(input('opacity').value),radius=Number(input('edge-radius').value);
                if(!Number.isFinite(opacity)||opacity<0||opacity>1||!Number.isFinite(radius)||radius<.001||radius>.3)return;
                const style={color:input('inherit').checked?null:input('color').value,opacity,
                    showFaces:input('faces').checked,showEdges:input('edges').checked,
                    edgeColor:input('edge-color').value,edgeRadius:radius};
                try {this.stylePolyhedra({ruleIds:[this.polyhedraDraft.id],...style},{syncEditor:false});}
                catch(error){this.toast(error.message,'error');this.syncPolyhedraControls(true);}
            });
        }
        input('method')?.addEventListener('change',methodFields);
        input('site')?.addEventListener('change',()=>{if(this.polyhedraRuntime.data)displaySite(this.polyhedraRuntime.data);});
        input('csv')?.addEventListener('click',async()=>{
            try {
                await this.renderer.preparePolyhedraCapture();
                const runtime=this.polyhedraRuntime;
                if(!this.state.display.showPolyhedra||runtime.key!==signature(this)||runtime.error||runtime.preview)
                    throw new Error('Show polyhedra and finish any active edit before exporting.');
                this.downloadBlob(new Blob([siteCSV(runtime.data)],{type:'text/csv'}),'polyhedra-sites.csv','text/csv');
            } catch(error){this.toast(error.message,'error');}
        });
        input('fit')?.addEventListener('click',async()=>{
            try {await this.renderer.preparePolyhedraCapture();this.renderer.fitCameraToStructure();}
            catch(error){this.toast(error.message,'error');}
        });
        input('add')?.addEventListener('click',()=>{
            const ids=new Set((this.state.display.polyhedraRules||[]).map(r=>r.id));
            let n=1;while(ids.has(`coordination-${n}`))n++;
            this.polyhedraDraft={id:`coordination-${n}`,name:`Coordination ${n}`,centers:{elements:[]},
                ligands:{elements:['O']},maxDistance:2.5};
            this.syncPolyhedraControls(true);
        });
        input('rule')?.addEventListener('change',()=>{
            this.polyhedraDraft=clone((this.state.display.polyhedraRules||[]).find(r=>r.id===input('rule').value)||{});
            this.syncPolyhedraControls(true);
        });
        input('selected')?.addEventListener('click',()=>{
            const indices=this.selectedAtomIndices();
            if (!indices.length) {this.toast('Select the intended center atoms first.','warning');return;}
            input('center-kind').value='indices';input('centers').value=indices.join(', ');
        });
        input('apply')?.addEventListener('click',async()=>{
            try {
                const draft=this.polyhedraDraft || {};
                if (!draft.id) throw new Error('Choose Add rule first.');
                if (!input('centers').value.trim()) throw new Error('Enter a center element, label or index, or use selected atoms.');
                const rule={id:draft.id,name:input('name').value.trim(),enabled:input('rule-enabled').checked,
                    centers:selector(input('center-kind').value,input('centers').value),
                    ligands:selector(input('ligand-kind').value,input('ligands').value),
                    method:input('method').value,
                    minCoordination:Number(input('cn-min').value),maxCoordination:Number(input('cn-max').value),
                    periodic:input('periodic').checked,planar:input('planar').checked,
                    showFaces:input('faces').checked,showEdges:input('edges').checked,
                    color:input('inherit').checked ? null : input('color').value,
                    opacity:Number(input('opacity').value),edgeColor:input('edge-color').value,
                    edgeRadius:Number(input('edge-radius').value)};
                if (['distance','covalent'].includes(rule.method))rule.minDistance=Number(input('min').value);
                if (rule.method==='distance')rule.maxDistance=Number(input('max').value);
                if (rule.method==='covalent')rule.radiusScale=Number(input('scale').value);
                if (rule.method==='voronoi')rule.voronoiTolerance=Number(input('tolerance').value);
                if (rule.method==='exact') {
                    const exact=input('exact').value.trim();
                    if (!exact)throw new Error('Enter the vertex indices and periodic shifts.');
                    if (rule.centers.indices?.length!==1) throw new Error('Exact vertices require one center chosen by atom index.');
                    const vertices=exact.split('\n').filter(x=>x.trim()).map(line=>{
                        const values=line.trim().split(/[\s,]+/);
                        if (![1,4].includes(values.length)||values.some(x=>! /^-?\d+$/.test(x))) throw new Error('Each exact vertex line is: atom_index shift_x shift_y shift_z.');
                        return {index:Number(values[0]),cellOffset:values.length===4 ? values.slice(1).map(Number) : [0,0,0]};
                    });
                    rule.explicit=[{center:rule.centers.indices[0],vertices}];
                }
                const rules=clone(this.state.display.polyhedraRules||[]);
                const i=rules.findIndex(r=>r.id===rule.id);if(i<0)rules.push(rule);else rules[i]=rule;
                await this.configurePolyhedra({rules,enabled:true});
                this.polyhedraDraft=clone(rule);this.syncPolyhedraControls(true);
            } catch(error) {this.toast(error.message,'error');}
        });
        input('remove')?.addEventListener('click',async()=>{
            const id=this.polyhedraDraft?.id;
            if(!id)return;
            try {await this.configurePolyhedra({rules:(this.state.display.polyhedraRules||[]).filter(r=>r.id!==id)});
                this.polyhedraDraft=null;this.syncPolyhedraControls(true);
            } catch(error){this.toast(error.message,'error');}
        });
        input('auto')?.addEventListener('click',async()=>{
            try {await this.configurePolyhedra({automatic:true,enabled:true});}
            catch(error){this.toast(error.message,'error');this.syncPolyhedraControls(true);}
        });
        const help=input('help'),helpToggle=input('help-toggle');
        helpToggle?.addEventListener('click',()=>{
            help.hidden=!help.hidden;helpToggle.setAttribute('aria-expanded',String(!help.hidden));
        });
        for(const node of [help,helpToggle])node?.addEventListener('keydown',event=>{
            if(event.key==='Escape'&&!help.hidden){event.preventDefault();event.stopPropagation();help.hidden=true;helpToggle.setAttribute('aria-expanded','false');helpToggle.focus();}
        });
        for (const [name,key] of [['enabled','enabled'],['bonded-only','bondedOnly'],['atom-mode','atomMode'],['respect','respectVisibility'],['complete','completeLigands'],['center-bonds','showCenterBonds']]) {
            input(name)?.addEventListener('change',async()=>{
                const automatic=name==='enabled'&&input(name).checked&&!(this.state.display.polyhedraRules||[]).length;
                try {await this.configurePolyhedra({[key]:name==='atom-mode'?input(name).value:input(name).checked,...(automatic?{automatic:true}:{})});}
                catch(error){this.toast(error.message,'error');this.syncPolyhedraControls(true);}
            });
        }
        this.schedulePolyhedra();
    };
    proto.syncPolyhedraControls = function (force=false) {
        if (!input('rule')) return;
        const d=this.state.display;
        input('enabled').checked=Boolean(d.showPolyhedra);
        if (input('results')) input('results').hidden=!d.showPolyhedra||!this.renderer.polyhedraDataValid||!this.polyhedraRuntime?.data?.centerCount;
        if (input('alert')) input('alert').hidden=!d.showPolyhedra||!input('alert').dataset.issues;
        input('atom-mode').value=d.polyhedraAtomMode||'all';
        input('respect').checked=d.polyhedraRespectVisibility!==false;
        input('complete').checked=d.polyhedraCompleteLigands!==false;
        input('center-bonds').checked=Boolean(d.polyhedraShowCenterBonds);
        input('bonded-only').checked=Boolean(d.polyhedraBondedOnly);
        input('auto').textContent=(d.polyhedraRules||[]).length?'Replace with automatic rules':'Find neighbors automatically';
        if (!force && document.activeElement?.closest('[data-panel="polyhedra"]')) return;
        const rules=d.polyhedraRules||[];
        const draft=this.polyhedraDraft || rules[0] || null;
        this.polyhedraDraft=draft ? clone(draft):null;
        const listed=[...rules];if(draft&&!listed.some(r=>r.id===draft.id))listed.push(draft);
        input('rule').replaceChildren(...listed.map(r=>new Option(r.name||r.id,r.id)));
        if(draft) input('rule').value=draft.id;
        input('editor').hidden=!draft;
        if(!draft)return;
        input('name').value=draft.name||draft.id;
        input('method').value=draft.method||(draft.explicit?'exact':'distance');
        input('scale').value=draft.radiusScale??1.25;
        input('tolerance').value=draft.voronoiTolerance??0;
        methodFields();
        const center=selectorText(draft.centers), ligand=selectorText(draft.ligands);
        input('center-kind').value=center[0];input('centers').value=center[1];
        input('ligand-kind').value=ligand[0];input('ligands').value=ligand[1];
        for(const [id,key,fallback] of [['min','minDistance',0],['max','maxDistance',2.5],['cn-min','minCoordination',3],['cn-max','maxCoordination',32],['opacity','opacity',.28],['edge-radius','edgeRadius',.025]])input(id).value=draft[key]??fallback;
        for(const [id,key] of [['periodic','periodic'],['planar','planar'],['faces','showFaces'],['edges','showEdges'],['rule-enabled','enabled']])input(id).checked=draft[key]!==false;
        input('inherit').checked=!draft.color;input('color').value=draft.color||'#4f8bbc';
        input('edge-color').value=draft.edgeColor||'#374151';
        input('exact').value=draft.explicit?.length===1 ? draft.explicit[0].vertices.map(v=>[v.index,...(v.cellOffset||[0,0,0])].join(' ')).join('\n'):'';
        // Preserve complex MCP-authored selectors/explicit groups when viewing.
        const complex=Object.keys(draft.centers||{}).length>1||Object.keys(draft.ligands||{}).length>1||(draft.explicit?.length||0)>1;
        input('apply').disabled=complex;
        input('complex').hidden=!complex;
    };
    proto.showPolyhedraSummary = function(data) {
        const omitted = data.diagnostics || [];
        updateSites(data);
        const list=input('breakdown');
        if(list)list.replaceChildren(...(data.ruleSummaries||[]).map(rule=>{
            const item=document.createElement('li');
            const cn=Object.entries(rule.coordinationCounts).map(([n,count])=>`${count} × CN ${n}`).join(', ');
            const limits = data.rules?.find(entry => entry.id === rule.ruleId);
            const failures = omitted.filter(entry => entry.ruleId === rule.ruleId);
            let reason = rule.omittedCount ? `${rule.omittedCount} omitted` : '';
            if (!cn && failures.length) {
                const counts = failures.map(entry => entry.neighborCount);
                const most = Math.max(...counts);
                if (failures.some(row=>row.neighborCount==null)) {
                    reason='open or unresolved Voronoi cells';
                } else if (most < limits?.minCoordination) {
                    reason = `up to ${most} ligand${most === 1 ? '' : 's'} per center · requires at least ${limits.minCoordination}`;
                } else if (failures.some(entry => entry.status === 'planar-disabled')) {
                    reason = 'ligand sites are coplanar · use Allow planar faces for this rule';
                }
            }
            const pairs=Object.entries(rule.pairCutoffs||{});
            const radii=pairs.length&&pairs.length<=8 ? pairs.map(([pair,d])=>pair+' '+Number(d.toFixed(5))+' Å').join(', ') : limits?.radiusScale+' × radii';
            const cutoff=({covalent:radii,crystalnn:'CrystalNN',voronoi:'Voronoi',exact:'Exact vertices'})[rule.method]
                || '≤ '+Number(rule.maxDistance)+' Å';
            item.textContent=`${rule.name} · ${cutoff} · ${cn||'0 hulls'}${reason ? ` · ${reason}` : ''}`;
            return item;
        }));
        if(input('status'))input('status').textContent=!data.rules?.length
            ? 'No supported element pairs found. Add a custom rule with center and ligand elements or atom indices.'
            : !data.centerCount ? 'No centers match the enabled rules. Check their center elements, labels or indices.'
            : `${data.polyhedronCount} polyhedra · ${data.centerCount} centers · ${omitted.length} omitted.${omitted.length ? ' See ligand counts and rule limits below.' : ''}`;
    };
    proto.schedulePolyhedra = function () {
        const runtime=this.polyhedraRuntime;
        if(!runtime)return;
        if(!this.state.display.showPolyhedra){
            clearTimeout(runtime.timer);runtime.timer=null;
            if(this.renderer.polyhedraGroup)this.renderer.polyhedraGroup.visible=false;
            if(runtime.wasEnabled)this.renderer.applyAtomVisibility();
            runtime.wasEnabled=false;return;
        }
        runtime.wasEnabled=true;
        if(runtime.key===signature(this)&&runtime.data){
            // Drawing follows an edit that is already made. Its limit is reported, not thrown.
            try {
                if(this.renderer.polyhedraData!==runtime.data||!this.renderer.polyhedraDataValid)this.renderer.setPolyhedraData(runtime.data);
                runtime.error=null;
            } catch(error) {
                runtime.error=error.message;
                this.renderer.clearPolyhedra();
                if(input('status'))input('status').textContent=error.message;
            }
            return;
        }
        if(this.renderer.polyhedraGroup)this.renderer.polyhedraGroup.visible=false;
        if(input('results'))input('results').hidden=true;
        if(runtime.timer || runtime.pending)return;
        runtime.timer=setTimeout(()=>{
            runtime.timer=null;
            this.refreshPolyhedra().catch(error=>{if(input('status'))input('status').textContent=error.message;});
        },45);
    };
    proto.refreshPolyhedra = async function () {
        this.ensurePolyhedra();
        const runtime=this.polyhedraRuntime;
        clearTimeout(runtime.timer);runtime.timer=null;
        if(!this.state.display.showPolyhedra)return null;
        if(runtime.pending){await runtime.pending;return this.refreshPolyhedra();}
        const key=signature(this);
        if(runtime.key===key&&runtime.data){
            if(this.renderer.polyhedraData!==runtime.data||!this.renderer.polyhedraDataValid)this.renderer.setPolyhedraData(runtime.data);
            return runtime.data;
        }
        const atoms=this.renderer.atomsData;
        if(!atoms)return null;
        runtime.error=null;
        if(input('status'))input('status').textContent='Calculating coordination geometry…';
        const pending=this.api.jsonPost('/api/analysis/polyhedra/{session_id}',{
            frame_index:Number(this.state.atoms?.metadata?.current_frame||0),
            positions:runtime.preview ? atoms.positions.map((_,i)=>this.renderer.getAtomPosition(i).toArray()) : atoms.positions,
            cell:atoms.cell,pbc:atoms.pbc,labels:atoms.symbols,rules:this.state.display.polyhedraRules||[],
            bondedOnly:Boolean(this.state.display.polyhedraBondedOnly),bondSettings:bondSettings(this.state.display)
        });
        runtime.pending=pending;
        try {
            const data=await pending;
            if(key===signature(this)&&this.state.display.showPolyhedra){
                runtime.data=data;runtime.key=key;this.renderer.setPolyhedraData(data);
                this.state.polyhedraSummary={polyhedronCount:data.polyhedronCount,centerCount:data.centerCount,
                    vertexCount:data.vertexCount,frame:data.frame,fingerprint:data.fingerprint,
                    diagnostics:data.diagnostics.slice(0,40)};
                this.showPolyhedraSummary(data);
            }
            return data;
        } catch(error){runtime.error=error.message;throw error;}
        finally{runtime.pending=null;if(key!==signature(this))this.schedulePolyhedra();}
    };
    // A setting of the polyhedra that cannot be drawn is refused and taken back.
    proto.showPolyhedraOptions = function (display) {
        this.polyhedraRuntime.error=null;
        this.renderer.setDisplayOptions(display);
        if(this.polyhedraRuntime.error)throw new Error(this.polyhedraRuntime.error);
    };
    proto.stylePolyhedra = function (options={}, {syncEditor=true}={}) {
        this.ensurePolyhedra();
        const ids=new Set(options.ruleIds || []);
        const rules=this.state.display.polyhedraRules || [];
        if(!ids.size || [...ids].some(id=>!rules.some(r=>r.id===id)))throw new Error('Choose existing polyhedra rule IDs.');
        const patch=Object.fromEntries(Object.entries(options).filter(([key,value])=>styleFields.has(key) && key!=='name' && value!==undefined));
        const nextRules=rules.map(rule=>ids.has(rule.id)?{...rule,...patch}:rule);
        this.renderer.validatePolyhedraDisplay(this.renderer.polyhedraData,{...this.state.display,polyhedraRules:nextRules});
        const draft=clone(this.polyhedraDraft??null);
        try {
            this.state.display.polyhedraRules=nextRules;
            if(ids.has(this.polyhedraDraft?.id))Object.assign(this.polyhedraDraft,patch);
            this.showPolyhedraOptions(this.state.display);
        } catch(error) {
            this.state.display.polyhedraRules=rules;this.polyhedraDraft=draft;
            this.renderer.setDisplayOptions(this.state.display);throw error;
        }
        this.scheduleVisualHistoryCommit('polyhedra-appearance');if(syncEditor)this.syncPolyhedraControls(true);
    };
    proto.configurePolyhedra = async function (options={}) {
        this.ensurePolyhedra();
        const d=this.state.display;
        if(options.enabled===false && Object.keys(options).filter(key=>!['name','enabled'].includes(key)).length===0) {
            d.showPolyhedra=false;this.polyhedraRuntime.error=null;
            this.renderer.setDisplayOptions(d);this.renderer.applyAtomVisibility();
            this.scheduleVisualHistoryCommit('configure-polyhedra');this.syncPolyhedraControls(true);return null;
        }
        const next={...d};
        if(options.rules!==undefined)next.polyhedraRules=clone(options.rules);
        if(options.enabled!==undefined)next.showPolyhedra=options.enabled;
        if(options.atomMode!==undefined)next.polyhedraAtomMode=options.atomMode;
        if(options.completeLigands!==undefined)next.polyhedraCompleteLigands=options.completeLigands;
        if(options.showCenterBonds!==undefined)next.polyhedraShowCenterBonds=options.showCenterBonds;
        if(options.respectVisibility!==undefined)next.polyhedraRespectVisibility=options.respectVisibility;
        if(options.bondedOnly!==undefined)next.polyhedraBondedOnly=options.bondedOnly;
        const generation=this.polyhedraRuntime.generation;
        const initialSignature=signature(this);
        const initialBonds=JSON.stringify(bondSettings(d));
        const result=await this.api.jsonPost('/api/analysis/polyhedra/{session_id}',{
            frame_index:Number(this.state.atoms?.metadata?.current_frame||0),
            positions:this.renderer.atomsData.positions,cell:this.renderer.atomsData.cell,pbc:this.renderer.atomsData.pbc,
            labels:this.renderer.atomsData.symbols,rules:next.polyhedraRules||[],automatic:options.automatic===true,
            bondedOnly:Boolean(next.polyhedraBondedOnly),bondSettings:bondSettings(next)
        });
        if(generation!==this.polyhedraRuntime.generation||initialSignature!==signature(this)
            ||(next.polyhedraBondedOnly&&initialBonds!==JSON.stringify(bondSettings(d))))throw new Error('The structure, bond definitions or coordination rules changed during polyhedra setup. Apply again to the current frame.');
        // Preserve human changes to unrelated appearance while the query ran.
        const updates={};
        for(const [option,field] of [['rules','polyhedraRules'],['enabled','showPolyhedra'],['bondedOnly','polyhedraBondedOnly'],['atomMode','polyhedraAtomMode'],['completeLigands','polyhedraCompleteLigands'],['showCenterBonds','polyhedraShowCenterBonds'],['respectVisibility','polyhedraRespectVisibility']]) {
            if(options[option]!==undefined)updates[field]=next[field];
        }
        if(options.automatic===true)updates.polyhedraRules=clone(result.rules);
        Object.assign(next,d,updates);
        this.renderer.validatePolyhedraDisplay(result,next);
        const previous={display:clone(d),draft:clone(this.polyhedraDraft??null),data:this.renderer.polyhedraData,
            runtimeData:this.polyhedraRuntime.data,key:this.polyhedraRuntime.key};
        try {
            Object.assign(d,next);
            if(options.rules!==undefined||options.automatic===true)this.polyhedraDraft=clone(next.polyhedraRules.find(r=>r.id===this.polyhedraDraft?.id)||next.polyhedraRules[0]||null);
            this.polyhedraRuntime.data=result;this.polyhedraRuntime.key=signature(this);this.polyhedraRuntime.error=null;
            this.renderer.polyhedraDataValid=false;
            this.showPolyhedraOptions(d);
            if(this.renderer.polyhedraData!==result||!this.renderer.polyhedraDataValid)this.renderer.setPolyhedraData(result);
        } catch(error) {
            for(const key of Object.keys(d))if(!(key in previous.display))delete d[key];
            Object.assign(d,previous.display);this.polyhedraDraft=previous.draft;
            this.polyhedraRuntime.data=previous.runtimeData;this.polyhedraRuntime.key=previous.key;
            this.renderer.polyhedraData=previous.data;this.renderer.polyhedraDataValid=Boolean(previous.data);
            this.renderer.setDisplayOptions(d);this.renderer.setPolyhedraData(previous.data);throw error;
        }
        this.state.polyhedraSummary={polyhedronCount:result.polyhedronCount,centerCount:result.centerCount,
            vertexCount:result.vertexCount,frame:result.frame,fingerprint:result.fingerprint,diagnostics:result.diagnostics.slice(0,40)};
        this.scheduleVisualHistoryCommit('configure-polyhedra');
        this.syncPolyhedraControls(true);
        this.showPolyhedraSummary(result);
        return result;
    };
    const ui=proto.updateUI;
    proto.updateUI=function(...args){const result=ui.apply(this,args);this.ensurePolyhedra();this.syncPolyhedraControls();return result;};
    const frame=proto.completeTrajectoryFrameUpdate;
    proto.completeTrajectoryFrameUpdate=async function(...args) {
        const result=await frame.apply(this,args);
        if(this.state.display.showPolyhedra)await this.refreshPolyhedra();
        return result;
    };
    const preview=proto.applyTransformPreview;
    proto.applyTransformPreview=function(...args) {
        const result=preview.apply(this,args);
        if(this.state.display.showPolyhedra && (!this.state.transformSubject || this.state.transformSubject==='atoms')) {
            this.renderer.onPolyhedraChange?.('preview');
        }
        return result;
    };
}

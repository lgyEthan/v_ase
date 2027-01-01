// The parts of the app that an AI reaches beyond the structure itself: files and
// tabs, frames, further structures, LAMMPS data,
// fields, and the interface as a person uses it. Every function here ends in the
// same code as its button.
import * as THREE from 'three';
import { applyLammps } from './lammps.js?v=0.6.9-3';
import { pageDriver, pagePicture } from './ui_driver.js?v=0.6.9-3';

const PARTS=['visible','showAtoms','showBonds','showCell'];
const round=(value,digits=7)=>Number.isFinite(value)?Number(value.toPrecision(digits)):null;
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const given=values=>Object.fromEntries(Object.entries(values).filter(([,value])=>value!==undefined));
const no=message=>Object.assign(Error(message),{code:'not_possible',outcome:'not_applied'});

// ---- files of the shared folder ----------------------------------------------------
const contentUrl=(app,path,more={})=>`/api/files/${encodeURIComponent(app.sessionId)}/content?${new URLSearchParams({path,...more})}`;
async function answer(response) {
    if(response.ok) return response;
    const {detail}=await response.json().catch(()=>({}));
    throw Object.assign(Error(typeof detail==='string'?detail:`The server refused the file (${response.status}).`),{status:response.status});
}
// Every file is looked up before anything is done.
const statOf=(app,path)=>fetch(contentUrl(app,path,{stat:true})).then(answer).then(res=>res.json(),error=>{throw error.status<500?Object.assign(no(error.message),{status:error.status}):error;});
async function readShared(app,path) {
    const {name,modified}=await statOf(app,path),blob=await (await fetch(contentUrl(app,path)).then(answer)).blob();
    return new File([blob],name,{lastModified:modified});
}
async function writeShared(app,path,blob,overwrite) {
    const out=await fetch(contentUrl(app,path,{overwrite}),{method:'POST',body:blob}).then(answer).then(res=>res.json());
    app.sharedWrites?.push(path);
    return out;
}

// Before any work: a place outside the folder or on an existing file is refused.
async function freePlace(app,path,overwrite) {
    const there=await statOf(app,path).catch(error=>{if(error.status!==404) throw error;});
    if(there && !overwrite) throw no(`${path} already exists. Choose another name, or set overwrite if the person wants to replace it.`);
}

// A file of the folder in the place of one that the person picked, so that the
// project keeps it, and the next save goes there again.
function sharedFile(app,path,overwrite=false,saved=()=>{}) {
    let mine=overwrite;
    return {kind:'file',shared:path,name:path.split('/').pop(),
        async getFile() {
            const {size,modified,name}=await statOf(app,path);
            return {name,size,lastModified:modified,arrayBuffer:async()=>(await readShared(app,path)).arrayBuffer(),text:async()=>(await readShared(app,path)).text()};
        },
        async createWritable() {
            const parts=[];
            return {write:async part=>{parts.push(part);},abort:async()=>{parts.length=0;},
                close:async()=>{await writeShared(app,path,new Blob(parts),mine);mine=true;saved();}};
        },
        queryPermission:async()=>'granted',requestPermission:async()=>'granted',isSameEntry:async other=>other?.shared===path};
}
// A file that is saved while an AI works goes back to it.
function caughtFile(list,name) {
    let size=0;
    return {kind:'file',caught:true,name,isSameEntry:async()=>false,getFile:async()=>({name,size,lastModified:0}),
        async createWritable() {
            const parts=[];
            return {write:async part=>{parts.push(part);},abort:async()=>{},
                close:async()=>{const blob=new Blob(parts,{type:parts.find(part=>part.type)?.type||''});size=blob.size;list.push({name,blob});}};
        }};
}

// ---- operations --------------------------------------------------------------------
const OPERATIONS={
    async 'save-document'({path,format,overwrite=false}) {
        const {projectFile}=this,before=projectFile.handle?.shared;
        if(path && !format) format=/\.html?$/i.test(path)?'html':'vase';
        format??=projectFile.format||'vase';
        if(path && !(format==='html'?/\.html?$/i:/\.vase$/i).test(path)) throw no(`A file of format ${format} ends in .${format}.`);
        if(!path && (projectFile.format!==format || !projectFile.handle && !projectFile.serverBinding)) throw no('This document has no file of this format yet. Give path.');
        const saveAs=!!path && !(path===before && projectFile.format===format),kept=this.filePickerAdapter;
        if(saveAs) {
            await freePlace(this,path,overwrite);
            this.filePickerAdapter={showSaveFilePicker:async()=>sharedFile(this,path,overwrite)};
        }
        try {
            await this.aiStrict(()=>format==='html'?this.saveHtmlProject(projectFile.outputProfile||this.htmlExportProfile(),{saveAs}):this.saveCompactProject({saveAs}));
        } finally {this.filePickerAdapter=kept;}
        return {path:projectFile.handle?.shared||null,name:projectFile.filename,format:projectFile.format,unsavedChanges:!!projectFile.dirty};
    },
    async 'open-panel'({panel}) {
        if(pageDriver(document,this.aiHost()).dialog) throw no('A dialog is open. Answer it with vase_ui_act first.');
        if(this.openEditorRoute(panel)===false) throw no('This panel is not available now.');
        await wait(150);
        return {panel:this.editorRoute,title:document.getElementById('inspector-context')?.textContent.trim()};
    },
    async 'set-language'({language}) {
        await this.applyLanguagePreference(language);
        return {language:window.v_aseI18n?.current?.()||document.documentElement.lang};
    },
    async 'set-full-screen'({on}) {
        const view=window.top,{vaseDesktop:desktop,document:doc}=view;
        if(desktop?.fullScreen) {
            const now=await desktop.fullScreen(on);
            if(now==='later') return {fullScreen:false,waiting:true,next:'The person is using another app, and full screen would cover it. v_ase goes to full screen by itself when they come back to its window.'};
            if(now!==on) throw no(`The window did not ${on?'enter':'leave'} full screen. A dialog of the system may be open, or the screen is locked.`);
            return {fullScreen:now};
        }
        if(on!==!!doc.fullscreenElement) try {await (on?doc.documentElement.requestFullscreen():doc.exitFullscreen());} catch {
            throw no('This browser lets only the person switch to full screen: Fullscreen editing at the lower left. The v_ase app has no such limit.');
        }
        return {fullScreen:!!doc.fullscreenElement};
    },
    async 'start-tutorial'({lesson}) {
        const {LESSON_MENU}=await import('./guide/lessons.js?v=0.6.9-11'),launcher=this.tutorialLauncher;
        if(lesson!=='continue' && !LESSON_MENU.some(l=>l.id===lesson)) throw no('Unknown lesson. See lessons in vase_app_state.');
        if(!launcher) throw no('The tutorial needs the normal v_ase window.');
        const open=launcher.isOpen;
        // Most browsers open a window only for the person.
        if(!await launcher.open(lesson,{quiet:true})) throw no('This browser lets only the person open the window of the tutorial: ⋯ menu, Tutorial, or the card at the lower right corner. The v_ase app has no such limit.');
        if(!await launcher.line.ready()) throw no('The window of the tutorial opened but does not answer. Look at it with the person.');
        // The open window takes the new lesson first.
        if(open) await wait(400);
        return {tutorial:await launcher.line.ask('about',{},60),next:'Screens tutorial and tutorial-editor of vase_ui_snapshot, vase_ui_act and vase_ui_picture show and use it.'};
    },

    async 'duplicate-frame'({placement='next',frame}) {
        this.aiRequireEdit('duplicate-frame');
        if(frame!==undefined) {
            if(frame>=this.loadedFrameCount()) throw no(`Frames go from 0 to ${this.loadedFrameCount()-1}.`);
            await this.stopPlayback();
            if(this.primaryTimelineSource()!=='loaded') await this.setTimelineSource('loaded');
            await this.loadFrame(frame);
        }
        await this.aiStrict(()=>this.duplicateTrajectoryFrame(placement));
        return {frame:this.currentTrajectoryFrame(),frameCount:this.loadedFrameCount()};
    },
    async 'delete-frames'({startFrame,endFrame}) {
        await this.stopPlayback();
        await this.frameCommitTask;
        await this.settleScientificMutations();
        const reason=this.trajectoryFrameDeletionReason(),count=this.loadedFrameCount();
        if(reason) throw no(reason);
        if(!(startFrame<=endFrame && endFrame<count)) throw no(`Give startFrame ≤ endFrame ≤ ${count-1}.`);
        if(endFrame-startFrame+1===count) throw no('At least one frame must stay.');
        await this.commitTrajectoryRange(false,{start:startFrame,end:endFrame,frame_index:this.currentTrajectoryFrame(),frame_count:count});
        return {frame:this.currentTrajectoryFrame(),frameCount:this.loadedFrameCount()};
    },
    async 'seek-relaxation-frame'({frame}) {
        const count=this.relaxFrameCount();
        if(!count) throw no('No relaxation movie is kept in this document.');
        if(frame>=count) throw no(`Relaxation steps go from 0 to ${count-1}.`);
        await this.stopPlayback();
        await this.loadRelaxFrame(frame);
        return {frame,frameCount:count};
    },
    async 'add-structure-overlay'({path,offset}) {
        if(!this.hasLoadedAtoms()) throw no('Open a structure first. The overlay is shown beside it.');
        await this.stopPlayback();
        const file=await readShared(this,path),frame=this.api.currentFrameIndex();
        const staged=await this.withBusy('Reading saved structure…',()=>this.api.request('/api/overlays/read/{session_id}?'+new URLSearchParams({filename:file.name,frame_index:frame}),{method:'POST',body:file}));
        try {
            await this.aiStrict(()=>this.changeOverlay({token:staged.token,offset:offset||this.renderer.overlayOffset(staged.rows)}));
        } catch(error) {
            await this.api.jsonPost('/api/overlays/discard/{session_id}',{token:staged.token}).catch(()=>{});
            throw error;
        }
        const rows=this.aiOverlays();
        return {id:rows.at(-staged.rows.length)?.id,overlays:rows,warnings:staged.warnings};
    },
    async 'change-structure-overlay'({id,offset,supercell,makeSupercellCell=false,...parts}) {
        const row=this.aiOverlay(id);
        if(makeSupercellCell) this.aiRequireEdit('makeSupercellCell');
        if(supercell) {
            supercell.forEach((n,i)=>{if(n>1 && !(row.atoms.pbc[i] && row.atoms.cell[i].some(Boolean))) throw no(`The overlay does not repeat along ${'abc'[i]}.`);});
            const count=supercell.reduce((n,k)=>n*k,row.atoms.positions.length);
            if(count>200000) throw no(`${count} atoms are too many. The limit is 200000.`);
        }
        if(offset) await this.aiStrict(()=>this.changeOverlay({id,offset}));
        if(supercell || makeSupercellCell) await this.aiStrict(()=>this.changeOverlay({id,supercell:supercell||row.display.supercell||[1,1,1],materialize:makeSupercellCell}));
        for(const part of PARTS) if(parts[part]!==undefined) await this.aiStrict(()=>this.changeOverlay({id,part,visible:parts[part]}));
        return {overlays:this.aiOverlays()};
    },
    async 'remove-structure-overlay'({id}) {
        this.aiOverlay(id);
        await this.aiStrict(()=>this.changeOverlay({id,remove:true}));
        return {overlays:this.aiOverlays()};
    },
    async 'calculate-overlay-rdf'({id,cutoff=null,bins=200,pairMode='active',usePbc=true}) {
        this.aiOverlay(id);
        await this.calculateOverlayRdf(id,{options:{cutoff,bins,pair_mode:pairMode,use_pbc:usePbc}});
        const {result,title}=this.overlayPlots.get(id);
        return {title,quantity:result.y_label||'g(r)',radius:result.radius.map(v=>round(v,6)),total:result.total.map(v=>round(v,6)),
            partial:Object.fromEntries(Object.entries(result.partial||{}).map(([key,values])=>[key,values.map(v=>round(v,6))]))};
    },
    async 'configure-lammps'({confirmWarnings=false,...choices}) {
        const body=await this.aiLammpsBody(choices),preview=await this.aiLammpsPreview(body);
        if(preview.warnings.length && !confirmWarnings) throw no(`Read these warnings and set confirmWarnings if they are fine: ${preview.warnings.join(' ')}`);
        await applyLammps(this,{...body,identity:preview.identity,confirm:confirmWarnings});
        return this.aiLammpsReport(preview);
    },


};
const describeMatch=row=>({angleDeg:round(row.angle_deg,9),atoms:row.total_atom_count??null,areaRatio:round(row.area_ratio??row.area),areaAngstrom2:round(row.area_angstrom2),
    strain:round(row.strain),meanAbsoluteStrain:round(row.mean_absolute_strain),cellmatchStrain:round(row.cellmatch_strain),pareto:row.pareto_optimal===true});

// ---- questions ---------------------------------------------------------------------
const QUERIES={
    async 'app-state'() {
        const {projectFile,state}=this,{LESSON_MENU}=await import('./guide/lessons.js?v=0.6.9-11');
        const root=await this.api.request('/api/ai/folder/session/{session_id}',{emitMutation:false}).then(r=>r.root).catch(()=>null);
        const look=pageDriver(document,this.aiHost()).around(),jobs=[];
        if(state.isRelaxing) jobs.push('relaxation');
        if(this.addAtomsSessionActive()) jobs.push('adding atoms');
        if(state.registryRelaxation) jobs.push('rigid translation');
        if(state.videoExportId) jobs.push('video export');
        if(state.trajectoryTimer) jobs.push('playback');
        if(this.transform.mode!=='IDLE') jobs.push('moving atoms');
        if(document.body.dataset.busy) jobs.push('a longer step');
        return {document:{id:this.sessionId,title:this.workspaceDocumentTitle(),mode:state.vizOnly?'view':'edit',format:projectFile.format||null,savedAs:projectFile.handle?.shared||projectFile.filename||null,
                unsavedChanges:!!this.updateProjectDirtyState(),...(projectFile.error?{saveError:projectFile.error}:{})},
            tabs:this.aiTabs(),...(window.parent.document.querySelector('.vg-launch')?{welcomeCard:'Offers the tutorial at the lower right corner. Screen tabs has its buttons.'}:{}),
            panel:{id:this.editorRoute||null,title:document.getElementById('inspector-context')?.textContent.trim()},
            ...(look.dialog?{dialog:look.dialog}:{}),running:jobs,
            messages:(this.messageLog||[]).slice(-12).map(({text,type,at})=>({text,type,secondsAgo:Math.round((Date.now()-at)/1000)})),
            language:document.documentElement.lang,theme:window.v_aseTheme?.info?.().preference,sharedFolder:root,
            desktopApp:!!window.parent.vaseDesktop,...(this.tutorialLauncher?.isOpen?{tutorial:await this.tutorialLauncher.line.ask('about',{},8).catch(()=>({shows:'open'}))}:{}),lessons:LESSON_MENU.map(({id,title})=>({id,title:title?.en||title}))};
    },
    async 'structure-overlays'() {return {frame:this.api.currentFrameIndex(),overlays:this.aiOverlays()};},
    async 'lammps-settings'(choices) {
        return this.aiLammpsReport(await this.aiLammpsPreview(await this.aiLammpsBody(choices)));
    },
    measure({atoms}) {
        const count=this.state.atoms?.positions?.length||0;
        for(const atom of atoms) if((atom.index??atom)>=count) throw no(`Atoms go from 0 to ${count-1}.`);
        const points=atoms.map(atom=>this.aiPeriodicReference(typeof atom==='number'?{index:atom}:atom,'atoms'));
        const at=this.aiReferencePositions(points,{includeVisualTranslation:false}),{symbols,chemical_symbols,pbc}=this.state.atoms;
        const periodic=this.hasUsableCell() && pbc?.some(Boolean),unit=this.structureLengthUnit(),degrees=180/Math.PI;
        const step=(i,mic)=>{const d=at[i+1].clone().sub(at[i]); return mic?this.renderer.minimumImageVector(d):d;};
        const length=(i,mic)=>step(i,mic).length();
        const angle=(i,mic)=>{
            const a=step(i,mic),b=step(i+1,mic);
            return a.lengthSq() && b.lengthSq()?a.negate().angleTo(b)*degrees:NaN;
        };
        const torsion=(i,mic)=>{
            const [a,b,c]=[0,1,2].map(n=>step(i+n,mic)),m=a.clone().cross(b),n=b.clone().cross(c);
            // Three atoms on a line have no plane.
            if(!a.lengthSq() || !b.lengthSq() || !c.lengthSq() || Math.min(m.length()/a.length(),n.length()/c.length())<1e-6*b.length()) return NaN;
            return Math.atan2(m.clone().cross(n).dot(b.normalize()),m.dot(n))*degrees;
        };
        const each=(value,n)=>points.slice(n-1).map((_,i)=>({atoms:points.slice(i,i+n).map(p=>p.index).join('-'),
            ...Object.fromEntries([['direct',false],...(periodic?[['minimumImage',true]]:[])].map(([name,mic])=>[name,Number.isFinite(value(i,mic))?round(value(i,mic),9):null]))}));
        return {unit:unit==='A'?'Angstrom':unit,
            atoms:points.map((p,i)=>({index:p.index,label:symbols[p.index],element:(chemical_symbols||symbols)[p.index],position:at[i].toArray(),...(p.cellOffset.some(Boolean)?{cellOffset:p.cellOffset}:{})})),
            distances:each(length,2),angles:each(angle,3),torsions:each(torsion,4)};
    },

};

// ---- files that come out -----------------------------------------------------------
export function installAIApp(App) {
    const {toast}=App.prototype;
    Object.assign(App.prototype,{
        // What the person was told lately.
        toast(message,type='info') {
            const log=this.messageLog??=[];
            this.messageCount=(this.messageCount||0)+1;
            log.push({id:this.messageCount,text:String(message),type,at:Date.now()});
            if(log.length>40) log.shift();
            return toast.call(this,message,type);
        },
        // Many actions report a failure to the person only as a message.
        async aiStrict(work) {
            const start=this.messageCount||0,result=await work(),since=(this.messageLog||[]).filter(m=>m.id>start);
            const wrong=since.filter(m=>m.type==='error').pop()||(result===false?since.filter(m=>m.type==='warning').pop():null);
            if(wrong) throw Error(wrong.text);
            if(result===false) throw Error(this.projectFile.error||'It was not done.');
            return result;
        },
        aiWorkspace() {
            try {return this.workspaceChild?window.parent.__V_ASE_WORKSPACE__:this.directWorkspace;} catch {return null;}
        },
        aiTabs() {
            const workspace=this.aiWorkspace();
            return [...workspace?.tabs.values()||[]].map(entry=>({id:entry.sessionId,title:entry.title?.textContent||entry.title||entry.name||'Untitled',active:entry.sessionId===workspace.activeSessionId,unsavedChanges:!!entry.dirty}));
        },
        aiAppOperation(name,{name:_,...fields}) {return OPERATIONS[name]&&{result:OPERATIONS[name].call(this,fields)};},
        aiAppQuery(name,{name:_,...fields}) {return QUERIES[name]&&(()=>QUERIES[name].call(this,fields));},
        aiAppNames:()=>({operations:Object.keys(OPERATIONS),queries:Object.keys(QUERIES),exports:[]}),

        aiOverlay(id) {
            const row=this.structureOverlays().find(r=>r.id===id);
            if(!row) throw no('There is no such overlay in the current frame. See vase_structure_overlays.');
            return row;
        },
        aiOverlays() {
            return this.structureOverlays().map(row=>({id:row.id,name:row.name,...(row.parent?{parent:row.parent}:{}),offset:row.offset,visible:row.visible!==false,
                ...Object.fromEntries(PARTS.slice(1).map(part=>[part,row.display[part]!==false])),supercell:row.display.supercell||[1,1,1],
                atoms:row.atoms.positions.length,cell:row.atoms.cell,pbc:row.atoms.pbc}));
        },
        async aiLammpsBody({dataPath,inputPath,detachData,units,atomStyle,types={},properties}) {
            if(!this.state.atoms?.metadata?.lammps_dump) throw no('This document is no LAMMPS dump.');
            if(dataPath && detachData) throw no('Give dataPath or detachData, not both.');
            const [data,input]=await Promise.all([dataPath,inputPath].map(path=>path?readShared(this,path):null));
            const mapping=Object.fromEntries(Object.entries(types).map(([type,{resetMass,...row}])=>[type,{...row,...(resetMass?{reset:true}:{})}]));
            return {mapping,...given({units,atom_style:atomStyle,properties,detach:detachData}),...(data?{data:await data.text(),name:data.name,detach:false}:{}),
                ...(input?{input:await input.text()}:{})};
        },
        async aiLammpsPreview(body) {
            const out=await this.api.jsonPost('/api/lammps/preview/{session_id}',body,{emitMutation:false}),known=out.table.map(row=>String(row.type));
            const unknown=Object.keys(body.mapping).filter(type=>!known.includes(type));
            if(unknown.length) throw no(`There is no type ${unknown.join(', ')}. Here: ${known.join(', ')}.`);
            return out;
        },
        aiLammpsReport({table,warnings,units,header,style,atoms,frames,name,data_atoms,matched,dynamic,physical,properties,bonds,charges,molecules}) {
            const notes=[],open=table.filter(row=>row.element==='X').map(row=>row.type);
            if(units==='unknown') notes.push('The unit style is unknown. Take it from the input file or ask the person. With units the elements are suggested from the masses.');
            if(open.length) notes.push(`Types without an element: ${open.join(', ')}.`);
            for(const {type,element,mass,reference} of table) if(physical && reference && mass && Math.abs(mass/reference-1)>.05)
                notes.push(`Type ${type}: its mass is ${round(mass,5)} u, but ${element} has ${round(reference,5)} u. Check the element and the unit style.`);
            return {units,unitsInFile:header||null,atomStyle:style,atoms,frames,massUnit:physical?'u':units==='lj'?'reduced':'native',
                types:table.map(({reference,variable,custom,...row})=>({...row,referenceMass:reference,massVaries:variable,ownMass:custom})),takes:properties,
                dataFile:name?{name,atoms:data_atoms,everyAtomMatched:!!matched,bonds,charges:!!charges,molecules:!!molecules}:null,
                ...(dynamic?{typesChange:true}:{}),warnings,...(notes.length?{notes}:{})};
        },

        // ---- the interface itself ----------------------------------------------------
        aiHost() {
            return {canvas:this.renderer.domElement,
                about:()=>{
                    const top=this.aiPage('tabs')?.doc,over=top && top!==document && [...top.querySelectorAll('dialog[open]')].some(d=>d.matches(':modal'));
                    return {documentId:this.sessionId,document:this.workspaceDocumentTitle(),mode:this.state.vizOnly?'view':'edit',
                        panel:this.editorRoute||null,selected:this.state.selected?.size||0,...(over?{otherDialog:'A dialog of the window is open. Use screen tabs.'}:{})};
                },
                textOf:doc=>doc.querySelector('#inspector-content .editor-route-current')||doc.getElementById('inspector-content'),
                atomPoint:index=>{
                    const at=this.currentAtomPosition(index);
                    if(!at) throw no(`There is no atom ${index}.`);
                    const p=this.worldToScreen(this.renderer.toVisualAtomPosition(new THREE.Vector3(...at)));
                    return [p.x,p.y];
                },
                underWay:()=>({MOVE:'move',ROTATE:'rotation',SCALE:'scaling'})[this.transform.mode]||'',cancel:()=>this.cancelTransform(),
                busy:()=>this.pendingScientificRequests?.size>0,refused:field=>this.invalidDraftInput===field};
        },
        aiPage(screen) {
            if(screen==='editor') return {doc:document,host:this.aiHost()};
            const view=this.workspaceChild?window.parent:window,doc=view.document,bar=()=>doc.querySelector('#direct-document-bar');
            // The window of its own has the tabs and the Scene sidebar around the document.
            const about=()=>{
                const {dialog}=pageDriver(document,this.aiHost()).around();
                return {tabs:this.aiTabs(),...(dialog && view!==window?{documentDialog:{title:dialog.title,next:'The document asks this. Use screen editor.'}}:{})};
            };
            return {doc,host:view===window?{scope:bar,textOf:bar,about}:{about,windows:()=>[window]}};
        },
        aiWindowPicture(doc,maxWidth) {return windowPicture(doc,maxWidth);},
        // The tutorial has its own window with practice documents. The documents here stay as they are.
        async aiTutorial({screen,action,savePath,maxWidth,steps,...rest}) {
            const launcher=this.tutorialLauncher;
            if(!launcher?.isOpen) throw no('The tutorial is not open. vase_start_tutorial opens it.');
            if(savePath && screen==='tutorial') throw no('Use tutorial-editor for a document save.');
            const ready=steps && await Promise.all(steps.map(async step=>step.paths?{...step,files:await Promise.all(step.paths.map(path=>readShared(this,path)))}:step));
            const out=await launcher.line.ask('ui',{screen,action,savePath,...(action==='picture'?{maxWidth}:{}),...(ready?{steps:ready}:{}),...rest});
            if(out.closed && action==='practice') throw Error('The tutorial closed during this operation. Check the result before retrying.');
            if(out.closed) return {screen,closed:true,note:'The window of the tutorial is closed.'};
            if(action==='practice') return out;
            if(action!=='picture') return {...out,screen};
            return {screen,filename:`v_ase_${screen}.png`,mimeType:'image/png',dataUrl:out.dataUrl||await this.blobToDataUrl(out.picture)};
        },
        async aiUI({action,screen='editor',expectedDocumentId,expectedRevision,savePath,overwrite=false,maxWidth=1600,steps,...rest}) {
            if(expectedDocumentId!==undefined && expectedDocumentId!==this.sessionId) throw Object.assign(no(this.aiOtherDocument('take a new snapshot')),{code:'conflict'});
            if(expectedRevision!==undefined && expectedRevision!==this.collaborationRevision)
                throw Object.assign(no(`Collaboration revision conflict: expected ${expectedRevision}, current ${this.collaborationRevision}. Somebody changed the document. Look at it again before you go on.`),{code:'conflict'});
            if(screen.startsWith('tutorial')) return this.aiTutorial({action,screen,savePath,overwrite,maxWidth,steps,...rest});
            if(action==='picture') {
                const blob=await windowPicture(this.aiPage(screen).doc,maxWidth);
                return {screen,filename:`v_ase_${screen}.png`,mimeType:'image/png',dataUrl:await this.blobToDataUrl(blob)};
            }
            const run=async args=>{
                const {doc,host}=this.aiPage(screen);
                return pageDriver(doc,host).run(args);
            };
            if(action==='snapshot') return {screen,...await run({action,...rest})};
            if(savePath) await freePlace(this,savePath,overwrite);
            const ready=await Promise.all(steps.map(async step=>step.paths?{...step,files:await Promise.all(step.paths.map(path=>readShared(this,path)))}:step));
            const page=this.aiPage(screen),caught=[],kept=this.filePickerAdapter,driver=pageDriver(page.doc,page.host);
            const lessons=!!this.tutorialLauncher?.isOpen;
            let savedTo=null;
            this.sharedWrites=[];
            this.filePickerAdapter={showSaveFilePicker:async({suggestedName})=>savePath?sharedFile(this,savePath,overwrite,()=>{savedTo=savePath;}):caughtFile(caught,suggestedName)};
            this.chooseSystemStructureFile=()=>driver.choose(document.getElementById('structure-file'));
            this.collaborationActorDepth+=1;
            let out;
            try {
                out=await run({action,steps:ready,...rest});
                await this.settleScientificMutations().catch(()=>{});
                this.flushVisualHistoryCommit();
                await this.flushCollaborationEvents();
            } finally {
                this.collaborationActorDepth=Math.max(0,this.collaborationActorDepth-1);
                this.filePickerAdapter=kept;
                delete this.chooseSystemStructureFile;

                // A file that went to the AI is no place for the next save.
                if(this.projectFile.handle?.caught) Object.assign(this.projectFile,{handle:null,contentVersion:null,lastSaveKind:'download-copy'});
            }
            const {files=[],...result}=out,all=[...files,...caught];
            if(savePath && !savedTo && all.length) {
                await writeShared(this,savePath,all.shift().blob,overwrite);
                savedTo=savePath;
            }
            if(savedTo) result.savedTo=savedTo;
            else if(this.sharedWrites.length) Object.assign(result,{savedTo:this.sharedWrites.at(-1),...(savePath?{note:'The document was saved to its own file, not to savePath.'}:{})});
            else if(savePath) result.note='These steps wrote nothing to savePath. A document with its own file saves there.';
            if(all.length) result.artifacts=await Promise.all(all.map(async({name,blob})=>({filename:name,mimeType:(blob.type||'application/octet-stream').split(';')[0],dataUrl:await this.blobToDataUrl(blob)})));
            if(!lessons && this.tutorialLauncher?.isOpen) result.openedWindow='The tutorial opened in its own window. Screen tutorial shows it.';
            const moved=this.aiTabs().find(tab=>tab.active && tab.id!==this.sessionId);
            return {screen,documentId:this.sessionId,collaborationRevision:this.collaborationRevision,...result,
                ...(moved?{activeDocumentId:moved.id,next:'Another document is active now. Describe it before you go on.'}:{})};
        },
    });
}

// The desktop app has a true picture of its window.
async function windowPicture(doc,maxWidth) {
    const desktop=window.top.vaseDesktop;
    if(desktop?.picture) {
        const bytes=await desktop.picture(maxWidth);
        if(bytes) return new Blob([bytes],{type:'image/png'});
    }
    return pagePicture(doc,{maxWidth});
}

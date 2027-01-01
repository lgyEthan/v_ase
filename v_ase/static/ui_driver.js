// The interface for an AI: what is on the screen, and the same clicks, keys and
// drags that a person makes. It works on one page. Nothing that is hidden,
// covered or disabled can be used, so a dialog has to be answered first.
const CONTROLS='#density-graph-plot,#lc-plot,button,input,select,textarea,summary,a[href],canvas,[contenteditable=true],[draggable=true],'
    +['button','link','tab','menuitem','menuitemcheckbox','menuitemradio','option','checkbox','radio','switch','slider','spinbutton','separator','treeitem','combobox']
        .map(role=>`[role=${role}]`).join(',');
const BOXES='dialog,fieldset,details,[role=group],[role=toolbar],[role=tablist],[role=menu],[role=dialog],[role=region],section,aside,nav,header,form';
const POINTER=7071;     // no device has this number
const TOGGLES=['checkbox','switch','radio','menuitemcheckbox','menuitemradio'];
const KEYS={Space:[' ','Space'],Esc:['Escape','Escape'],Return:['Enter','Enter'],'.':['.','Period'],',':[',','Comma'],'/':['/','Slash'],'?':['?','Slash'],
    '-':['-','Minus'],'=':['=','Equal'],'+':['+','Equal'],'[':['[','BracketLeft'],']':[']','BracketRight'],';':[';','Semicolon'],"'":["'",'Quote'],'`':['`','Backquote'],'\\':['\\','Backslash']};
// One key with its modifiers, as in Mod+Shift+Z.
function keyOf(text,mac) {
    const parts=text==='+'?['+']:text.split(/\+(?=.)/),name=parts.pop();
    const mods=new Set(parts.map(part=>({cmd:'Meta',command:'Meta',ctrl:'Control',option:'Alt',mod:mac?'Meta':'Control'})[part.toLowerCase()]||part[0].toUpperCase()+part.slice(1).toLowerCase()));
    const wrong=[...mods].find(mod=>!['Shift','Control','Alt','Meta'].includes(mod));
    if(wrong) throw Error('Unknown key '+wrong+'.');
    if(KEYS[name]) return {key:KEYS[name][0],code:KEYS[name][1],mods};
    if(/^[a-z]$/i.test(name)) return {key:mods.has('Shift')?name.toUpperCase():name.toLowerCase(),code:'Key'+name.toUpperCase(),mods};
    if(/^\d$/.test(name)) return {key:name,code:'Digit'+name,mods};
    if(/^(Escape|Enter|Tab|Backspace|Delete|Home|End|PageUp|PageDown|Arrow(Up|Down|Left|Right)|F\d{1,2})$/.test(name)) return {key:name,code:name,mods};
    throw Error(`Unknown key ${name}. Write single keys with spaces between them, such as G X 0.5 Enter. For text use action set.`);
}
// Several keys. A number is typed digit by digit.
const keysOf=(text,mac)=>String(text).trim().split(/\s+/).flatMap(part=>/^[-+]?(\d+\.?\d*|\.\d+)$/.test(part)?[...part]:[part]).map(part=>keyOf(part,mac));
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const clean=(text,most=120)=>{
    const line=String(text||'').replace(/\s+/g,' ').trim();
    return line.length>most?line.slice(0,most-1)+'…':line;
};
// The words of an element that is not drawn, without the parts in skip.
function words(e,skip) {
    const copy=e.cloneNode(true);
    for(const part of copy.querySelectorAll(skip)) part.remove();
    const walk=e.ownerDocument.createTreeWalker(copy,4),out=[];
    while(walk.nextNode()) out.push((/^su[bp]$/i.test(walk.currentNode.parentElement?.tagName)?'':' ')+walk.currentNode.data);
    return out.join('');
}
const drivers=new WeakMap();

export function pageDriver(doc,host={}) {
    if(!drivers.has(doc)) drivers.set(doc,new Driver(doc));
    const driver=drivers.get(doc);
    driver.host=host;
    return driver;
}

class Driver {
    constructor(doc) {
        this.doc=doc;
        this.view=doc.defaultView;
        this.names=new WeakMap();
        this.refs=new Map();
        this.mac=/mac|iphone|ipad/i.test(this.view.navigator.platform);
    }
    run({action,...args}) {
        if(action==='snapshot') return this.look(args);
        if(action==='act') return this.act(args);
        throw Error('Unknown action.');
    }
    // ---- what is there ----------------------------------------------------------
    get dialog() {
        const open=[...this.doc.querySelectorAll('dialog[open]')].filter(e=>e.matches(':modal')).pop();
        const box=this.doc.getElementById('modal-container');
        return open || (box && !box.classList.contains('hidden') && this.shown(box) ? box : null);
    }
    get root() {return this.dialog || this.host.scope?.(this.doc) || this.doc.body;}
    shown(e,opacity=true) {
        if(e.checkVisibility && !e.checkVisibility({visibilityProperty:true,opacityProperty:opacity})) return false;
        const {width,height}=e.getBoundingClientRect();
        return width>0 && height>0;
    }
    // A styled switch hides its input, and then its label is what one sees.
    visible(e) {
        if(e.closest('[inert]')) return false;
        return this.shown(e) || e.matches('input') && [...e.labels||[]].some(label=>this.shown(label));
    }
    ref(e) {
        if(e===this.host.canvas || e===this.host.outer) return 'view3d';
        const own=e.id && !/\s/.test(e.id) && this.doc.querySelectorAll('#'+this.view.CSS.escape(e.id)).length===1 ? '#'+e.id : null;
        // The number counts in the whole window, so a name from another document is no name here.
        if(!own && !this.names.has(e)) {
            const {top}=this.view;
            this.names.set(e,(this.host.letter||'c')+(top.__vaseControlCount=(top.__vaseControlCount||0)+1));
        }
        const ref=own||this.names.get(e);
        this.refs.set(ref,new WeakRef(e));
        return ref;
    }
    find(ref) {
        if(ref==='view3d' && (this.host.canvas||this.host.outer)) return this.host.canvas||this.host.outer;
        let e=this.refs.get(ref)?.deref();
        if(!e?.isConnected && ref.startsWith('#')) e=this.doc.getElementById(ref.slice(1));
        if(!e?.isConnected) throw Error(`There is no control ${ref} now. Take a new vase_ui_snapshot.`);
        return e;
    }
    role(e) {
        if(e.matches('#density-graph-plot,#lc-plot')) return 'drawing';
        const role=e.getAttribute('role');
        if(role) return role;
        const tag=e.tagName.toLowerCase();
        if(tag==='input') return {checkbox:'checkbox',radio:'radio',range:'slider',number:'number',color:'color',file:'file',button:'button',submit:'button'}[e.type]||'text';
        return {a:'link',summary:'disclosure',select:'select',textarea:'text',canvas:'drawing'}[tag]||'button';
    }
    title(e) {
        const by=e.getAttribute('aria-labelledby')?.split(/\s+/).map(id=>this.doc.getElementById(id)?.textContent).join(' ');
        const own=()=>{
            const parts='option,input,select,svg title';
            if(!e.querySelector(parts)) return e.innerText||e.textContent;
            const named=e.tagName==='SUMMARY' && e.querySelector('input[type=text]');
            if(named) return named.value;
            return words(e,parts);
        };
        const label=()=>[...e.labels||[]].map(l=>words(l,'select,input,textarea,button,output')).join(' ');
        const text=e.matches('input,select,textarea')?label():own();
        const drawn=e.tagName==='CANVAS' && e.parentElement?.closest('[role=img],.sf-canvas')?.getAttribute('aria-label');
        return clean(e.getAttribute('aria-label')||by||drawn||text)||clean(e.title||e.placeholder||e.getAttribute('alt')||e.dataset.action||e.name||e.id);
    }
    group(e) {
        const own=this.title(e),out=[];
        for(let box=(e.tagName==='SUMMARY'?e.parentElement:e).parentElement?.closest(BOXES);box && out.length<2;box=box.parentElement?.closest(BOXES)) {
            const heads=[...box.querySelectorAll(':scope > legend,:scope > summary,:scope > h2,:scope > h3,:scope > h4,:scope > header h2,:scope > header h3,:scope > * > h2,:scope > * > h3,:scope > * > h4')];
            // A list with several headings: the one above this item.
            const head=box.getAttribute('aria-label')||heads.filter(h=>h.compareDocumentPosition(e)&4).pop()||heads[0];
            const name=clean(typeof head==='string'?head:head&&words(head,'button'),60);
            if(name && name!==own && !out.includes(name)) out.unshift(name);
            if(box===this.root) break;
        }
        return out.join(' › ');
    }
    describe(e) {
        if(e===this.host.outer) return {ref:'view3d',role:'document',name:'Practice document',hint:'Drag files onto it with to_ref. Everything else in it is on its own screen.'};
        const role=this.role(e),out={ref:this.ref(e),role,name:e===this.host.canvas?'3D view':this.title(e)},group=this.group(e);
        if(group) out.group=group;
        if(e.title && clean(e.title)!==out.name) out.hint=clean(e.title,160);
        if(e.matches('input,select,textarea') && role!=='file') {
            if(TOGGLES.includes(role)) out.checked=e.checked;
            else if(e.tagName==='SELECT') {
                const options=[...e.options].filter(o=>!o.disabled && !o.hidden);
                out.value=e.value;
                out.options=options.slice(0,40).map(o=>clean(o.textContent)===o.value?o.value:{value:o.value,text:clean(o.textContent,80)});
                if(options.length>40) out.optionCount=options.length;
            } else {
                out.value=['number','range'].includes(e.type)&&e.value!==''?Number(e.value):e.value;
                for(const key of ['min','max','step']) if(e[key] && e[key]!=='any') out[key]=Number(e[key]);
            }
            if(e.getAttribute('aria-invalid')==='true' || e.validity?.badInput) out.invalid=true;
        }
        if(role==='file') Object.assign(out,{accepts:e.accept||undefined,multiple:e.multiple});
        for(const [key,name] of [['pressed','aria-pressed'],['checked','aria-checked'],['selected','aria-selected'],['expanded','aria-expanded'],['current','aria-current']]) {
            const value=e.getAttribute(name);
            if(value) out[key]=value==='true'?true:value==='false'?false:value;
        }
        if(e.tagName==='SUMMARY') out.expanded=e.parentElement.open;
        if(e.getAttribute('aria-valuetext')||e.getAttribute('aria-valuenow')) out.value??=e.getAttribute('aria-valuetext')||Number(e.getAttribute('aria-valuenow'));
        if(e.disabled || e.getAttribute('aria-disabled')==='true') out.disabled=true;
        if(e===this.doc.activeElement) out.focused=true;
        return out;
    }
    controls() {
        const {root}=this,found=[...root.querySelectorAll(CONTROLS)];
        // Rows and marks that answer a click without being a button.
        for(const e of root.querySelectorAll('*')) if((e.onclick || e.onpointerdown) && !e.matches(CONTROLS) && !e.querySelector(CONTROLS)) found.push(e);
        if(this.host.outer && !this.dialog) found.push(this.host.outer);
        return found.filter(e=>this.visible(e) && !(e.tagName==='CANVAS' && e.closest('button,[aria-hidden=true]')))
            .sort((a,b)=>a===b?0:a.compareDocumentPosition(b)&4?-1:1);
    }
    // Messages of the page: what just happened, and what is wrong.
    notices() {
        const list=[...this.doc.querySelectorAll('[role=alert],[role=status],[aria-live],.toast')].filter(e=>this.shown(e));
        return [...new Set(list.map(e=>clean(e.innerText,400)).filter(Boolean))];
    }
    around() {
        const {dialog}=this,out={...this.host.about?.()};
        if(dialog) {
            const head=dialog.querySelector('h1,h2,h3');
            out.dialog={title:clean(head?words(head,'button'):dialog.getAttribute('aria-label')),text:clean(dialog.innerText,2500)};
        }
        const notices=this.notices();
        if(notices.length) out.notices=notices;
        return out;
    }
    look({query,limit=120,offset=0,includeText=false}={}) {
        const want=clean(query).toLowerCase();
        const all=this.controls().map(e=>this.describe(e)).filter(item=>!want
            || [item.name,item.group,item.hint,item.ref,typeof item.value==='object'?'':item.value].some(text=>String(text??'').toLowerCase().includes(want)));
        const out={...this.around(),controls:all.slice(offset,offset+limit),total:all.length};
        if(offset+limit<all.length) out.nextOffset=offset+limit;
        if(includeText && !out.dialog) out.text=clean((this.host.textOf?.(this.doc)||this.root).innerText,6000);
        return out;
    }
    // ---- use it --------------------------------------------------------------------
    // What is wrong with a step before any step is done.
    check({action,ref,keys,value,files,to,toAtom,toRef}) {
        if(action==='press') {
            if(!keys) throw Error('keys is missing.');
            return keysOf(keys,this.mac);
        }
        if(!ref) throw Error('ref is missing.');
        if(action==='set' && value===undefined) throw Error('value is missing.');
        if(action==='files' && !files?.length) throw Error('Give paths.');
        if(action==='drag' && !to && toAtom===undefined && !toRef) throw Error('Give to, toAtom or toRef.');
    }
    // A control after the steps: enough to see what they did.
    after() {
        return [...this.used].map(([ref,name])=>{
            const out={ref,name};
            let e;
            try {e=this.find(ref);} catch {return {...out,gone:true};}
            const now=this.describe(e);
            for(const key of ['value','checked','pressed','selected','expanded','disabled','invalid']) if(now[key]!==undefined) out[key]=now[key];
            return out;
        });
    }
    async act({steps,includeControls=false}) {
        steps.forEach((step,k)=>{
            try {this.check(step);} catch(error) {
                throw Object.assign(Error(`Step ${k+1} (${step.action}): ${error.message} Nothing was done.`),{code:'not_possible',outcome:'not_applied'});
            }
        });
        const moving=this.host.underWay?.();
        this.used=new Map();
        const {view}=this,element=view.Element.prototype,anchor=view.HTMLAnchorElement.prototype,input=view.HTMLInputElement.prototype;
        const kept={set:element.setPointerCapture,release:element.releasePointerCapture,has:element.hasPointerCapture,anchor:anchor.click};
        // A button here may open the file chooser of the document in another frame.
        const inputs=[...new Set([input,...(this.host.windows?.()||[]).map(w=>w.HTMLInputElement.prototype)])].map(proto=>[proto,proto.click]);
        const driver=this,before=new Set(this.notices());
        this.saved=[];
        this.chooser=null;
        this.captured=null;
        // Our pointer is no device, so the page may hold it only here.
        element.setPointerCapture=function(id) {if(id===POINTER) driver.captured=this; else return kept.set.call(this,id);};
        element.releasePointerCapture=function(id) {if(id===POINTER) driver.captured=null; else return kept.release.call(this,id);};
        element.hasPointerCapture=function(id) {return id===POINTER?driver.captured===this:kept.has.call(this,id);};
        anchor.click=function() {return this.hasAttribute('download')?driver.take(this):kept.anchor.call(this);};
        for(const [proto,click] of inputs) proto.click=function() {
            if(this.type!=='file') return click.call(this);
            driver.choose(this);
        };
        const link=event=>{
            const a=event.target.closest?.('a[download]');
            if(a && !event.isTrusted) {event.preventDefault();this.take(a);}
        };
        this.doc.addEventListener('click',link,true);
        let done=0,problem=null;
        try {
            for(const step of steps) {
                try {
                    this.files=null;
                    this.acted=false;
                    await this.step(step);
                    await this.settle();
                } catch(error) {
                    problem=`Step ${done+1} (${step.action}${step.ref?' '+step.ref:''}): ${error.message||error}`;
                    // A move that waits for its end would take the next click as its end.
                    const begun=!moving && this.host.underWay?.();
                    if(begun) {
                        this.host.cancel();
                        problem+=` The ${begun} that these steps began was cancelled.`;
                    }
                    break;
                }
                done++;
            }
            await Promise.all(this.saved.map(file=>file.ready));
        } finally {
            Object.assign(element,{setPointerCapture:kept.set,releasePointerCapture:kept.release,hasPointerCapture:kept.has});
            anchor.click=kept.anchor;
            for(const [proto,click] of inputs) proto.click=click;
            this.doc.removeEventListener('click',link,true);
        }
        if(problem && !done) throw Object.assign(Error(problem+(this.acted?' It may have had an effect all the same. Look before you go on.':' Nothing was done.')),
            {code:'not_possible',outcome:this.acted?'unknown':'not_applied'});
        const out={done,...this.around()};
        if(out.notices) {
            out.newNotices=out.notices.filter(text=>!before.has(text));
            delete out.notices;
            if(!out.newNotices.length) delete out.newNotices;
        }
        if(problem) Object.assign(out,{stoppedAt:done+1,problem:problem+(this.acted?' It may have had an effect all the same. Look before you go on.':'')});
        const open=this.host.underWay?.();
        if(open) out.underWay={what:open,next:'Press Enter to keep it, or Escape to cancel. The next click in the 3D view keeps it too.'};
        if(this.used.size) out.controlsUsed=this.after();
        if(this.chooser) out.needsFiles={ref:this.ref(this.chosenBy||this.chooser),accepts:this.chooser.accept||undefined,multiple:this.chooser.multiple,
            next:'Use action files with this ref and the paths.'};
        const files=this.saved.map(({name,blob})=>({name,blob})).filter(file=>file.blob);
        if(files.length) out.files=files;
        if(includeControls) out.controls=this.controls().slice(0,160).map(e=>this.describe(e));
        return out;
    }
    take(a) {
        const file={name:a.download||'file',blob:null};
        file.ready=fetch(a.href).then(res=>res.blob()).then(blob=>{file.blob=blob;});
        this.saved.push(file);
    }
    choose(input) {
        // A chooser that is not on this page is reached by the control that opened it.
        if(!this.files) {this.chooser=input;this.chosenBy=input.isConnected && input.ownerDocument===this.doc?input:this.pressed;return;}
        const {files}=this;
        this.files=null;
        this.give(input,files);
    }
    give(input,files) {
        if(files.length>1 && !input.multiple) throw Error('This chooser takes one file.');
        const data=new this.view.DataTransfer();
        this.acted=true;
        for(const file of files) data.items.add(new this.view.File([file],file.name,{lastModified:file.lastModified}));
        input.files=data.files;
        for(const type of ['input','change']) input.dispatchEvent(new this.view.Event(type,{bubbles:true}));
    }
    async step(step) {
        const {action}=step;
        if(action==='press') return this.press(step);
        const e=this.find(step.ref);
        this.pressed=e;
        if(e!==this.host.canvas) this.used.set(step.ref,this.title(e));
        if(!(action==='files' && e.type==='file')) {
            if(e.closest('[inert]') || this.dialog && !this.dialog.contains(e)) throw Error(this.dialog?'A dialog is open. Answer it first.':'It cannot be used now.');
            if(!this.visible(e)) throw Error('It is not on the screen.');
            if(e.disabled || e.getAttribute('aria-disabled')==='true') throw Error('It is disabled now.');
        }
        if(action==='set') {
            const field=e.matches('input,textarea') && !TOGGLES.includes(this.role(e)),before=e.value,notices=new Set(this.notices());
            const back=()=>{
                e.value=before;
                for(const type of ['input','change']) e.dispatchEvent(new this.view.Event(type,{bubbles:true}));
            };
            await this.set(e,step.value);
            if(!field) return;
            // A value that the app refuses does not stay in the field.
            await this.settle();
            if(!e.isConnected || !(e.getAttribute('aria-invalid')==='true' || this.host.refused?.(e))) return;
            const why=this.notices().filter(text=>!notices.has(text)).join(' ');
            back();
            await this.settle();
            throw Error(`${this.title(e)} was refused${why?': '+why:'.'} It has its former value ${before} again.`);
        }
        if(action==='files') {
            if(e.type==='file') return this.give(e,step.files);
            if(e===this.host.canvas) return this.drop(e,step.files);
            this.files=step.files;
            await this.click(e,step);
            await this.settle();
            if(this.files) {this.files=null;throw Error('This control opened no file chooser.');}
            return;
        }
        if(action==='click') return this.click(e,step);
        if(action==='double-click') return this.click(e,step,2);
        if(action==='right-click') return this.click(e,{...step,button:'right'});
        if(action==='hover') {
            const at=await this.place(e,step);
            this.pointer('pointermove',at,step);
            return wait(350);
        }
        if(action==='wheel') return this.wheel(e,step);
        if(action==='drag') return this.drag(e,step);
        throw Error('Unknown action.');
    }
    // The point of a control on the screen, and what lies there on top.
    async place(e,{at,atom}={},free=false) {
        const seen=this.shown(e)?e:[...e.labels||[]].find(label=>this.shown(label))||e;
        if(seen!==this.host.canvas) seen.scrollIntoView({block:'nearest',inline:'nearest'});
        let [x,y]=[0,0];
        if(atom!==undefined) {
            if(e!==this.host.canvas) throw Error('atom is for the 3D view.');
            [x,y]=this.host.atomPoint(atom);
        } else {
            const box=seen.getBoundingClientRect(),[fx,fy]=at||[.5,.5];
            x=box.left+Math.min(box.width-1,Math.max(1,fx*box.width));
            y=box.top+Math.min(box.height-1,Math.max(1,fy*box.height));
        }
        const top=this.doc.elementFromPoint(x,y),layer=top && this.layered(seen,top);
        if(!top && !free) throw Error('That point is outside the window.');
        if(!free && top && !layer && !seen.contains(top) && !top.contains(seen) && !e.contains(top) && !seen.closest('label')?.contains(top)) {
            const over=this.controls().find(c=>c.contains(top));
            throw Error(`${over?`${this.ref(over)} (${this.title(over)})`:this.title(top)||top.tagName.toLowerCase()} covers it.`);
        }
        // A mark inside the control gets the event first, as with a real pointer.
        return {x,y,target:layer || seen.contains(top)?top:seen};
    }
    // A drawing can have more than one layer: marks and a plane for the pointer lie on
    // its picture, all in one box that answers for them.
    layered(e,top) {
        if(e.tagName!=='CANVAS' || e===this.host.canvas) return false;
        return e.parentElement.contains(top) && !e.parentElement.matches('body,dialog,section,form');
    }
    options({x,y},{button='left',modifiers=[]}={}) {
        const which=['left','middle','right'].indexOf(button);
        return {bubbles:true,cancelable:true,composed:true,view:this.view,clientX:x,clientY:y,screenX:x,screenY:y,button:which,
            shiftKey:modifiers.includes('Shift'),ctrlKey:modifiers.includes('Control'),altKey:modifiers.includes('Alt'),metaKey:modifiers.includes('Meta')};
    }
    // One movement of the pointer with the mouse events that belong to it.
    pointer(type,at,step={},extra={}) {
        const {view}=this,target=this.captured?.isConnected?this.captured:at.target,o=this.options(at,step),bit=[1,4,2][o.button];
        const down=type==='pointerdown' || type==='pointermove' && extra.held,init={...o,...extra,buttons:down?bit:0,...(type==='pointermove'?{button:-1}:{})};
        const passed=target.dispatchEvent(new view.PointerEvent(type,{...init,pointerId:POINTER,pointerType:'mouse',isPrimary:true,pressure:down?.5:0}));
        if(type==='pointerdown') {this.blocked=!passed;this.acted=true;}
        if(!this.blocked || type==='pointermove') {
            const mouse=target.dispatchEvent(new view.MouseEvent(type.replace('pointer','mouse'),{...init,button:o.button}));
            if(type==='pointerdown' && mouse) {
                const focus=target.closest('button,input,select,textarea,a[href],[tabindex],summary,label');
                if(focus?.tagName!=='LABEL') focus?.focus({preventScroll:true});
            }
        }
        if(type==='pointerup' || type==='pointercancel') this.captured=null;
        return target;
    }
    async click(e,step={},times=1) {
        const at=await this.place(e,step),right=step.button==='right';
        this.pointer('pointermove',at,step);
        for(let n=1;n<=times;n++) {
            this.pointer('pointerdown',at,step,{detail:n});
            await wait(20);
            this.pointer('pointerup',at,step,{detail:n});
            const o={...this.options(at,step),detail:n},target=at.target.isConnected?at.target:null;
            target?.dispatchEvent(new this.view.PointerEvent(right?'contextmenu':step.button==='middle'?'auxclick':'click',{...o,pointerId:POINTER,pointerType:'mouse'}));
            if(times>1) await wait(60);
        }
        if(times===2) at.target.dispatchEvent(new this.view.MouseEvent('dblclick',{...this.options(at,step),detail:2}));
        if(e.type==='range' && !right && step.at) this.slide(e,at,'input','change');
    }
    // The browser moves the knob of a slider only for a real pointer.
    slide(e,{x,y},...types) {
        const box=e.getBoundingClientRect(),upright=box.height>box.width*1.5,low=Number(e.min||0),high=Number(e.max||100);
        const share=upright?(box.bottom-y)/box.height:(x-box.left)/box.width;
        e.value=String(low+(high-low)*Math.min(1,Math.max(0,share)));
        for(const type of types) e.dispatchEvent(new this.view.Event(type,{bubbles:true}));
    }
    async drag(e,step) {
        const from=await this.place(e,step);
        let to;
        if(step.toRef) {
            const over=this.find(step.toRef);
            to=await this.place(over,{at:step.to||over===this.host.outer&&this.free(over)||undefined},true);
        }
        else if(step.toAtom!==undefined) to=await this.place(e,{atom:step.toAtom},true);
        else to=await this.place(e,{at:step.to},true);
        if(e.draggable && !e.matches('a,img')) return this.carry(e,from,to);
        const held={held:true},spot=t=>({x:from.x+(to.x-from.x)*t,y:from.y+(to.y-from.y)*t,target:from.target});
        this.pointer('pointermove',from,step);
        this.pointer('pointerdown',from,step);
        for(let k=1;k<=12;k++) {
            await wait(16);
            this.pointer('pointermove',spot(k/12),step,held);
            if(e.type==='range') this.slide(e,spot(k/12),'input');
        }
        await wait(40);
        this.pointer('pointerup',spot(1),step);
        if(e.type==='range') this.slide(e,spot(1),'change');
    }
    // A place of the page in a frame that nothing covers.
    free(e) {
        const box=e.getBoundingClientRect(),places=[.5,.7,.3,.85,.15].flatMap(x=>[.5,.7,.3,.85,.15].map(y=>[x,y]));
        return places.find(([x,y])=>this.doc.elementFromPoint(box.left+x*box.width,box.top+y*box.height)===e);
    }
    // Files from another program, let go over the page.
    drop(e,files) {
        const {view}=this,data=new view.DataTransfer(),box=e.getBoundingClientRect(),at={x:box.left+box.width/2,y:box.top+box.height/2};
        for(const file of files) data.items.add(new view.File([file],file.name,{lastModified:file.lastModified}));
        this.acted=true;
        for(const type of ['dragenter','dragover','drop']) e.dispatchEvent(new view.DragEvent(type,{...this.options(at),dataTransfer:data}));
    }
    // Drag and drop of the page itself, as with the document tabs.
    carry(e,from,to) {
        const {view}=this,data=new view.DataTransfer(),over=this.doc.elementFromPoint(to.x,to.y)||e;
        const send=(type,target,at)=>target.dispatchEvent(new view.DragEvent(type,{...this.options(at),dataTransfer:data}));
        if(!send('dragstart',e,from)) return;
        for(const type of ['dragenter','dragover','drop']) send(type,over,to);
        send('dragend',e,to);
    }
    async wheel(e,step) {
        const at=await this.place(e,step),o={...this.options(at,step),deltaY:step.delta??120,deltaMode:0};
        this.acted=true;
        if(!at.target.dispatchEvent(new this.view.WheelEvent('wheel',o))) return;
        for(let box=at.target;box;box=box.parentElement) if(box.scrollHeight>box.clientHeight+1 && /auto|scroll/.test(this.view.getComputedStyle(box).overflowY)) {
            box.scrollTop+=o.deltaY;
            return;
        }
    }
    async set(e,value) {
        const role=this.role(e),state=()=>e.matches('input')?e.checked:(e.getAttribute('aria-checked')??e.getAttribute('aria-pressed'))==='true';
        if(TOGGLES.includes(role) || e.hasAttribute('aria-pressed')) {
            if(typeof value!=='boolean') throw Error('value must be true or false.');
            if(state()===value) return;
            if(role==='radio' && !value) throw Error('Choose another option of this group instead.');
            await this.click(e);
            await this.settle();
            if(e.isConnected && state()!==value) throw Error('It did not change.');
            return;
        }
        if(e.tagName==='SUMMARY') {
            if(e.parentElement.open!==value) await this.click(e);
            return;
        }
        if(e.tagName==='SELECT') {
            const text=String(value),options=[...e.options].filter(o=>!o.disabled);
            const found=options.find(o=>o.value===text)||options.find(o=>clean(o.textContent)===text)||options.find(o=>clean(o.textContent).toLowerCase()===text.toLowerCase());
            if(!found) throw Error(`It has no choice ${text}. Here: ${options.slice(0,30).map(o=>clean(o.textContent,60)).join(', ')}.`);
            e.focus({preventScroll:true});
            found.selected=true;
        } else if(e.matches('input,textarea')) {
            if(e.readOnly) throw Error('It is read-only.');
            e.focus({preventScroll:true});
            const before=e.value,refuse=text=>{e.value=before;throw Error(text);};
            // The field of the page itself, so that a script that watches value sees it too.
            e.value=String(value);
            if(['number','range'].includes(e.type) && e.value==='' && String(value)!=='') refuse('It takes a number.');
            if(e.type==='range' && Math.abs(Number(e.value)-Number(value))>Number(e.step||1)) refuse(`It goes from ${e.min||0} to ${e.max||100}.`);
            const {rangeUnderflow,rangeOverflow,valueMissing,patternMismatch}=e.validity;
            if(rangeUnderflow || rangeOverflow) refuse(e.min!=='' && e.max!==''?`It goes from ${e.min} to ${e.max}.`:rangeUnderflow?`The least value is ${e.min}.`:`The largest value is ${e.max}.`);
            if(valueMissing) refuse('It cannot be empty.');
            if(patternMismatch) refuse(e.title||'It does not take this text.');
        } else throw Error('It takes no value. Use click or drag.');
        this.acted=true;
        for(const type of ['input','change']) e.dispatchEvent(new this.view.Event(type,{bubbles:true}));
    }
    async press({ref,keys}) {
        if(ref) {
            const e=this.find(ref);
            if(this.dialog && !this.dialog.contains(e)) throw Error('A dialog is open. Answer it first.');
            e.focus({preventScroll:true});
        }
        for(const key of keysOf(keys,this.mac)) {
            await this.key(key);
            await wait(30);
        }
    }
    async key({key,code,mods}) {
        const {view,doc}=this;
        const target=doc.activeElement||doc.body;
        if(/^[zy]$/i.test(key) && (mods.has('Meta') || mods.has('Control')) && target.matches('textarea,input:not([type=checkbox],[type=radio],[type=range],[type=color],[type=file],[type=button],[type=submit])'))
            throw Error('A text field has the focus, and there these keys undo only typing. Give the ref of the 3D view or use vase_undo.');
        this.acted=true;
        const init={key,code,bubbles:true,cancelable:true,composed:true,view,shiftKey:mods.has('Shift'),ctrlKey:mods.has('Control'),altKey:mods.has('Alt'),metaKey:mods.has('Meta')};
        const free=target.dispatchEvent(new view.KeyboardEvent('keydown',init));
        // What the browser itself does with a key that the page leaves alone.
        if(free && !mods.has('Control') && !mods.has('Alt') && !mods.has('Meta')) this.natural(target,key);
        target.dispatchEvent(new view.KeyboardEvent('keyup',init));
    }
    natural(target,key) {
        const {view,doc}=this,typed=target.matches?.('textarea,input:not([type=checkbox],[type=radio],[type=range],[type=color],[type=file],[type=button],[type=submit])');
        const change=(...types)=>{for(const type of types) target.dispatchEvent(new view.Event(type,{bubbles:true}));};
        if(key==='Escape') {
            const box=[...doc.querySelectorAll('dialog[open]')].pop();
            if(box && box.dispatchEvent(new view.Event('cancel',{cancelable:true}))) box.close();
        } else if((key==='Enter' || key===' ') && target.matches?.('button,summary,a[href]') || key===' ' && target.matches?.('input[type=checkbox],input[type=radio]')) target.click();
        else if(key==='Enter' && typed && target.tagName==='INPUT') {
            change('change');
            target.form?.requestSubmit?.();
        } else if(key==='Tab') {
            const list=this.controls().filter(e=>e.tabIndex>=0 && !e.disabled),at=list.indexOf(target);
            list[(at+1)%list.length]?.focus();
        } else if(typed && key==='Backspace') {target.value=target.value.slice(0,-1);change('input');}
        else if(typed && key.length===1) {target.value+=key;change('input');}
        else if(target.matches?.('input[type=range],input[type=number]') && /^Arrow(Up|Down|Left|Right)$/.test(key)) {
            target[/Up|Right/.test(key)?'stepUp':'stepDown']();
            change('input','change');
        } else if(target.tagName==='SELECT' && /^Arrow(Up|Down)$/.test(key)) {
            const next=target.selectedIndex+(key==='ArrowDown'?1:-1);
            if(target.options[next]) {target.selectedIndex=next;change('input','change');}
        }
    }
    // Until the page is at rest: no work in progress, and nothing changes any more.
    async settle() {
        const {doc}=this,start=performance.now();
        let last=performance.now();
        const watch=new this.view.MutationObserver(()=>{last=performance.now();});
        watch.observe(doc.body,{subtree:true,childList:true,attributes:true,characterData:true});
        try {
            for(;;) {
                await wait(50);
                const now=performance.now(),busy=doc.body.dataset.busy || this.host.busy?.() || doc.querySelector('dialog[aria-busy=true]');
                if(busy ? now-start>240000 : now-last>160 || now-start>2500) return;
            }
        } finally {watch.disconnect();}
    }
}

// ---- a picture of the page ----------------------------------------------------------
// A browser gives no page a picture of itself, so a copy with its styles is drawn.
// The desktop app takes the real one.
export async function pagePicture(doc,{maxWidth=1600}={}) {
    const view=doc.defaultView,width=view.innerWidth,height=view.innerHeight;
    const from=[...doc.body.querySelectorAll('*')],copy=doc.body.cloneNode(true),to=[...copy.querySelectorAll('*')];
    const jobs=[],page=doc.scrollingElement;
    // What a panel is scrolled by. A box without a place of its own has it in its parts.
    const scrolled=(e,c,by)=>[...e.children].forEach((child,i)=>{
        const {display,position}=view.getComputedStyle(child);
        if(!c.children[i] || position==='fixed') return;
        if(display==='contents') scrolled(child,c.children[i],by);
        // Not through style: a form with a field of that name gives the field.
        else c.children[i].setAttribute('style',`${c.children[i].getAttribute('style')||''};translate:${by}`);
    });
    if(page?.scrollTop || page?.scrollLeft) scrolled(doc.body,copy,`${-page.scrollLeft}px ${-page.scrollTop}px`);
    from.forEach((e,i)=>{
        const c=to[i];
        if(!c) return;
        const box=e.getBoundingClientRect();
        const image=url=>{
            const img=doc.createElement('img');
            img.src=url;
            for(const name of ['id','class']) if(e.getAttribute(name)) img.setAttribute(name,e.getAttribute(name));
            img.style.cssText=c.style.cssText+`;width:${box.width}px;height:${box.height}px`;
            c.replaceWith(img);
        };
        if(e.tagName==='CANVAS') {
            if(e.width && e.height && box.width) try {e.redraw?.();image(e.toDataURL());} catch {}
        } else if(e.tagName==='IFRAME') {
            if(box.width && box.height && e.contentDocument?.body) jobs.push(pagePicture(e.contentDocument,{maxWidth:4000}).then(blob=>dataUrl(blob)).then(image).catch(()=>{}));
        } else if(e.tagName==='IMG') {
            if(box.width) jobs.push(fetch(e.currentSrc||e.src).then(res=>res.blob()).then(dataUrl).then(url=>{c.removeAttribute('srcset');c.setAttribute('src',url);}).catch(()=>{}));
        } else if(e.tagName==='INPUT') {
            c.setAttribute('value',e.value);
            c.toggleAttribute('checked',e.checked);
        } else if(e.tagName==='TEXTAREA') c.textContent=e.value;
        else if(e.tagName==='SELECT') [...c.options].forEach((o,k)=>o.toggleAttribute('selected',k===e.selectedIndex));
        else if(e.tagName==='SCRIPT') c.remove();
        if(e.scrollTop || e.scrollLeft) scrolled(e,c,`${-e.scrollLeft}px ${-e.scrollTop}px`);
        // The top layer exists only in the page itself.
        if(e.tagName==='DIALOG' && e.open) c.style.cssText+=`;position:fixed;margin:0;left:${box.left}px;top:${box.top}px;width:${box.width}px;height:${box.height}px;z-index:2147483647`;
    });
    await Promise.all(jobs);
    const css=[...doc.styleSheets].map(sheet=>{try {return [...sheet.cssRules].map(rule=>rule.cssText).join('\n');} catch {return '';}}).join('\n');
    const html=doc.createElement('html'),part=name=>doc.createElementNS('http://www.w3.org/2000/svg',name),svg=part('svg'),frame=part('foreignObject');
    // Rules for :root belong to the outermost element, which is the svg here.
    for(const {name,value} of doc.documentElement.attributes) for(const e of [html,svg]) e.setAttribute(name,value);
    for(const [name,value] of [['width',width],['height',height]]) {svg.setAttribute(name,value);frame.setAttribute(name,value);}
    const style=doc.createElement('style');
    style.textContent=css+`\nhtml,body{width:${width}px;height:${height}px;margin:0}*{animation:none!important;transition:none!important}`;
    html.append(style,copy);
    frame.append(html);
    svg.append(frame);
    const scale=Math.min(1,maxWidth/width);
    const img=new view.Image();
    img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new view.XMLSerializer().serializeToString(svg));
    await img.decode();
    const canvas=doc.createElement('canvas');
    canvas.width=Math.round(width*scale);
    canvas.height=Math.round(height*scale);
    const paint=canvas.getContext('2d');
    paint.fillStyle=view.getComputedStyle(doc.body).backgroundColor||'#fff';
    paint.fillRect(0,0,canvas.width,canvas.height);
    paint.drawImage(img,0,0,canvas.width,canvas.height);
    return new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(Error('The picture could not be drawn.')),'image/png'));
}
const dataUrl=blob=>new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result);
    reader.onerror=()=>reject(reader.error);
    reader.readAsDataURL(blob);
});

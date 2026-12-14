/* A small stand-in for File Explorer / Finder used by the tutorial. Files are
   bundled samples served by /api/tutorial/assets; dropping them on the editor
   runs the editor's real open-files flow, exactly as an OS drop would.

   Selection follows the operating system: click, Shift+click for a range,
   Ctrl/⌘+click to toggle, Ctrl/⌘+A for all, arrow keys (with Shift), and a
   selection rectangle dragged from empty space. */

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const COLORS = { traj: '#4f7cff', xyz: '#13a07a', vase: '#d9822b', vasp: '#9b59d0', cif: '#c0392b', html: '#e67e22' };

function fileIcon(name) {
    const ext = (name.split('.').pop() || '').toLowerCase();
    const color = COLORS[ext] || (/^(LOCPOT|CHGCAR|POSCAR|CONTCAR)/.test(name) ? '#9b59d0' : '#7a8594');
    const tag = (COLORS[ext] ? ext : name.slice(0, 3)).toUpperCase().slice(0, 4);
    return `<svg viewBox="0 0 18 18" aria-hidden="true"><path d="M3.5 1.5h7l4 4v11h-11z" fill="#fff" stroke="#9aa3ae"/><path d="M10.5 1.5v4h4" fill="none" stroke="#9aa3ae"/><rect x="1.5" y="9" width="12" height="6" rx="1.2" fill="${color}"/><text x="7.5" y="13.6" font-size="4.3" font-family="Segoe UI,Arial" font-weight="700" fill="#fff" text-anchor="middle">${esc(tag)}</text></svg>`;
}
const folderIcon = '<svg width="16" height="16" viewBox="0 0 16 16"><path d="M1.5 3.5h5l1.5 1.5h6.5v8h-13z" fill="#f4c447" stroke="#d6a523"/></svg>';
const sizeText = bytes => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

const TEXT = {
    en: {
        favorites: 'Favorites', recents: 'Recents', desktop: 'Desktop', documents: 'Documents', downloads: 'Downloads', home: 'Home', pc: 'This PC',
        name: 'Name', type: 'Type', size: 'Size', items: n => `${n} items`, selected: n => `${n} selected`,
        files: n => `${n} files`, drop: 'Drop to open in v_ase',
        tip: mod => `<kbd>Shift</kbd>+click: range · <kbd>${mod}</kbd>+click: add/remove · drag on empty space: box select`,
    },
    ko: {
        favorites: '즐겨찾기', recents: '최근 항목', desktop: '데스크탑', documents: '문서', downloads: '다운로드', home: '홈', pc: '내 PC',
        name: '이름', type: '유형', size: '크기', items: n => `${n}개 항목`, selected: n => `${n}개 선택됨`,
        files: n => `파일 ${n}개`, drop: '놓으면 v_ase에서 열립니다',
        tip: mod => `<kbd>Shift</kbd>+클릭: 범위 선택 · <kbd>${mod}</kbd>+클릭: 추가/해제 · 빈 곳 드래그: 영역 선택`,
    },
};

export function createExplorer({ files, folder = 'v_ase tutorial samples', engine, ctx, root, picker = null, accept = null, onSettled = null, at = null }) {
    const mac = engine.platform.mac;
    const tx = TEXT[engine.lang] || TEXT.en;
    const el = document.createElement('section');
    el.className = `vg-explorer ${mac ? 'vgx-mac' : ''}`;
    el.setAttribute('aria-label', mac ? 'Finder' : 'File Explorer');
    el.innerHTML = mac ? `
        <div class="vgx-title"><span class="vgx-lights"><span></span><span></span><span></span></span><b>${esc(folder)}</b></div>
        <div class="vgx-main">
            <div class="vgx-side"><div style="opacity:.6;font-size:11px">${tx.favorites}</div><div>${tx.recents}</div><div>${tx.desktop}</div><div class="vgx-on">${folderIcon}${tx.documents}</div><div>${tx.downloads}</div></div>
            <div class="vgx-list" tabindex="0" role="listbox" aria-multiselectable="true"></div>
        </div>
        <div class="vgx-tip">${tx.tip('⌘')}</div>
        <div class="vgx-foot"></div>` : `
        <div class="vgx-title">${folderIcon}<b>${esc(folder)}</b><span class="vgx-winbtns"><span>&#8212;</span><span>&#9633;</span><span>&#10005;</span></span></div>
        <div class="vgx-bar"><span style="opacity:.6">&larr; &rarr; &uarr;</span><div class="vgx-crumb">${folderIcon}${tx.pc} <em>›</em> ${tx.documents} <em>›</em> ${esc(folder)}</div></div>
        <div class="vgx-main">
            <div class="vgx-side"><div>${tx.home}</div><div>${tx.desktop}</div><div>${tx.downloads}</div><div class="vgx-on">${folderIcon}${tx.documents}</div><div>${tx.pc}</div></div>
            <div class="vgx-list" tabindex="0" role="listbox" aria-multiselectable="true"></div>
        </div>
        <div class="vgx-tip">${tx.tip('Ctrl')}</div>
        <div class="vgx-foot"></div>`;
    root.appendChild(el);
    const list = el.querySelector('.vgx-list');
    const foot = el.querySelector('.vgx-foot');
    const names = files.map(file => file.name);
    const selected = new Set();
    let anchor = null, focus = null;

    list.innerHTML = `<div class="vgx-head"><span>${tx.name}</span><span>${tx.type}</span><span>${tx.size}</span></div>` + files.map(file => `
        <div class="vgx-row ${file.hint ? 'vgx-hint' : ''}" data-name="${esc(file.name)}" role="option" aria-selected="false">
            <span class="vgx-name">${fileIcon(file.name)}${esc(file.name)}</span>
            <span class="vgx-meta">${esc(file.type || 'File')}</span>
            <span class="vgx-meta">${sizeText(file.size || 1024)}</span>
        </div>`).join('');
    const rows = () => [...list.querySelectorAll('.vgx-row')];
    // Rows are updated in place, never rebuilt, so a click sequence is never
    // interrupted by new elements under the pointer.
    function render() {
        for (const row of rows()) {
            const on = selected.has(row.dataset.name);
            row.classList.toggle('vgx-sel', on);
            row.classList.toggle('vgx-focus', row.dataset.name === focus);
            row.setAttribute('aria-selected', String(on));
        }
        foot.textContent = selected.size ? `${tx.items(files.length)}    ${tx.selected(selected.size)}` : tx.items(files.length);
    }
    render();

    const width = 520, height = Math.min(innerHeight - 160, 166 + files.length * 28);
    el.style.height = `${height}px`;
    const place = at || { x: 24, y: Math.max(70, Math.min(140, innerHeight - height - 80)) };
    el.style.left = `${place.x}px`; el.style.top = `${place.y}px`;

    // Move the window by its title bar, as on the desktop.
    const title = el.querySelector('.vgx-title');
    title.addEventListener('pointerdown', event => {
        const start = { x: event.clientX, y: event.clientY, left: el.offsetLeft, top: el.offsetTop };
        try { title.setPointerCapture(event.pointerId); } catch {}
        const move = e => {
            el.style.left = `${Math.min(innerWidth - 80, Math.max(-width + 120, start.left + e.clientX - start.x))}px`;
            el.style.top = `${Math.min(innerHeight - 40, Math.max(0, start.top + e.clientY - start.y))}px`;
        };
        const up = () => { title.removeEventListener('pointermove', move); title.removeEventListener('pointerup', up); };
        title.addEventListener('pointermove', move); title.addEventListener('pointerup', up);
    });

    if (picker) return folderPicker(el, list, foot, folder, files, engine, picker);

    const selectRange = (from, to, keep) => {
        const [a, b] = [names.indexOf(from), names.indexOf(to)].sort((x, y) => x - y);
        if (!keep) selected.clear();
        if (a < 0 || b < 0) { selected.add(to); return; }
        names.slice(a, b + 1).forEach(n => selected.add(n));
    };

    list.addEventListener('keydown', event => {
        const additive = event.ctrlKey || event.metaKey;
        if (additive && event.key.toLowerCase() === 'a') {
            event.preventDefault(); names.forEach(n => selected.add(n)); render(); return;
        }
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === 'Home' || event.key === 'End') {
            event.preventDefault();
            const i = focus ? names.indexOf(focus) : -1;
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? names.length - 1
                : Math.max(0, Math.min(names.length - 1, i + (event.key === 'ArrowDown' ? 1 : -1)));
            focus = names[next];
            if (event.shiftKey) selectRange(anchor || names[Math.max(0, i)], focus, additive);
            else if (!additive) { selected.clear(); selected.add(focus); anchor = focus; }
            render();
        }
        if (event.key === ' ' && additive && focus) { event.preventDefault(); selected.has(focus) ? selected.delete(focus) : selected.add(focus); render(); }
    });

    const frameRect = () => {
        const frame = ctx.frame;
        if (!frame) return null;
        const r = frame.getBoundingClientRect();
        return { x: r.left, y: r.top, w: r.width, h: r.height };
    };
    const hint = document.createElement('div');
    hint.className = 'vg-drop-hint';
    hint.innerHTML = `<span>${tx.drop}</span>`;
    root.appendChild(hint);

    // Keep events in the top document even if Chromium loses pointer capture
    // crossing an editor iframe. A cancelled gesture must never count as a drop.
    let endGesture = null;
    let pending = false;
    function track(event, move, finish) {
        const id = event.pointerId;
        const controller = new AbortController();
        const options = { capture: true, signal: controller.signal };
        const end = e => {
            if (e?.pointerId != null && e.pointerId !== id) return;
            controller.abort();
            endGesture = null;
            root.classList.remove('vg-tracking');
            if (list.isConnected && list.hasPointerCapture(id)) list.releasePointerCapture(id);
            finish(e?.type === 'pointerup' ? e : null);
        };
        endGesture = end;
        root.classList.add('vg-tracking');
        window.addEventListener('pointermove', e => { if (e.pointerId === id) move(e); }, options);
        for (const type of ['pointerup', 'pointercancel']) window.addEventListener(type, end, options);
        window.addEventListener('blur', end, { signal: controller.signal });
        list.addEventListener('lostpointercapture', end, options);
        window.addEventListener('keydown', e => {
            if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); end(); }
        }, options);
        try { list.setPointerCapture(id); } catch {}
    }

    /* Box selection from empty space in the list. */
    function marquee(event) {
        const additive = event.ctrlKey || event.metaKey || event.shiftKey;
        const base = additive ? new Set(selected) : new Set();
        const box = document.createElement('div');
        box.className = 'vgx-marquee';
        list.appendChild(box);
        const lr = () => list.getBoundingClientRect();
        const start = { x: event.clientX - lr().left + list.scrollLeft, y: event.clientY - lr().top + list.scrollTop };
        const move = e => {
            const r = lr();
            const x = e.clientX - r.left + list.scrollLeft, y = e.clientY - r.top + list.scrollTop;
            const x0 = Math.min(x, start.x), y0 = Math.min(y, start.y), x1 = Math.max(x, start.x), y1 = Math.max(y, start.y);
            Object.assign(box.style, { left: `${x0}px`, top: `${y0}px`, width: `${x1 - x0}px`, height: `${y1 - y0}px` });
            selected.clear(); base.forEach(n => selected.add(n));
            for (const row of rows()) {
                const top = row.offsetTop, bottom = top + row.offsetHeight;
                if (bottom > y0 && top < y1 && x1 > 4) selected.add(row.dataset.name);
            }
            render();
        };
        const up = e => {
            box.remove();
            if (!e) { selected.clear(); base.forEach(n => selected.add(n)); render(); return; }
            const first = names.find(n => selected.has(n));
            if (first) { anchor = first; focus = first; render(); }
        };
        track(event, move, up);
    }

    list.addEventListener('pointerdown', event => {
        if (event.button !== 0 || endGesture || pending) return;
        engine.stopDemo();
        list.focus({ preventScroll: true });
        const row = event.target.closest('.vgx-row');
        if (!row) {
            if (event.target.closest('.vgx-head')) return;
            event.preventDefault();
            marquee(event);
            return;
        }
        event.preventDefault();
        const name = row.dataset.name;
        const additive = event.ctrlKey || event.metaKey;
        const pressedSelected = selected.has(name) && !event.shiftKey && !additive;
        if (event.shiftKey) {
            selectRange(anchor || names.find(n => selected.has(n)) || name, name, additive);
            focus = name;
        } else if (additive) {
            selected.has(name) ? selected.delete(name) : selected.add(name);
            anchor = name; focus = name;
        } else if (!selected.has(name)) {
            selected.clear(); selected.add(name); anchor = name; focus = name;
        }
        render();
        const start = { x: event.clientX, y: event.clientY };
        let dragging = false;
        const ghost = engine.ghost;
        const over = e => {
            const r = frameRect();
            if (!r || e.clientX < r.x || e.clientX > r.x + r.w || e.clientY < r.y || e.clientY > r.y + r.h) return false;
            const er = el.getBoundingClientRect();
            return !(e.clientX >= er.left && e.clientX <= er.right && e.clientY >= er.top && e.clientY <= er.bottom);
        };
        const move = e => {
            if (!dragging && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 5) return;
            if (!selected.size) return;
            if (!dragging) {
                dragging = true;
                const chosen = names.filter(n => selected.has(n));
                ghost.innerHTML = `${fileIcon(chosen[0])}<span>${esc(chosen.length > 1 ? tx.files(chosen.length) : chosen[0])}</span>${chosen.length > 1 ? `<span class="vg-count">${chosen.length}</span>` : ''}`;
                ghost.hidden = false;
            }
            ghost.style.left = `${e.clientX}px`; ghost.style.top = `${e.clientY}px`;
            const r = frameRect();
            if (r) Object.assign(hint.style, { left: `${r.x + 10}px`, top: `${r.y + 10}px`, width: `${r.w - 20}px`, height: `${r.h - 20}px` });
            const isOver = over(e);
            hint.classList.toggle('vg-show', isOver);
            ctx.doc?.body?.classList.toggle('file-drag-over', isOver);
        };
        const up = e => {
            ghost.hidden = true;
            hint.classList.remove('vg-show');
            ctx.doc?.body?.classList.remove('file-drag-over');
            if (!e) return;
            if (!dragging) {
                // A plain click on an already selected row narrows the selection to it.
                if (pressedSelected) { selected.clear(); selected.add(name); anchor = name; focus = name; render(); }
                return;
            }
            if (!over(e)) return;
            void drop(names.filter(n => selected.has(n))).catch(error => engine.toast(error.message));
        };
        track(event, move, up);
    });

    async function drop(chosen) {
        if (pending || !el.isConnected) return;
        endGesture?.();
        const ordered = names.filter(n => chosen.includes(n));
        if (!ordered.length || (accept && !accept(ordered))) return;
        const step = engine.seq;
        const current = () => el.isConnected && step === engine.seq;
        const restore = () => {
            pending = false;
            if (current()) { el.hidden = false; engine.kick(); }
        };
        if (!engine.showing) engine.stopDemo();
        pending = true;
        el.hidden = true;
        try {
            const app = await ctx.ready();
            const entries = await Promise.all(ordered.map(async name => ({ file: await ctx.fetchSample(name) })));
            if (!current()) return;
            await engine.releaseOpenQueue();
            if (!current() || app !== ctx.app || ctx.modalOpen()) { restore(); return; }
            engine.lastDrop = { names: ordered, at: performance.now() };
            // Show me also needs to interact with this chooser, so return once
            // dispatched. Keep the same selection for a cancellation or retry.
            void app.showOpenFilesModal(entries, { dropped: true }).then(async () => {
                if (current()) await onSettled?.();
            }).catch(error => {
                if (current()) engine.toast(error.message || String(error));
            }).finally(restore);
            engine.kick();
        } catch (error) {
            restore();
            if (current()) throw error;
        }
    }

    return {
        el,
        get pending() { return pending; },
        rect() { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; },
        rowRect(name) {
            if (el.hidden) return null;
            const row = rows().find(node => node.dataset.name === name);
            if (!row) return null;
            const r = row.getBoundingClientRect();
            return { x: r.left, y: r.top, w: r.width, h: r.height };
        },
        select(list) { selected.clear(); list.forEach(n => selected.add(n)); anchor = list[0] || null; focus = anchor; render(); },
        selected: () => names.filter(n => selected.has(n)),
        drop,
        close() { endGesture?.(); el.remove(); hint.remove(); ctx.doc?.body?.classList.remove('file-drag-over'); },
    };
}

// A local file dialog for bundled exercises. Only a leaf can request an
// asset. The folder identity is retained even when all basenames match.
function folderPicker(el, list, foot, root, folders, engine, picker) {
    const ko = engine.lang === 'ko';
    let directory = null;
    let selection = null;
    const tip = el.querySelector('.vgx-tip');
    const title = el.querySelector('.vgx-title b');
    const crumb = el.querySelector('.vgx-crumb');
    el.classList.add('vgx-picker');
    el.style.height = '294px';
    el.setAttribute('role','dialog');
    el.querySelector('.vgx-side').remove();
    list.removeAttribute('aria-multiselectable');
    foot.innerHTML = `<button type="button" data-pick="back">← ${ko?'상위 폴더':'Up'}</button>
        <button type="button" data-pick="cancel">${ko?'취소':'Cancel'}</button>
        <button type="button" data-pick="open" disabled>${ko?'열기':'Open'}</button>`;
    const back = foot.querySelector('[data-pick=back]');
    const open = foot.querySelector('[data-pick=open]');
    const entries = () => directory ? [directory.file] : folders;
    const select = entry => {
        selection = entry;
        for (const row of list.querySelectorAll('[data-name]')) {
            const hit = row.dataset.name===entry.name;
            row.classList.toggle('vgx-sel',hit);
            row.setAttribute('aria-selected', String(hit));
        }
        open.disabled=false;
        engine.kick();
    };
    function visit(folder) {
        directory=folder;
        selection=null;
        title.textContent = folder ? root+' / '+folder.name : root;
        if (crumb) crumb.textContent = title.textContent;
        back.disabled=!folder;
        open.disabled=true;
        tip.textContent = ko?'두 번 클릭하거나 항목을 선택하고 열기를 누르세요.':'Double-click an item or select it and choose Open.';
        list.innerHTML = entries().map(entry => `<div class="vgx-row" role="option" aria-selected="false" data-name="${esc(entry.name)}">
            <span class="vgx-name">${folder?fileIcon(entry.name):folderIcon}${esc(entry.name)}</span>
            <span class="vgx-meta">${folder ? 'VASP' : ko?'폴더':'Folder'}</span>
            <span class="vgx-meta">${folder?'80×80×384':'›'}</span></div>`).join('');
        list.focus({preventScroll:true});
        engine.kick();
    }
    function activate() {
        if (!selection || !el.isConnected) return;
        if (!directory) { visit(selection); return; }
        if (directory.name!==picker.expected) {
            tip.textContent = ko ? `이 단계에서는 ${picker.expected} 폴더의 CHGCAR를 여세요.`
                : `Choose CHGCAR from ${picker.expected} for this step.`;
            back.focus();
            return;
        }
        picker.choose(directory.name);
    }
    list.addEventListener('click', e=>{
        const entry=entries().find(item=>item.name===e.target.closest('[data-name]')?.dataset.name);
        if (entry) select(entry);
    });
    list.addEventListener('dblclick',e=>{ if(e.target.closest('[data-name]')) activate(); });
    open.onclick=activate;
    back.onclick=()=>visit(null);
    foot.querySelector('[data-pick=cancel]').onclick=picker.cancel;
    el.addEventListener('keydown',e=>{
        if (e.key==='Escape') picker.cancel();
        else if (e.key==='Backspace' && directory) visit(null);
        else if (e.target!==list) return;
        else if (e.key==='Enter') activate();
        else if (['ArrowDown','ArrowUp'].includes(e.key)) {
            const items=entries();
            select(items[Math.max(0,Math.min(items.length-1,items.indexOf(selection)+(e.key==='ArrowDown'?1:-1)))]);
        } else return;
        e.preventDefault();e.stopPropagation();
    });
    visit(null);
    return {
        el, get folder(){return directory?.name;}, get selectedName(){return selection?.name;},
        rect(){ const r=el.getBoundingClientRect(); return {x:r.left,y:r.top,w:r.width,h:r.height}; },
        close(){el.remove();}
    };
}

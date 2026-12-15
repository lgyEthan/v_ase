import { editorIcon } from './editor_interactions.js?v=0.6.6&ui=20261211.1';

// A presentation of the editor's actual scene entries. Both the standalone
// navigator and workspace parent use the same rows; actions stay in the editor.
// Keep rows keyed so background updates never replace a focused visibility box.
function syncTree(root) {
    const rows = new Map();
    for (const row of root.querySelectorAll('[data-scene-id]')) {
        const parent = rows.get(row.dataset.parentId);
        row.hidden = Boolean(parent && (parent.hidden || parent.querySelector('.scene-disclosure')?.ariaExpanded === 'false'));
        row.dataset.depth = parent ? Number(parent.dataset.depth) + 1 : 0;
        row.style.setProperty('--scene-depth', row.dataset.depth);
        rows.set(row.dataset.sceneId, row);
    }
}

export function renderSceneNavigator(root, entries, onAction) {
    if (!root) return;
    root.sceneAction = onAction;
    if (!root.dataset.sceneMounted) {
        root.dataset.sceneMounted = 'true';
        root.addEventListener('click', event => {
            const disclosure = event.target.closest('.scene-disclosure');
            if (disclosure) {
                const row = disclosure.closest('[data-scene-id]');
                const expanded = disclosure.getAttribute('aria-expanded') !== 'true';
                disclosure.setAttribute('aria-expanded', String(expanded));
                syncTree(root);
                return;
            }
            const button = event.target.closest('button[data-object-id]');
            if (button && root.contains(button)) root.sceneAction?.(button.dataset.objectId, 'inspect');
        });
        root.addEventListener('contextmenu', event => {
            const id = event.target.closest('[data-scene-id]')?.dataset.sceneId;
            if (!id?.startsWith('structure:') || !id.endsWith(':showCell')) return;
            event.preventDefault();
            event.stopPropagation();
            root.sceneAction?.(id, 'inspect');
        });
        root.addEventListener('change', event => {
            const input = event.target.closest('input[data-scene-visibility]');
            if (input && root.contains(input)) root.sceneAction?.(input.dataset.sceneVisibility, 'visibility', input.checked);
        });
        root.addEventListener('keydown', event => {
            if (!['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)
                || !event.target.matches('button[data-object-id]')) return;
            const buttons = [...root.querySelectorAll('button[data-object-id]')].filter(button => button.getClientRects().length);
            const index = buttons.indexOf(event.target);
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1
                : Math.max(0, Math.min(buttons.length - 1, index + (event.key === 'ArrowUp' ? -1 : 1)));
            event.preventDefault(); event.stopPropagation();
            buttons[next]?.focus();
        });
    }
    if (!root.querySelector('.scene-object-group')) {
        root.replaceChildren();
        const objects = document.createElement('div'); objects.className = 'scene-object-group'; objects.dataset.sceneGroup = 'objects';
        const guides = document.createElement('section'); guides.className = 'scene-object-group'; guides.dataset.sceneGroup = 'guides';
        guides.innerHTML = '<h3 class="scene-group-heading">Guides</h3>';
        const overlays = document.createElement('details'); overlays.className = 'scene-object-group scene-overlays'; overlays.dataset.sceneGroup = 'overlays';
        overlays.open = true;
        overlays.innerHTML = '<summary class="scene-group-heading">Overlays</summary>';
        root.append(objects, guides, overlays);
    }
    const existing = new Map([...root.querySelectorAll('[data-scene-id]')].map(row => [row.dataset.sceneId, row]));
    const ids = new Set();
    entries.forEach(entry => {
        ids.add(entry.id);
        let row = existing.get(entry.id);
        if (row && Boolean(row.querySelector('.scene-disclosure')) !== Boolean(entry.collection)) {
            row.remove();
            row = null;
        }
        if (!row) {
            row = document.createElement('div');
            row.className = 'objects-row scene-row';
            row.dataset.sceneId = entry.id;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'scene-select';
            const icon = document.createElement('span'); icon.className = 'scene-symbol';
            const label = document.createElement('span'); label.className = 'scene-label';
            const count = document.createElement('span'); count.className = 'scene-count';
            button.append(icon, label, count);
            const visibility = document.createElement('label');
            visibility.className = 'scene-visibility';
            const input = document.createElement('input'); input.type = 'checkbox';
            visibility.appendChild(input);
            const eye = document.createElement('span'); eye.className = 'scene-eye';
            eye.innerHTML = editorIcon('view'); eye.setAttribute('aria-hidden', 'true');
            visibility.appendChild(eye);
            if (entry.collection) {
                const disclosure = document.createElement('button');
                disclosure.type = 'button';
                disclosure.className = 'scene-disclosure';
                disclosure.setAttribute('aria-label', 'Expand or collapse ' + entry.label);
                disclosure.setAttribute('aria-expanded', 'true');
                disclosure.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true" width="16" height="16"><path d="m6 4 4 4-4 4" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>';
                row.appendChild(disclosure);
            }
            row.append(button, visibility);
            const group = root.querySelector(`[data-scene-group="${entry.group || 'objects'}"]`);
            group.appendChild(row);
        }
        if (entry.parent) row.dataset.parentId = entry.parent;
        else delete row.dataset.parentId;
        const button = row.querySelector('.scene-select');
        button.dataset.objectId = entry.id;
        if (entry.route) button.dataset.editorRoute = entry.route;
        else delete button.dataset.editorRoute;
        button.setAttribute('aria-current', entry.active ? 'true' : 'false');
        button.title = entry.label;
        const icon = button.querySelector('.scene-symbol');
        if (icon.dataset.icon !== (entry.icon || entry.route)) {
            icon.dataset.icon = entry.icon || entry.route;
            icon.innerHTML = editorIcon(entry.icon || entry.route);
        }
        const counted = entry.label.match(/^(Atoms|Bonds) · (\d+)$/);
        button.querySelector('.scene-label').textContent = counted?.[1] || entry.label;
        button.querySelector('.scene-count').textContent = counted?.[2] || '';
        const visibility = row.querySelector('.scene-visibility');
        visibility.hidden = entry.visible === null || entry.visible === undefined;
        const input = visibility.querySelector('input');
        input.dataset.sceneVisibility = entry.id;
        input.checked = Boolean(entry.visible);
        input.setAttribute('aria-label', `Show ${entry.label}`);
    });
    existing.forEach((row, id) => { if (!ids.has(id)) row.remove(); });
    const rows = new Map([...root.querySelectorAll('[data-scene-id]')].map(row => [row.dataset.sceneId, row]));
    const previous = new Map();
    for (const entry of entries) {
        const group = root.querySelector(`[data-scene-group="${entry.group || 'objects'}"]`);
        const row = rows.get(entry.id);
        const anchor = previous.get(group) || group.querySelector('.scene-group-heading');
        const next = anchor ? anchor.nextElementSibling : group.firstElementChild;
        if (next !== row) group.insertBefore(row, next);
        previous.set(group, row);
    }
    syncTree(root);
}

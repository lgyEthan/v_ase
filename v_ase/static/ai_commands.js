// One command of an AI, from its arrival to its answer. The server gives up after
// the time limit of the caller. A command that still waits in line then must not
// change the document later, when nobody expects it any more.
const TICKET = Symbol.for('v_ase.ai-command');
const open = new Map();

const lapsed = () => ({ name: 'Error', code: 'timeout', outcome: 'not_applied',
    message: 'v_ase was busy, and this command did not start within its time limit. It was given up and changed nothing.' });

// Editors run in frames of the workspace, so the ticket travels with the request.
export function openAICommand(message, { started = false } = {}) {
    const ticket = { started, cancelled: false, answered: false };
    const request = message.params ?? {};
    if (request && typeof request === 'object') Object.defineProperty(request, TICKET, { value: ticket });
    open.set(message.command_id, { ticket, message });
    return { request, ticket, close: () => open.delete(message.command_id) };
}

export async function answerAICommand(message, payload) {
    const target = new URL(String(message.result_url || ''), window.location.origin);
    if (target.origin !== window.location.origin) {
        throw new Error('AI command result URL must use the current v_ase origin.');
    }
    const response = await fetch(target.href, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    if (response.ok) return;
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(`Could not return AI command result: ${detail || `${response.status} ${response.statusText}`}`);
}

export function cancelAICommand(message) {
    const command = open.get(message?.command_id);
    if (!command) return;
    command.ticket.cancelled = true;
    if (command.ticket.started) return;
    command.ticket.answered = true;
    answerAICommand(command.message, { ok: false, error: lapsed() }).catch(error => console.error(error));
}

// At its turn in the queue, before anything of the document changes.
export async function startAICommand(request) {
    const ticket = request?.[TICKET];
    if (!ticket) return;
    // A page that was stuck reads a cancellation right behind its command.
    await new Promise(resolve => {
        const line = new MessageChannel();
        line.port1.onmessage = () => { line.port1.close(); resolve(); };
        line.port2.postMessage(null);
    });
    if (ticket.cancelled) throw Object.assign(new Error(), lapsed());
    ticket.started = true;
}

export const inBackground = task => (window.v_aseBackground?.run || (work => work()))(task);

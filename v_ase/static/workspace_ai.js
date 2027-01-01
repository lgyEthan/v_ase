import { answerAICommand, inBackground, openAICommand } from './ai_commands.js?v=0.6.9';

// The two workspace shells share this bridge and the WebSocket command protocol.
export function documentTitle(entry) {
    const value = typeof entry?.name === 'string' ? entry.name
        : typeof entry?.title === 'string' ? entry.title
        : entry?.title?.textContent;
    return String(value || 'Untitled').trim() || 'Untitled';
}

export function createWorkspaceAIBridge(workspace) {
    const active = async () => {
        await workspace.ready;
        return workspace.waitForActiveAIBridge();
    };
    return Object.freeze({
        protocol: 'v_ase.ai.v1',
        ready: async () => (await active()).ready(),
        describe: async options => (await active()).describe(options),
        schema: async options => (await active()).schema(options),
        query: async request => (await active()).query(request),
        capabilities: async options => (await active()).capabilities(options),
        documents: async () => {
            await workspace.ready;
            return {
                activeSessionId: workspace.activeSessionId,
                documents: [...workspace.tabs.values()].map(entry => ({
                    sessionId: entry.sessionId,
                    title: documentTitle(entry),
                    active: entry.sessionId === workspace.activeSessionId,
                    unsavedChanges: Boolean(entry.dirty)
                }))
            };
        },
        activate: async sessionId => {
            await workspace.ready;
            if (!workspace.tabs.has(sessionId)) {
                throw new Error(`Unknown v_ase document session '${sessionId}'.`);
            }
            workspace.activateDocument(sessionId);
            return (await workspace.waitForActiveAIBridge()).ready();
        },
        newDocument: async () => {
            await workspace.ready;
            await workspace.createDocument();
            return (await workspace.waitForActiveAIBridge()).ready();
        },
        apply: async command => (await active()).apply(command),
        render: async request => (await active()).render(request),
        export: async request => (await active()).export(request),
        ui: async request => (await active()).ui(request)
    });
}

async function whileOpen(workspace, work) {
    const id = workspace.activeSessionId, entry = workspace.tabs.get(id);
    let timer;
    const gone = new Promise(resolve => {
        timer = setInterval(() => {
            if (!entry || workspace.tabs.get(id) === entry) return;
            resolve({ documentClosed: id, activeDocumentId: workspace.activeSessionId,
                next: 'The document of these steps was closed. See vase_documents before you go on.' });
        }, 200);
    });
    try { return await Promise.race([work, gone]); }
    finally { clearInterval(timer); }
}

export async function handleWorkspaceAICommand(workspace, message) {
    if (message?.type !== 'ai_command' || !message.command_id
        || !message.method || !message.result_url) return false;
    // Tabs open and close at once; edits of a document wait for their turn there.
    const command = openAICommand(message, { started: ['activate', 'newDocument', 'closeDocument'].includes(message.method) });
    const request = command.request;
    let payload;
    try {
        await workspace.ready;
        const bridge = workspace.aiBridge;
        const method = String(message.method);
        if (typeof bridge?.[method] !== 'function') {
            throw new Error(`AI method '${method}' is not available on this workspace.`);
        }
        const noArgumentMethods = new Set(['ready', 'documents', 'newDocument']);
        const result = await inBackground(async () => method === 'ui' ? await whileOpen(workspace, bridge.ui(request)) : noArgumentMethods.has(method)
            ? await bridge[method]()
            : method === 'activate'
                ? await bridge.activate(request && typeof request === 'object' ? request.sessionId : request)
                : await bridge[method](request));
        payload = { ok: true, result };
    } catch (error) {
        // These calls only refuse: a tab that is unknown, or that has unsaved changes.
        if (error && !error.code && error.name === 'Error' && ['activate', 'closeDocument', 'documents', 'describe', 'query', 'schema', 'capabilities'].includes(message.method)) {
            Object.assign(error, { plain: true, code: 'not_possible', outcome: 'not_applied' });
        }
        payload = { ok: false, error: {
            name: String(error?.name || 'Error'),
            message: String(error?.message || error || 'AI command failed.'),
            ...(error?.code ? {code: error.code, outcome: error.outcome || 'unknown', plain: error.plain} : {})
        } };
    }
    command.close();
    if (command.ticket.answered) return true;
    try {
        await answerAICommand(message, payload);
    } catch (error) {
        console.error(error);
    }
    return true;
}

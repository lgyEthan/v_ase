// A job owns its GL context. Termination also interrupts synchronous BVH construction.
import * as THREE from './vendor/three.module.js?v=0.6.4';
import {preparePathTrace, traceImage} from './path_traced_export.js?v=2';

// A single pending camera replaces earlier unrendered poses during a drag.
let latest = null, wake = null;
const updates = {
    take() { const value = latest; latest = null; return value; },
    wait() { return latest ? Promise.resolve() : new Promise(resolve => { wake = resolve; }); }
};
export function loadEye(loader, json) {
    const eye = loader.parse(json);
    // ObjectLoader assigns zoom and view offsets after constructing the camera.
    eye.updateProjectionMatrix();
    eye.updateMatrixWorld(true);
    return eye;
}
self.onmessage = async ({data}) => {
    if (data.pose) {
        latest = data.pose;
        wake?.();
        wake = null;
        return;
    }
    const {scene, camera, view, guides, options, preview, light} = data;
    try {
        const loader = new THREE.ObjectLoader();
        const root = loader.parse(scene);
        const eye = loadEye(loader, camera);
        for (const name of ['center','position','target']) light[name] = new THREE.Vector3().fromArray(light[name]);
        light.color = new THREE.Color().fromArray(light.color);
        const snapshot = preparePathTrace(root, eye, light, {localCycles:false});
        const blob = await traceImage(snapshot, view, guides, options, {
            updates: data.live ? updates : null,
            onProgress: progress => self.postMessage({progress}),
            onPreview: preview ? (canvas, samples, revision) => {
                const bitmap = canvas.transferToImageBitmap();
                self.postMessage({bitmap, samples, revision}, [bitmap]);
            } : null
        });
        self.postMessage({done:true, blob});
    } catch (error) {
        self.postMessage({error:error.message || String(error)});
    }
};

// A job owns its GL context. Termination also interrupts synchronous BVH construction.
import * as THREE from './vendor/three.module.js?v=0.6.2';
import {preparePathTrace, traceImage} from './path_traced_export.js';

self.onmessage = async ({data}) => {
    const {scene, camera, view, guides, options, preview, light} = data;
    try {
        const loader = new THREE.ObjectLoader();
        const root = loader.parse(scene);
        const eye = loader.parse(camera);
        for (const name of ['center','position','target']) light[name] = new THREE.Vector3().fromArray(light[name]);
        light.color = new THREE.Color().fromArray(light.color);
        const snapshot = preparePathTrace(root, eye, light, {localCycles:false});
        const blob = await traceImage(snapshot, view, guides, options, {
            onProgress: progress => self.postMessage({progress}),
            onPreview: preview ? (canvas, samples) => {
                const bitmap = canvas.transferToImageBitmap();
                self.postMessage({bitmap, samples}, [bitmap]);
            } : null
        });
        self.postMessage({done:true, blob});
    } catch (error) {
        self.postMessage({error:error.message || String(error)});
    }
};

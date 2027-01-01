import * as THREE from './vendor/three.module.js?v=0.6.9';
import { FullScreenQuad, PathTracingRenderer, PathTracingSceneGenerator, PhysicalPathTracingMaterial } from './vendor/path_tracer.mjs';
import { gpuPathTraceSupportIssue, pathTraceTriangleLimitMessage, visitPathTraceMeshes } from './render_quality.js';

const MAX_TRACE_PIXELS = 16_777_216;
const MAX_TRACE_SAMPLES = 256;

export function normalizePathTraceSamples(value) {
    const samples = Math.round(Number(value));
    return Number.isFinite(samples) && samples > 0 ? Math.min(MAX_TRACE_SAMPLES, samples) : 64;
}

function addStudioLight(scene, light) {
    const center = light.center;
    const direction = new THREE.Vector3().subVectors(light.position, light.target);
    if (direction.lengthSq() < 1e-16) direction.set(0, 0, 1);
    direction.normalize();
    if (light.intensity > 0) {
        // Express the key light as a broad source at a fixed angular size.
        const distance = Math.max(8, light.span * 6);
        const relativeWidth = 2 * Math.tan(0.18 / 2); // Match the angular diameter of the Cycles sun.
        const width = distance * relativeWidth;
        const key = new THREE.RectAreaLight(light.color, light.intensity / relativeWidth ** 2, width, width);
        key.position.copy(center).addScaledVector(direction, distance);
        key.lookAt(center);
        scene.add(key);
    }
}

export function preparePathTrace(scene, camera, light, {localCycles = true} = {}) {
    const snapshot = new THREE.Scene();
    const tracedObjects = [];
    const materials = new Map();
    const auxiliaryGeometry = new Set();
    const instanceColor = new THREE.Color();
    const geometryCache = new Map();
    let triangles = 0;

    function materialFor(original, tint) {
        if (Array.isArray(original)) return original.map(item => materialFor(item, tint));
        const key = `${original.id}:${tint?.toArray().join(',') || ''}`;
        if (!materials.has(key)) {
            const material = original.clone();
            if (tint) material.color.multiply(tint);
            // Render-target textures belong to the interactive WebGL context.
            material.envMap = null;
            materials.set(key, material);
        }
        return materials.get(key);
    }

    function normalizedGeometry(geometry) {
        if (geometryCache.has(geometry)) return geometryCache.get(geometry);
        const color = geometry.getAttribute('color');
        const normal = geometry.getAttribute('normal');
        const needsAlpha = color && color.itemSize !== 4;
        if (!needsAlpha && !normal?.isFloat16BufferAttribute) return geometry;
        const copy = geometry.clone();
        if (normal?.isFloat16BufferAttribute) {
            const normals = Float32Array.from(normal.array, THREE.DataUtils.fromHalfFloat);
            copy.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
        }
        if (needsAlpha) {
            const rgba = new Float32Array(color.count * 4);
            for (let i = 0; i < color.count; i++) {
                rgba.set([color.getX(i), color.getY(i), color.getZ(i), 1], i * 4);
            }
            copy.setAttribute('color', new THREE.BufferAttribute(rgba, 4));
        }
        auxiliaryGeometry.add(copy);
        geometryCache.set(geometry, copy);
        return copy;
    }

    function addMesh(object, transform, tint = null) {
        const geometry = normalizedGeometry(object.geometry);
        const material = materialFor(object.material, tint);
        const mesh = new THREE.Mesh(geometry, material);
        mesh.matrixAutoUpdate = false;
        mesh.matrix.copy(transform);
        snapshot.add(mesh);
    }

    const dispose = () => {
        for (const material of materials.values()) material.dispose();
        for (const geometry of auxiliaryGeometry) geometry.dispose();
    };

    try {
        visitPathTraceMeshes(scene, camera, (object, transform, count, instanceIndex) => {
            triangles += count;
            const limit = localCycles && pathTraceTriangleLimitMessage(triangles);
            if (limit) throw new Error(limit);
            const tinted = instanceIndex !== undefined && object.instanceColor;
            if (tinted) object.getColorAt(instanceIndex, instanceColor);
            addMesh(object, transform, tinted ? instanceColor : null);
        }, object => tracedObjects.push(object));
        if (triangles === 0) throw new Error('Path tracing needs visible 3D surfaces.');
        addStudioLight(snapshot, light);
        snapshot.updateMatrixWorld(true);
        const view = camera.clone();
        view.updateMatrixWorld(true);
        return { scene: snapshot, camera: view, light, tracedObjects, dispose };
    } catch (error) {
        dispose();
        throw error;
    }
}

function studioEnvironment() {
    const width = 32;
    const height = 16;
    const pixels = new Uint16Array(width * height * 4);
    for (let y = 0; y < height; y++) {
        const tone = 0.20 + 0.64 * (y / (height - 1)) ** 2;
        for (let x = 0; x < width; x++) {
            pixels.set([tone, tone, tone, 1].map(THREE.DataUtils.toHalfFloat), (y * width + x) * 4);
        }
    }
    const texture = new THREE.DataTexture(pixels, width, height, THREE.RGBAFormat, THREE.HalfFloatType);
    texture.needsUpdate = true;
    return texture;
}

function encodePng(canvas) {
    if (canvas.convertToBlob) return canvas.convertToBlob({type:'image/png'});
    return new Promise((resolve, reject) => {
        canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('Canvas PNG encoding failed.')), 'image/png');
    });
}

function outputCanvas(view, guides, options) {
    const output = typeof document === 'undefined' ? new OffscreenCanvas(1,1) : document.createElement('canvas');
    output.width = view.outputWidth;
    output.height = view.outputHeight;
    const painter = output.getContext('2d');
    return (surface) => {
        painter.clearRect(0, 0, output.width, output.height);
        if (!options.transparentBackground) {
            painter.fillStyle = options.backgroundColor || '#ffffff';
            painter.fillRect(0, 0, output.width, output.height);
        }
        painter.imageSmoothingQuality = 'high';
        painter.drawImage(surface, view.offsetX, output.height - view.offsetY - view.renderHeight,
            view.renderWidth, view.renderHeight);
        if (guides) painter.drawImage(guides, 0, 0);
        return output;
    };
}

export async function traceImage(snapshot, view, guides, options, {
    onProgress, onPreview, signal, updates
} = {}) {
    const { renderWidth, renderHeight, outputWidth, outputHeight } = view;
    const samples = normalizePathTraceSamples(options.pathTraceSamples);
    let renderer, tracer, quad, environment, geometry;
    try {
        if (outputWidth * outputHeight > MAX_TRACE_PIXELS) {
            throw new Error('Path traced output supports up to 16,777,216 pixels. Choose a smaller output size.');
        }
        signal?.throwIfAborted();
        renderer = new THREE.WebGLRenderer({ canvas:new OffscreenCanvas(1,1), alpha: true, antialias: false, premultipliedAlpha: false });
        const context = renderer.getContext();
        renderer.debug.onShaderError = (gl, program) => {
            throw new Error('GPU shader compilation failed. ' + gl.getProgramInfoLog(program));
        };
        const verifyGPU = () => {
            if (context.isContextLost()) throw new Error('GPU context lost during allocation or rendering.');
            const code = context.getError();
            if (code === context.OUT_OF_MEMORY) throw new Error('GPU memory allocation failed. Reduce resolution or geometry detail.');
            if (code !== context.NO_ERROR) throw new Error('WebGL texture or render target error 0x' + code.toString(16));
        };
        const supportIssue = gpuPathTraceSupportIssue(renderer);
        if (supportIssue) throw new Error(supportIssue);
        if (Math.max(renderWidth, renderHeight) > renderer.capabilities.maxTextureSize) {
            throw new Error('The requested path traced image exceeds this GPU’s texture size.');
        }

        renderer.setSize(renderWidth, renderHeight, false);
        renderer.setClearColor(0x000000, 0);
        renderer.toneMapping = THREE.ACESFilmicToneMapping;

        tracer = new PathTracingRenderer(renderer);
        tracer.material = new PhysicalPathTracingMaterial();
        tracer.alpha = true;
        tracer.stableNoise = true;
        const tiles = renderWidth * renderHeight > 1_000_000 ? 2 : 1;
        tracer.tiles.set(tiles, tiles);
        tracer.setSize(renderWidth, renderHeight);

        onProgress?.({ phase: 'trace-scene', ratio: 0 });
        await new Promise(resolve => setTimeout(resolve, 0));
        signal?.throwIfAborted();
        const sceneData = new PathTracingSceneGenerator().generate(snapshot.scene);
        geometry = sceneData.bvh.geometry;
        const attributes = geometry.attributes;
        const limit = renderer.capabilities.maxTextureSize;
        if (Math.max(attributes.position.count, (geometry.index?.count || 0) / 3) > limit ** 2) {
            throw new Error('Scene data exceeds the GPU texture capacity (' + limit + ' × ' + limit + ').');
        }
        const material = tracer.material;
        material.bounces = 5;
        material.transmissiveBounces = 8;
        material.backgroundAlpha = 0;
        material.environmentIntensity = 0.55;
        material.filterGlossyFactor = 0.45;
        material.bvh.updateFrom(sceneData.bvh);
        material.attributesArray.updateFrom(attributes.normal, attributes.tangent, attributes.uv, attributes.color);
        material.materialIndexAttribute.updateFrom(attributes.materialIndex);
        material.textures.setTextures(renderer, 1024, 1024, sceneData.textures);
        material.materials.updateFrom(sceneData.materials, sceneData.textures);
        material.lights.updateFrom(sceneData.lights);
        environment = studioEnvironment();
        material.envMapInfo.updateFrom(environment);
        tracer.camera = snapshot.camera;

        quad = new FullScreenQuad(new THREE.MeshBasicMaterial({
            map: tracer.target.texture, transparent: true, blending: THREE.NoBlending,
            depthTest: false, depthWrite: false
        }));
        if (updates) {
            // Filter the displayed radiance only. Keep the independent samples,
            // material colours, alpha silhouette, guides and exported pixels intact.
            quad.material.onBeforeCompile = shader => {
                shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
                    vec2 stepUV = 1.0 / vec2(textureSize(map, 0));
                    vec4 center = texture2D(map, vMapUv);
                    vec3 sum = vec3(0.);
                    float weight = 0.;
                    for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) {
                        vec2 offset = vec2(float(x), float(y));
                        vec4 p = texture2D(map, vMapUv + offset * stepUV);
                        vec3 delta = (p.rgb - center.rgb) / (vec3(.08) + max(p.rgb, center.rgb));
                        float w = exp(-.32 * dot(offset, offset) - 5. * dot(delta, delta)
                                      - 32. * abs(p.a - center.a));
                        sum += w * p.rgb;
                        weight += w;
                    }
                    diffuseColor *= vec4(sum / max(weight, .00001), center.a);
                `);
            };
        }
        const compose = outputCanvas(view, guides, options);
        const draw = () => {
            quad.material.map = tracer.target.texture;
            renderer.clear();
            quad.render(renderer);
            verifyGPU();
            return compose(renderer.domElement);
        };

        // Keep the BVH and shaders alive while only the camera changes. Render
        // moving poses at a lower resolution, then start a fresh full-size sum.
        let revision = 0, moving = false, lastShown = 0, lastMove = 0;
        const resize = fraction => {
            const w = Math.max(1, Math.round(renderWidth * fraction));
            const h = Math.max(1, Math.round(renderHeight * fraction));
            renderer.setSize(w, h, false);
            // A moving frame must finish in one update even on a large screen.
            // Otherwise each new pose can discard a partially rendered tile.
            const count = fraction < 1 ? 1 : tiles;
            tracer.tiles.set(count, count);
            tracer.setSize(w, h);
            tracer.reset();
            lastShown = 0;
        };
        onProgress?.({phase:'trace-start', device:'GPU'});
        while (true) {
            signal?.throwIfAborted();
            if (context.isContextLost()) throw new Error('The graphics context was lost during path tracing.');
            const pose = updates?.take();
            if (pose) {
                revision = pose.revision;
                // Copy both matrices, including asymmetric frusta and optical zoom.
                tracer.camera.matrixWorld.fromArray(pose.world);
                tracer.camera.projectionMatrix.fromArray(pose.projection);
                tracer.camera.projectionMatrixInverse.copy(tracer.camera.projectionMatrix).invert();
                moving = true;
                lastMove = performance.now();
                resize(0.42);
            } else if (moving && performance.now() - lastMove >= 135) {
                moving = false;
                resize(1);
                onProgress?.({phase:'trace-start', revision, device:'GPU'});
            } else if (moving && tracer.samples >= 1) {
                await new Promise(resolve => setTimeout(resolve, 12));
                continue;
            } else if (tracer.samples >= samples) {
                if (!updates) break;
                await updates.wait();
                continue;
            }
            tracer.update();
            verifyGPU();
            const whole = Math.floor(tracer.samples);
            if (whole > lastShown) {
                if (onPreview && (whole === 1 || whole === samples || whole % 4 === 0)) {
                    onPreview(draw(), whole, revision);
                }
                lastShown = whole;
            }
            onProgress?.({phase:moving ? 'trace-moving' : 'trace-samples', ratio:tracer.samples / samples,
                samples:whole, total:samples, revision, device:'GPU'});
            if (updates || tracer.samples < samples) await new Promise(resolve => setTimeout(resolve, 0));
        }
        if (onPreview) return null;
        return await encodePng(draw());
    } finally {
        quad?.material.dispose();
        quad?.dispose();
        geometry?.dispose();
        environment?.dispose();
        tracer?.material.dispose();
        tracer?.dispose();
        renderer?.dispose();
        renderer?.forceContextLoss();
        snapshot.dispose();
    }
}

export function cyclesScene(snapshot, width, height, options, samples) {
    const geometries = [];
    const geometryIds = new Map();
    const materials = [];
    const materialIds = new Map();
    const objects = [];

    function addGeometry(geometry) {
        if (!geometryIds.has(geometry)) {
            const xyz = name => {
                const values = geometry.getAttribute(name);
                if (!values) return null;
                return Array.from({length: values.count}, (_, i) => [
                    values.getX(i), values.getY(i), values.getZ(i)
                ]).flat();
            };
            const indices = geometry.index ? Array.from(geometry.index.array)
                : Array.from({length: geometry.attributes.position.count}, (_, i) => i);
            geometryIds.set(geometry, geometries.length);
            geometries.push({positions: xyz('position'), normals: xyz('normal'), indices});
        }
        return geometryIds.get(geometry);
    }

    function addMaterial(material) {
        if (!materialIds.has(material)) {
            const factor = value => Math.max(0, Math.min(1, value || 0));
            materialIds.set(material, materials.length);
            materials.push({
                color: material.color.toArray(),
                roughness: factor(material.roughness),
                metallic: factor(material.metalness),
                alpha: material.transparent ? factor(material.opacity) : 1,
                transmission_weight: factor(material.transmission),
                coat_weight: factor(material.clearcoat),
                coat_roughness: factor(material.clearcoatRoughness)
            });
        }
        return materialIds.get(material);
    }

    for (const mesh of snapshot.scene.children) {
        if (!mesh.isMesh) continue;
        const geometry = addGeometry(mesh.geometry);
        const length = geometries[geometry].indices.length;
        const groups = Array.isArray(mesh.material) && mesh.geometry.groups.length
            ? mesh.geometry.groups : [{start: 0, count: length, materialIndex: 0}];
        const drawRange = mesh.geometry.drawRange;
        for (const group of groups) {
            const source = Array.isArray(mesh.material) ? mesh.material[group.materialIndex] : mesh.material;
            if (!source?.visible || source.opacity <= 0) continue;
            const start = Math.max(group.start, drawRange.start);
            const end = Math.min(length, group.start + group.count, drawRange.start + drawRange.count);
            if (end <= start) continue;
            objects.push({
                geometry, material: addMaterial(source), matrix: mesh.matrixWorld.toArray(),
                start, count: end - start, flat: source.flatShading
            });
        }
    }

    const camera = snapshot.camera;
    const light = snapshot.light;
    const lightTransform = new THREE.Matrix4().lookAt(light.position, light.target, new THREE.Vector3(0, 0, 1));
    return {
        width, height, samples, device: options.renderComputeDevice || 'auto',
        rendererActivation: options.rendererActivation,
        camera: {projection: camera.isOrthographicCamera ? 'orthographic' : 'perspective',
            matrix: camera.matrixWorld.toArray(), perspective: camera.projectionMatrix.toArray(),
            near: camera.near, far: camera.far},
        light: {color: light.color.toArray(), intensity: light.intensity, matrix: lightTransform.toArray()},
        geometries, materials, objects
    };
}

// Each status record ends in LF. The final header gives the exact length of
// the following PNG, whose arbitrary bytes are never passed to a text decoder.
async function cyclesResult(response, onProgress) {
    if (!response.headers.get('Content-Type')?.startsWith('application/x-v-ase-render')) {
        return [await response.blob(), response.headers.get('X-V-Ase-Render-Device')];
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let line = '', header = null, received = 0;
    const chunks = [];
    try {
        while (true) {
            const {done, value} = await reader.read();
            if (done) break;
            let start = 0;
            while (!header && start < value.length) {
                const end = value.indexOf(10, start);
                line += decoder.decode(value.subarray(start, end < 0 ? value.length : end), {stream:end < 0});
                if (line.length > 8192) throw new Error('Invalid Cycles progress record.');
                if (end < 0) break;
                const event = JSON.parse(line);
                line = '';
                start = end + 1;
                if (event.phase === 'error') throw new Error(event.detail);
                if (event.phase === 'image') header = event;
                else if (event.phase !== 'heartbeat') onProgress?.(event);
            }
            if (header && start < value.length) {
                received += value.length - start;
                if (received > header.size) throw new Error('Invalid Cycles image length.');
                chunks.push(value.subarray(start));
            }
        }
        if (!header || !received || received !== header.size) throw new Error('Cycles returned an incomplete image.');
        return [new Blob(chunks, {type:'image/png'}), header.device];
    } finally {
        await reader.cancel().catch(() => {});
    }
}

export async function traceCyclesImage(snapshot, view, guides, options, {
    onProgress, onPreview, signal
} = {}) {
    const samples = normalizePathTraceSamples(options.pathTraceSamples);
    const compose = outputCanvas(view, guides, options);
    async function render(width, height, count) {
        signal?.throwIfAborted();
        const response = await fetch(onProgress ? '/api/render/cycles?progress=true' : '/api/render/cycles', {
            method: 'POST', headers: {'Content-Type': 'application/json', 'X-Vase-Capability': new URLSearchParams(location.search).get('workspace_id') || new URLSearchParams(location.search).get('session_id')},
            body: JSON.stringify(cyclesScene(snapshot, width, height, options, count)), signal
        });
        if (!response.ok) {
            const details = await response.json().catch(() => ({}));
            throw new Error(details.detail || 'Cycles could not render this scene.');
        }
        const [png, device] = await cyclesResult(response, onProgress);
        signal?.throwIfAborted();
        const source = await createImageBitmap(png);
        try {
            if (source.width !== width || source.height !== height) throw new Error('Cycles returned an unexpected resolution.');
            return [compose(source), device];
        }
        finally { source.close(); }
    }
    try {
        onProgress?.({phase: 'trace-scene', ratio: 0});
        if (onPreview && samples > 4) {
            const width = Math.max(1, Math.round(view.renderWidth * Math.min(.65,800 / Math.max(view.renderWidth,view.renderHeight))));
            const height = Math.max(1, Math.round(width * view.renderHeight / view.renderWidth));
            const [draft, device] = await render(width, height, 1);
            if (!signal?.aborted) onPreview(draft, 1, device);
        }
        onProgress?.({phase:'trace-refine',ratio:0,samples:0,total:samples});
        const [image, device] = await render(view.renderWidth, view.renderHeight, samples);
        signal?.throwIfAborted();
        onProgress?.({phase: 'trace-samples', ratio: 1, samples, total: samples, device});
        if (onPreview) {
            onPreview(image, samples, device);
            return null;
        }
        return await encodePng(image);
    } finally {
        snapshot.dispose();
    }
}

// Keep instanced geometry shared across the thread boundary. ObjectLoader restores
// the instance buffers before the tracer expands its triangle acceleration structure.
export function captureTraceInputs(scene, camera, light) {
    const root = new THREE.Scene();
    const tracedObjects = [];
    const materials = new Map();
    const copyMaterial = original => {
        if (!materials.has(original)) {
            const copy = original.clone();
            copy.envMap = null;
            materials.set(original, copy);
        }
        return materials.get(original);
    };
    visitPathTraceMeshes(scene, camera, null, mesh => {
        const item = mesh.clone(false);
        item.matrixAutoUpdate = false;
        item.matrix.copy(mesh.matrixWorld);
        item.material = Array.isArray(mesh.material) ? mesh.material.map(copyMaterial) : copyMaterial(mesh.material);
        item.userData = {};
        root.add(item);
        tracedObjects.push(mesh);
    });
    if (!tracedObjects.length) throw new Error('Show a 3D surface before enabling GPU Path Tracing.');
    return {tracedObjects, scene:root.toJSON(), camera:camera.toJSON(),
        light:Object.fromEntries(Object.entries(light).map(([k,v]) => [k,v?.toArray?.() ?? v]))};
}

export async function traceInWorker(snapshot, view, guides, options, {signal,onPreview,onProgress,onCameraChannel}) {
    signal?.throwIfAborted();
    // A live viewport idles between camera changes and must not retain
    // the process-wide export lock while idle.
    if (onCameraChannel) return runTraceWorker(snapshot, view, guides, options,
        {signal,onPreview,onProgress,onCameraChannel});
    if (navigator.locks) {
        return navigator.locks.request('v-ase-gpu-trace', signal ? {signal} : {}, () =>
            runTraceWorker(snapshot, view, guides, options, {signal,onPreview,onProgress}));
    }
    return runTraceWorker(snapshot, view, guides, options, {signal,onPreview,onProgress});
}

async function runTraceWorker(snapshot, view, guides, options, {signal,onPreview,onProgress,onCameraChannel}) {
    const bitmap = onCameraChannel ? null : await createImageBitmap(guides);
    if (signal?.aborted) { bitmap?.close(); signal.throwIfAborted(); }
    const worker = new Worker(new URL('./trace_worker.js?v=2', import.meta.url), {type:'module'});
    let cancel;
    try {
        return await new Promise((resolve, reject) => {
            cancel = () => reject(signal.reason || new DOMException('Cancelled', 'AbortError'));
            signal?.addEventListener('abort', cancel, {once:true});
            worker.onerror = event => reject(new Error(event.message || 'Could not start the GPU worker.'));
            worker.onmessageerror = () => reject(new Error('Could not read GPU worker output.'));
            worker.onmessage = ({data}) => {
                try {
                    if (signal?.aborted) return;
                    if (data.error) reject(new Error(data.error));
                    if (data.progress) onProgress?.(data.progress);
                    if (data.bitmap) onPreview?.(data.bitmap, data.samples, 'GPU', data.revision);
                    if (data.done) resolve(data.blob);
                } catch (error) { reject(error); }
                finally { data.bitmap?.close(); }
            };
            const {renderWidth,renderHeight,outputWidth,outputHeight,offsetX,offsetY} = view;
            worker.postMessage({scene:snapshot.scene, camera:snapshot.camera, light:snapshot.light,
                view:{renderWidth,renderHeight,outputWidth,outputHeight,offsetX,offsetY},
                options:{pathTraceSamples:options.pathTraceSamples, backgroundColor:options.backgroundColor,
                    transparentBackground:options.transparentBackground}, guides:bitmap, preview:!!onPreview, live:!!onCameraChannel}, bitmap ? [bitmap] : []);
            onCameraChannel?.(pose => worker.postMessage({pose}), snapshot.tracedObjects, guides);
        });
    } finally {
        signal?.removeEventListener('abort', cancel);
        worker.terminate();
        bitmap?.close();
    }
}

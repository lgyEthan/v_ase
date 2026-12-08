import { build } from 'esbuild';
import { readFile } from 'node:fs/promises';

await build({
    entryPoints: ['entry.mjs'],
    bundle: true,
    format: 'esm',
    target: 'es2022',
    outfile: '../../v_ase/static/vendor/path_tracer.mjs',
    banner: {js: '// three-gpu-pathtracer 0.0.17, three-mesh-bvh 0.7.0 and Three.js 0.160.0 utilities. See PATH_TRACER_LICENSES.'},
    plugins: [{
        name: 'v-ase-three-and-alpha-target',
        setup(builder) {
            builder.onResolve({filter: /^three$/}, () => ({path:'./three.module.js?v=0.6.3', external: true}));
            builder.onLoad({filter: /three-gpu-pathtracer[/]src[/]core[/]PathTracingRenderer\.js$/}, async ({path}) => {
                const source = await readFile(path, 'utf8');
                const original = 'return this._alpha ? this._blendTargets[ 1 ] : this._primaryTarget;';
                if (!source.includes(original)) throw new Error('Unexpected upstream accumulation target.');
                // The alpha targets ping-pong once per completed sample.
                const corrected = 'return this._alpha ? this._blendTargets[ Math.ceil( this._samples ) % 2 ] : this._primaryTarget;';
                return {contents: source.replace(original, corrected), loader: 'js'};
            });
            builder.onLoad({filter: /three-gpu-pathtracer[/]src[/]materials[/]pathtracing[/]PhysicalPathTracingMaterial\.js$/}, async ({path}) => {
                const source = await readFile(path, 'utf8');
                const original = 'any( isnan( state.throughputColor ) ) || any( isinf( state.throughputColor ) )';
                if (!source.includes(original)) throw new Error('Unexpected upstream throughput guard.');
                // Ordered bounds also catch NaN and avoid the broken isnan/isinf
                // shader path in ANGLE's Metal backend.
                const corrected = '! all( greaterThanEqual( state.throughputColor, vec3( 0.0 ) ) ) || any( greaterThan( state.throughputColor, vec3( 1e20 ) ) )';
                return {contents: source.replace(original, corrected), loader: 'js'};
            });
        }
    }]
});

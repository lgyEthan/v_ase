import subprocess
from pathlib import Path

import numpy as np
import pytest

from v_ase.export import _display_bonds, _set_blender_hookean_images


def test_viewport_mic_drives_bond_distance_instances_bins_and_restraints():
    result = subprocess.run(
        ["node", "--input-type=module", "-"],
        input="""
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
const three = new URL('./v_ase/static/vendor/three.module.js', import.meta.url).href;
registerHooks({resolve: (name, context, next) => name === 'three'
    ? {url: three, shortCircuit: true} : next(name, context)});
const {Vector3, Group} = await import('three');
const {ASERenderer} = await import('./v_ase/static/renderer.js');
const view = Object.create(ASERenderer.prototype);
view.atomMeshByIndex = new Map();
view.atomLabelVisible = () => true;
view.atomReferenceVisible = () => true;
view.yAxis = new Vector3(0,1,0);
view.displayOptions = {showPeriodicBonds: true, bondMode: 'pairwise', pairwiseBondCutoffs: {'Cu-Cu': 0.6}};
const positions = [[0, 0, -9], [2.793, .49, -9]];
view.atomsData = {positions, symbols: ['Cu','Cu'],
    cell: [[3,0,0],[2.7,1,0],[0,0,0]], pbc: [true,true,false]};
const expected = Math.hypot(.207, .49);
const expectedMic = Math.hypot(.093, .51);
assert(expectedMic < expected);
const short = view.minimumImageBondData(0, 1);
assert(Math.abs(short.delta.length() - expectedMic) < 1e-12);
assert.deepEqual(short.imageOffset, [0,-1,0]);
assert(Math.abs(view.bondDistanceSquared(0, 1, null, true) - expectedMic ** 2) < 1e-12);
assert(Math.abs(view.bondDeltaInto(new Vector3(), 0, 1).length() - expectedMic) < 1e-12);
// Both distances are below 0.6 Å, even though only one is shortest.
assert.deepEqual(view.inferBondPairs(true), [[0,1,[-1,0,0]],[0,1,[0,-1,0]]]);
assert.deepEqual(view.inferBondPairs(false), []);
for(let i=2;i<386;i++) {
    positions.push([0, 0, i * 10]);
    view.atomsData.symbols.push('Cu');
}
// Both distances are below 0.6 Å, even though only one is shortest.
assert.deepEqual(view.inferBondPairs(true), [[0,1,[-1,0,0]],[0,1,[0,-1,0]]]);
assert.deepEqual(view.inferBondPairs(false), []);

view.atomMeshByIndex.set(0, {position: new Vector3(...positions[0])});
view.atomMeshByIndex.set(1, {position: new Vector3(...positions[1])});
view.updateHookeanLatchGeometry = (group, spec, length) => {
    group.userData.measured = length;
    group.userData.active = length > spec.threshold;
};
view.hookeanGroup = new Group();
for(const spec of [
    {kind:'two_atoms', i:0, j:1, threshold:1},
    {kind:'point', i:0, point:new Vector3(...positions[1]), threshold:1},
]) {
    const group = new Group();
    group.userData.hookean = spec;
    view.hookeanGroup.add(group);
}
view.updateHookeanPositions();
for(const group of view.hookeanGroup.children) {
    assert(Math.abs(group.userData.measured - expectedMic) < 1e-12);
    assert(!group.userData.active);
}

view.atomMeshByIndex.clear();
view.atomsData = {positions: [[0,0,0],[1,0,0],[0,5,0],[1,5,0]],
    symbols: ['A-B','C','A','B-C'], pbc: [false,false,false]};
view.displayOptions.pairwiseBondCutoffs = {'["A-B","C"]': 1.1};
assert.deepEqual(view.inferBondPairs(false), [[0,1]]);
view.displayOptions.pairwiseBondCutoffs = {'A-B-C': 1.1};
assert.deepEqual(view.inferBondPairs(false), []);
""",
        cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_exported_spring_images_and_delimited_bond_keys_are_independent():
    data = {
        "positions": [[0., 0., 0.], [2.793, .49, 0.]],
        "cell": [[3., 0., 0.], [2.7, 1., 0.], [0., 0., 0.]], "pbc": [True, True, False],
        "constraints": {"hookean": [
            {"kind": "two atoms", "indices": [0, 1], "threshold": 1.},
            {"kind": "point", "index": 0, "origin": [2.793, .49, 0.], "threshold": 1.},
        ]},
    }
    _set_blender_hookean_images(data)
    for spring in data["constraints"]["hookean"]:
        assert spring["visible_end"] == pytest.approx([.093, -.51, 0.])
        assert np.linalg.norm(spring["visible_end"]) < spring["threshold"]

    data.update(symbols=["A-B", "C", "A", "B-C"], chemical_symbols=["Cu"] * 4,
                positions=[[0., 0., 0.], [1., 0., 0.], [0., 5., 0.], [1., 5., 0.]])
    display = {"bondMode": "pairwise", "pairwiseBondCutoffs": {'["A-B","C"]': 1.1}}
    assert [(bond["i"], bond["j"]) for bond in _display_bonds(data, display)] == [(0, 1)]
    display["pairwiseBondCutoffs"] = {"A-B-C": 1.1}
    assert _display_bonds(data, display) == []
    data.update(symbols=["A-B", "C"], chemical_symbols=["Cu"] * 2, positions=data["positions"][:2])
    assert [(bond["i"], bond["j"]) for bond in _display_bonds(data, display)] == [(0, 1)]

const el = id => document.getElementById(id);

const quantities = {
    charge_density: 'Total electron density',
    charge_density_difference: 'Electron density difference',
    partial_charge_density: 'Partial electron density',
    electrostatic_potential: 'Potential energy',
    electron_localization: 'Electron localization function'
};
const outputs = {
    'frozen-fragment-difference': 'Frozen-fragment difference',
    'pp-0': '0 · Total pseudo-density (spin_component=0)',
    'pp-1': '1 · Total potential',
    'pp-2': '2 · Local ionic potential',
    'pp-8': '8 · ELF',
    'pp-9': '9 · Density minus atomic superposition (spin_component=0)',
    'pp-11': '11 · Ionic + Hartree potential',
    'pp-17': '17 · All-electron valence density (spin_component=0)',
    'pp-21': '21 · All-electron valence + core density',
    'gpaw-ae-direct': 'All-electron density · direct array',
    'gpaw-ae-bader': 'All-electron density · Bader export',
    'e-density-cube': 'E_DENSITY_CUBE · GPW valence density',
    'e-density-cube-soft': 'GAPW · soft density only',
    'e-density-cube-gapw': 'E_DENSITY_CUBE · All-electron GAPW hard + soft'
};
const producers = {'vasp': 'VASP', 'quantum-espresso': 'Quantum ESPRESSO', 'cp2k': 'CP2K', 'gpaw': 'GPAW'};

export function fieldUnitLabel(unit) {
    return {'1/angstrom^3': 'e/Å³', '1/bohr^3': 'e/bohr³',
        file_native: 'unassigned', dimensionless: 'dimensionless'}[unit] || unit || 'unassigned';
}

export function populateUnits(select, choices, value) {
    const signature = JSON.stringify(choices);
    if (select.dataset.signature !== signature) {
        select.replaceChildren(...choices.map(([id, label]) => new Option(label, id)));
        select.dataset.signature = signature;
    }
    if (select.value !== value) select.value = value;
}

export function displayFieldUnit(catalog, current, preferred) {
    const source = catalog?.units[current];
    const choices = source ? Object.entries(catalog.units)
        .filter(([, candidate]) => candidate.canonical === source.canonical)
        .map(([id]) => [id, fieldUnitLabel(id)]) : [[current || 'file_native', fieldUnitLabel(current)]];
    const unit = choices.some(([id]) => id === preferred) ? preferred : current || 'file_native';
    const factor = source ? source.to_canonical / catalog.units[unit].to_canonical : 1;
    return {unit, factor, choices, label: fieldUnitLabel(unit)};
}

export class FieldUnits {
    constructor(viewer) {
        this.viewer = viewer;
        this.catalog = null;
        for (const id of ['volume-source-producer', 'volume-source-output', 'volume-source-quantity', 'volume-source-unit']) {
            el(id).addEventListener('change', () => this.sync());
        }
        el('volume-source-software').addEventListener('input', () => this.sync());
        el('volume-source-apply').addEventListener('click', () => this.apply());
    }

    async load() {
        if (this.catalog) return this.catalog;
        if (!this.request) {
            this.request = this.viewer.api.fetchFieldUnits()
                .then(catalog => { this.catalog = catalog; return catalog; })
                .finally(() => { this.request = null; });
        }
        return this.request;
    }

    sync() {
        const dataset = this.viewer.selectedVolumetricDataset();
        if (!dataset) return;
        if (!this.catalog && !this.request) {
            this.load().then(() => {
                this.sync();
                this.viewer.syncVolumetricControls();
                this.viewer.densityGraph?.refresh();
            }).catch(() => {});
        }
        const code = dataset.metadata?.dft_code || (dataset.source_format?.startsWith('vasp-') ? 'vasp' : null);
        const declared = ['cube', 'xsf'].includes(dataset.source_format) && dataset.units === 'file_native';
        el('volume-source-calibration').hidden = !declared;
        const name = dataset.metadata?.dft_software || producers[code] || 'Source unspecified';
        const provenance = [name, dataset.source_format, outputs[dataset.metadata?.dft_output], dataset.metadata?.potential_definition, dataset.component?.replaceAll('_', ' ')];
        if (!declared) provenance.push(fieldUnitLabel(dataset.units));
        if (dataset.metadata?.source_units && dataset.metadata?.source_units !== dataset.units) {
            provenance.push(dataset.metadata.source_units === 'samples_times_cell_volume'
                ? 'source samples divided by cell volume'
                : 'from ' + fieldUnitLabel(dataset.metadata.source_units));
        }
        el('volume-source-provenance').textContent = provenance.filter(Boolean).join(' · ');
        if (!declared || !this.catalog) return;
        const producer = el('volume-source-producer');
        [...producer.options].find(option => option.value === 'cp2k').disabled = dataset.source_format !== 'cube';
        if (producer.selectedOptions[0]?.disabled) producer.value = 'quantum-espresso';
        const manual = producer.value === 'manual';
        el('volume-source-manual').hidden = !manual;
        el('volume-source-output-row').hidden = manual;
        const fields = this.catalog.producers[producer.value] || {};
        const output = el('volume-source-output');
        populateUnits(output, Object.keys(fields).map(id => [id, outputs[id]]), output.value in fields ? output.value : Object.keys(fields)[0] || '');
        const quantity = el('volume-source-quantity');
        populateUnits(quantity, Object.keys(this.catalog.quantities).map(id => [id, quantities[id]]), quantity.value || 'charge_density');
        const compatible = Object.entries(this.catalog.units)
            .filter(([, unit]) => unit.dimension === this.catalog.quantities[quantity.value])
            .map(([id]) => [id, fieldUnitLabel(id)]);
        const source = el('volume-source-unit');
        populateUnits(source, compatible, compatible.some(([id]) => id === source.value) ? source.value : compatible[0]?.[0]);
        const unit = this.catalog.units[manual ? source.value : fields[output.value]?.[1]];
        const coefficient = unit
            ? 'Store in ' + fieldUnitLabel(unit.canonical) + ' · multiply samples by ' + Number(unit.to_canonical.toPrecision(9))
            : '';
        el('volume-source-factor').textContent = producer.value === 'cp2k'
            ? coefficient + '. Use the electron-density cube matching this output.'
            : coefficient;
        el('volume-source-apply').disabled = !unit || (manual && !el('volume-source-software').value.trim());
    }

    async apply() {
        const field = this.viewer.selectedVolumetricDataset();
        if (!field || field.units !== 'file_native') return;
        const options = {
            dataset_id: field.id,
            producer: el('volume-source-producer').value,
            output: el('volume-source-output').value,
            quantity: el('volume-source-quantity').value,
            source_unit: el('volume-source-unit').value,
            software: el('volume-source-software').value
        };
        try {
            const result = await this.viewer.withBusy('Assigning units…',
                () => this.viewer.api.identifyFieldUnits(options));
            await this.viewer.adoptVolumetricCombination(result);
            this.viewer.toast('Added ' + result.dataset.name + '.', 'success');
        } catch (error) {
            this.viewer.toast(error.message, 'error');
        }
    }
}

const formatUnits = {
    chg: 'Density · samples ÷ cell volume → e/Å³',
    chgcar: 'Density · samples ÷ cell volume → e/Å³',
    parchg: 'Partial density · samples ÷ cell volume → e/Å³',
    locpot: 'Local potential · eV',
    elfcar: 'Electron localization · dimensionless'
};

export async function volumeImportOptions(viewer, file) {
    const dialog = el('volume-import');
    const catalog = await viewer.fieldUnits.load();
    const format = el('import-format');
    const producer = el('import-producer');
    const quantity = el('import-quantity');
    const output = el('import-output');
    const unit = el('import-unit');
    const name = el('import-name');
    const lower = file.name.toLowerCase();
    const stem = lower.split(/[._-]/)[0];
    const ext = lower.split('.').pop();
    format.value = Object.hasOwn(formatUnits, stem) ? stem
        : ['cub', 'cube'].includes(ext) ? 'cube' : ext === 'xsf' ? 'xsf' : '';
    el('volume-import-file').textContent = file.name;
    el('volume-import-precision').value = viewer.volumetricImportPrecision();
    const existing = new Set(viewer.volumetricDatasets().map(dataset => dataset.name));
    let proposed = file.name.slice(0, 94);
    for (let i = 2; existing.has(proposed); i++) proposed = file.name.slice(0, 94) + ' (' + i + ')';
    name.value = proposed;
    producer.value = 'raw';
    el('import-pbc').value = '';
    el('import-potential').value = 'unknown';
    el('import-software').value = '';
    function sync() {
        const generic = ['cube', 'xsf'].includes(format.value);
        el('import-source').hidden = !generic;
        el('import-potential-row').hidden = format.value !== 'locpot';
        producer.querySelector('[value="cp2k"]').disabled = format.value !== 'cube';
        if (producer.selectedOptions[0]?.disabled) producer.value = 'raw';
        const manual = generic && producer.value === 'manual';
        el('import-manual').hidden = !manual;
        el('import-software').required = manual;
        const fields = catalog.producers[producer.value] || {};
        el('import-output-row').hidden = !Object.keys(fields).length;
        populateUnits(output, Object.keys(fields).map(id => [id, outputs[id]]),
            Object.hasOwn(fields, output.value) ? output.value : Object.keys(fields)[0] || '');
        populateUnits(quantity, Object.keys(catalog.quantities).map(id => [id, quantities[id]]),
            quantity.value || 'charge_density');
        const units = Object.keys(catalog.units).filter(id =>
            catalog.units[id].dimension === catalog.quantities[quantity.value]);
        populateUnits(unit, units.map(id => [id, fieldUnitLabel(id)]), units.includes(unit.value) ? unit.value : units[0]);
        const source = manual ? unit.value : fields[output.value]?.[1];
        const conversion = source ? fieldUnitLabel(source) + ' → ' + fieldUnitLabel(catalog.units[source].canonical)
            : 'Choose a producer to enable quantitative unit conversion.';
        el('import-conversion').textContent = generic ? conversion : formatUnits[format.value] || 'Select the format used to write this grid.';
        dialog.querySelector('[type=submit]').disabled = !format.value || !name.value.trim();
    }
    dialog.oninput = sync;
    el('import-cancel').onclick = () => dialog.close('cancel');
    sync();
    dialog.returnValue = '';
    dialog.showModal();
    name.select();
    await new Promise(resolve => dialog.addEventListener('close', resolve, {once: true}));
    if (dialog.returnValue !== 'import') return null;
    const pbc = el('import-source').hidden ? '' : el('import-pbc').value;
    return {
        format: format.value + (pbc ? ':' + pbc : ''),
        precision: el('volume-import-precision').value,
        options: {name: name.value, potential: el('import-potential').value,
            producer: producer.value, output: output.value, quantity: quantity.value,
            software: el('import-software').value, source_unit: unit.value}
    };
}

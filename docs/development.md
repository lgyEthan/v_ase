# Contributing to v_ase

Use this page to build from source, reproduce earlier evaluations or prepare a release.

## Work on the source

```bash
git clone https://github.com/lgyEthan/v_ase.git
cd v_ase
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

For desktop builds, use the [desktop source guide](https://github.com/lgyEthan/v_ase/blob/main/desktop/README.md).
To install and use the released app, start with [Installation](installation.md).

## Contributor reference

```{toctree}
:maxdepth: 1

features
performance
agent-material-evaluation
numerical-audit-031
scientific-source-audit
unit_cell_aware_rotate
commensurate_validation
contributing-docs
release_checklist
```

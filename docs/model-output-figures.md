# Render model-generated structures

Open a generated CIF, ASE trajectory or other [supported file](formats.md)
and make a figure from its geometry. Keep the source structure with the
editable project so you can trace which atomic positions appear in the image.

![Generated gold oxide and lithium transition-metal oxide structures rendered in v_ase](assets/model_output_figures.png)

## Prepare an editable figure

1. Open the structure and inspect the composition, unit cell and short
   contacts. Use **View only** while styling.
2. Choose a projection and orientation. In **Style**, set atom appearance,
   bond cutoffs and cell visibility. Use [cell display repetitions](cell-tools.md)
   to show periodic neighbors.
3. Open **Render → Renderer** and set the camera, dimensions, scale and
   lighting. Use **Render → Image** to preview and export the figure.
4. Save a `.vase` project with the camera and appearance. Reopen it to check
   the composition before sharing or exporting another image.

[Atom appearance](appearance.md) · [Bonds](bonds.md) ·
[Image output](render-images.md) · [Saving projects](save-projects.md)

## Try the example structures

For AuO₂, use spheres and split-color Au–O bonds with a 2.5 Å drawing
cutoff. The source cell has six atoms. The example display uses 49 sites,
including periodic images that complete the visible Au–O neighborhoods.

For Li₄Fe₅CoO₁₂, use **2D flat** atoms, the cell outline and hidden bonds.
The example shows the full 22-atom cell. These drawing choices let you
inspect the generated geometries. Use a physical calculation to assess
bonding or stability.

The example includes the source structures, image mappings and a script
for preparing and rendering the scenes. [Open the portable example](https://github.com/lgyEthan/v_ase/tree/main/examples/model_output_figures)

## Sources

The figures above are v_ase renders of CrystaLLM and ALM Edit outputs.
For CrystaLLM, see Antunes et al., [*Nat. Commun.* **15**, 10570 (2024)](https://doi.org/10.1038/s41467-024-54639-7). The ALM preprint is available
from Edamadaka et al., [*arXiv* 2606.21395 (2026)](https://doi.org/10.48550/arXiv.2606.21395).
The ALM model and dataset use Apache-2.0. Their exact identifiers are in
the example manifest. [ALM model](https://huggingface.co/LearningMatter/AtomisticLanguageModels) ·
[ALM-Bench](https://huggingface.co/datasets/LearningMatter/ALM-Bench)

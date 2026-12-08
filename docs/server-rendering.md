# Render on a compute node

Set the camera, lighting, materials and graph positions in v_ase. Save a
`.vase` project. A render job bundles the visible 3D scene and a transparent
image of the graphs, guides and measurements for each requested frame.
The compute node renders the structure, composites the matching layer and
writes PNG files. You can assemble the frames into an animated WebP.

## Prepare a job on your computer

Use the Python environment containing v_ase. Install the browser used to
capture the saved scene once.

```sh
python -m pip install "v_ase-gui[render] @ git+https://github.com/lgyEthan/v_ase.git@main"
python -m playwright install chromium
python -m v_ase.render_job model.vase job.zip --width 1920 --height 1080 --frames all --fps 24
```

Move graphs into the viewport before saving. Check the **Render area** and
use the same aspect ratio for the job. Each graph is captured at the output
resolution. To change its axes, colors or position, edit the project and pack it
again. The ZIP contains structure geometry and visible annotations.

| Option | Effect |
| --- | --- |
| `--frames current` | Saved frame only (default) |
| `--frames 3` | Fourth frame, counting from zero |
| `--frames 0:72:2` | Every second frame from 0 through 70 |
| `--frames all` | Whole source trajectory |
| `--no-graphs` | Omit viewport plots |
| `--transparent` | Keep the background transparent |

Choose a fresh ZIP filename. The maximum output size is 16,777,216 pixels
with up to 8192 pixels on each side. Transfer the archive to scratch space
and unpack it into a writable directory.

```sh
unzip job.zip -d job
cd job
python3 render.py --help
```

## Choose the rendering engine

**Cycles** uses the standalone Cycles executable and Python 3.10+ with Pillow.
On a compute node, set `CYCLES` to the Linux executable or add its directory
to `PATH`. Choose a device that appears in the following list inside your job allocation.

```sh
export CYCLES="$HOME/opt/cycles/cycles"
"$CYCLES" --list-devices
python3 render.py --device CPU --samples 64 --bounces 6 --threads 4 --frames 0
```

The default is CPU with 64 samples per pixel and eight bounces. For an AMD
build listing HIP, use `--device HIP`. For NVIDIA use `--device CUDA` or
`--device OPTIX` if listed. The executable needs kernels for the allocated
GPU model. A device error stops the job and reports the cause.

**Sphere preview** uses the compute node's HIP or CUDA compiler, NumPy and
Pillow. Choose **Orthographic**, use opaque 3D atoms and hide bonds and
surfaces before packing. This mode traces rays against spheres, with direct
lighting and soft shadows. Choose Cycles for meshes, transparent materials,
perspective, or indirect lighting. Both engines composite the same saved
layers. Use the following scripts from the unpacked directory with your
site's project code and Python environment.

## Setonix · AMD

The archive includes `render.slurm`. Submit with `sbatch -A YOUR_PROJECT-gpu render.slurm`.
Setonix assigns CPU cores with the GPU allocation. The script requests one GPU
and uses one CPU thread. Use the development queue for a short first render.

```bash
#!/bin/bash
#SBATCH --partition=gpu-dev
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus-per-node=1
#SBATCH --time=00:05:00
set -eu
cd "$SLURM_SUBMIT_DIR"
module load rocm/6.3.0
export V_ASE_RENDER_THREADS=1
srun python3 render.py --engine spheres --device HIP --samples 4 --frames first
```

## Gadi · NVIDIA

Submit the included `render.pbs` with
`qsub -P YOUR_PROJECT -l storage=scratch/YOUR_PROJECT render.pbs`.
Include any additional storage containing your Python environment or renderer.

```bash
#!/bin/bash
#PBS -q gpuvolta
#PBS -l ncpus=12,ngpus=1,mem=16GB,walltime=00:05:00
#PBS -j oe
set -eu
cd "$PBS_O_WORKDIR"
module load python3/3.11.7 cuda/12.6.2
export V_ASE_RENDER_THREADS=1
python3 render.py --engine spheres --device CUDA --samples 4 --frames first
```

For a Cycles GPU job, set `CYCLES` in the script and replace
`--engine spheres` with `--engine cycles`. Use the device name reported by
that executable. Both scripts render the first packed frame. To render an animation,
change `--frames first` to `--frames all --webp movie.webp` and extend the wall time.

## Render a movie or resume a range

Run the following commands in an allocation with enough wall time. The first
renders every packed frame in order. The second repeats a range after an
interruption. The last assembles the PNG files without running the renderer.

```sh
python3 render.py --device CPU --samples 128 --out frames
python3 render.py --device CPU --samples 128 --frames 12:24 --out frames
python3 render.py --assemble-only --out frames --webp movie.webp --fps 24
```

Each completed frame replaces its destination atomically. Use a separate
`--out` directory for each set of lighting or sampling choices. The runner
processes one frame at a time. Its default CPU thread count is half the
available logical CPUs, rounded down, with a minimum of one and a maximum
of four. `V_ASE_RENDER_THREADS` sets an upper bound even with an explicit
`--threads` argument. The runner also checks CPU affinity and scheduler limits.

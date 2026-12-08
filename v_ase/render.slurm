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

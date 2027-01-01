# 계산 노드에서 렌더링

v_ase에서 카메라, 조명, 재질, 그래프 위치를 정하고 `.vase` 프로젝트로 저장하세요. 렌더 작업
파일에는 요청한 프레임마다 화면에 보이는 3D 장면과, 그래프·가이드·측정값을 그린 투명 이미지가
들어갑니다. 계산 노드는 구조를 렌더링하고 같은 프레임의 투명 레이어를 합쳐 PNG로 저장합니다.
이 프레임들을 모아 움직이는 WebP를 만들 수 있습니다.

## 내 컴퓨터에서 작업 준비하기

v_ase가 설치된 Python 환경을 쓰세요. 저장한 장면을 캡처할 브라우저는 처음 한 번만 설치하면
됩니다.

```sh
python -m pip install "v_ase-gui[render]"
python -m playwright install chromium
python -m v_ase.render_job model.vase job.zip --width 1920 --height 1080 --frames all --fps 24
```

저장하기 전에 그래프를 뷰포트 안으로 옮기세요. **렌더 영역** 설정을 확인하고 작업에도 같은
가로세로 비율을 쓰세요. 그래프는 출력 해상도로 캡처합니다. 축, 색, 위치를 바꾸려면 프로젝트를
고친 뒤 다시 묶으세요. ZIP에는 구조의 좌표와 화면에 보이는 주석이 들어갑니다.

| 옵션 | 효과 |
| --- | --- |
| `--frames current` | 저장된 프레임만(기본값) |
| `--frames 3` | 0부터 세어 네 번째 프레임 |
| `--frames 0:72:2` | 0부터 70까지 두 프레임 간격으로 |
| `--frames all` | 원본 트래젝토리 전체 |
| `--no-graphs` | 뷰포트 그래프 제외 |
| `--transparent` | 투명한 배경 유지 |

ZIP 파일은 새 이름으로 지정하세요. 출력은 한 변에 8192픽셀, 전체 16,777,216픽셀까지 가능합니다.
압축 파일을 scratch 공간으로 옮기고 쓰기 권한이 있는 폴더에 푸세요.

```sh
unzip job.zip -d job
cd job
python3 render.py --help
```

## 렌더링 엔진 고르기

**Cycles** 엔진에는 독립 실행형 Cycles와 Pillow를 설치한 Python 3.10 이상이 필요합니다. 계산 노드에서
`CYCLES`를 Linux 실행 파일로 지정하거나 그 폴더를 `PATH`에 추가하세요. 작업을 할당받은 상태에서
아래 목록에 나오는 장치를 고르세요.

```sh
export CYCLES="$HOME/opt/cycles/cycles"
"$CYCLES" --list-devices
python3 render.py --device CPU --samples 64 --bounces 6 --threads 4 --frames 0
```

기본값은 CPU, 픽셀당 샘플 64개, 빛 반사 8회입니다. AMD 빌드의 목록에 HIP이 있으면
`--device HIP`을 쓰세요. NVIDIA에서는 목록에 있는 대로 `--device CUDA`나 `--device OPTIX`를 쓰세요.
실행 파일에 할당받은 GPU 모델용 커널이 들어 있어야 합니다. 장치 오류가 나면 작업을 멈추고 원인을
알려 줍니다.

**Sphere preview** 엔진은 계산 노드의 HIP 또는 CUDA 컴파일러와 NumPy, Pillow를 씁니다. 작업을 묶기
전에 **직교** 투영을 고르고 불투명한 3D 원자를 쓰며 결합과 표면을 숨기세요. 이 방식은 구에 대해
광선을 추적하고 직접광과 부드러운 그림자를 계산합니다. 메시, 투명 재질, 원근 투영, 간접광이
필요하면 Cycles를 고르세요. 두 엔진 모두 저장된 레이어를 똑같이 합칩니다. 아래 스크립트는 압축을
푼 폴더에서, 사용하는 기관의 프로젝트 코드와 Python 환경에 맞춰 실행하세요.

## Setonix · AMD

압축 파일에 `render.slurm`이 들어 있습니다. `sbatch -A YOUR_PROJECT-gpu render.slurm`으로 제출하세요.
Setonix는 GPU를 할당할 때 CPU 코어도 함께 배정합니다. 이 스크립트는 GPU 하나를 요청하고 CPU
스레드 하나를 씁니다. 처음에는 개발용 큐에서 짧게 렌더링해 보세요.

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

함께 들어 있는 `render.pbs`를
`qsub -P YOUR_PROJECT -l storage=scratch/YOUR_PROJECT render.pbs`로 제출하세요.
Python 환경이나 렌더러가 다른 저장소에 있다면 그 저장소도 추가하세요.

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

Cycles로 GPU 작업을 하려면 스크립트에 `CYCLES`를 지정하고 `--engine spheres`를
`--engine cycles`로 바꾸세요. 장치 이름은 그 실행 파일이 알려 준 것을 쓰세요. 두 스크립트는 묶은
프레임 중 첫 프레임만 렌더링합니다. 애니메이션을 만들려면 `--frames first`를
`--frames all --webp movie.webp`로 바꾸고 실행 시간을 늘리세요.

## 영상 렌더링과 이어서 하기

실행 시간이 충분한 작업을 할당받아 아래 명령을 실행하세요. 첫 번째 명령은 묶은 프레임을 모두
순서대로 렌더링합니다. 두 번째는 중단된 뒤 일부 구간을 다시 렌더링합니다. 마지막 명령은
렌더러를 실행하지 않고 PNG 파일만 모읍니다.

```sh
python3 render.py --device CPU --samples 128 --out frames
python3 render.py --device CPU --samples 128 --frames 12:24 --out frames
python3 render.py --assemble-only --out frames --webp movie.webp --fps 24
```

프레임은 완성된 뒤에만 기존 파일을 한 번에 교체합니다. 조명이나 샘플 수를 바꿀 때마다 다른
`--out` 폴더를 쓰세요. 한 번에 한 프레임씩 처리합니다. CPU 스레드의 기본값은 쓸 수 있는 논리
CPU의 절반을 내림한 값이며 최소 1, 최대 4입니다. `V_ASE_RENDER_THREADS`는 `--threads`를 직접
지정했을 때도 상한으로 적용됩니다. CPU affinity와 스케줄러의 제한도 확인합니다.

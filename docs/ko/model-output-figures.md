# 모델이 만든 구조 그리기

생성 모델이 만든 CIF나 ASE 트래젝토리 등 [지원하는 파일](formats.md)을 열고 그 좌표로 그림을
만드세요. 그림에 나온 원자 위치를 나중에 확인할 수 있도록 원본 구조를 편집 가능한 프로젝트와
함께 보관하세요.

![생성된 금 산화물과 리튬 전이 금속 산화물 구조를 v_ase로 그린 그림](../assets/model_output_figures.png)

## 편집할 수 있는 그림 준비하기

1. 구조를 열고 조성, 단위 셀, 지나치게 가까운 원자 쌍을 확인하세요. 모양을 다듬는 동안에는
   **보기 전용** 모드를 쓰세요.
2. 투영 방식과 방향을 고르세요. **스타일** 메뉴에서 원자 모양, 결합 컷오프, 셀 표시 여부를
   정합니다. 주기적으로 이웃한 원자를 보이려면 [셀 반복 표시](cell-tools.md)를 쓰세요.
3. **렌더 → 렌더러**를 열고 카메라, 크기, 배율, 조명을 정하세요. **렌더 → 이미지**에서 미리 보고
   그림을 내보내세요.
4. 카메라와 모양을 담아 `.vase` 프로젝트로 저장하세요. 공유하거나 다른 이미지를 내보내기 전에
   다시 열어 구도를 확인하세요.

[원자 모양](appearance.md) · [결합](bonds.md) ·
[이미지 저장](render-images.md) · [프로젝트 저장](save-projects.md)

## 예제 구조로 해 보기

AuO₂는 구 모형과 양쪽 색이 나뉜 Au–O 결합으로 그리고, 결합을 그리는 컷오프를 2.5 Å로 두세요. 원본
셀에는 원자가 여섯 개 있습니다. 예제 그림에는 49개 자리가 나오는데, Au–O 주변 구조가 온전히
보이도록 주기 이미지를 더한 것입니다.

Li₄Fe₅CoO₁₂는 **2D 평면** 원자와 셀 윤곽선을 쓰고 결합을 숨기세요. 예제는 원자 22개가 들어 있는
셀 전체를 보여 줍니다. 이런 표시 방식은 생성된 구조를 살펴보기 위한 것입니다. 결합이나 안정성은
물리적인 계산으로 평가하세요.

예제에는 원본 구조, 이미지 매핑, 장면을 준비하고 렌더링하는 스크립트가 들어 있습니다.
[내려받아 쓸 수 있는 예제 열기](https://github.com/lgyEthan/v_ase/tree/main/examples/model_output_figures)

## 출처

위 그림은 CrystaLLM과 ALM Edit의 출력을 v_ase로 렌더링한 것입니다.
CrystaLLM은 Antunes et al., [*Nat. Commun.* **15**, 10570 (2024)](https://doi.org/10.1038/s41467-024-54639-7)을 참고하세요. ALM
프리프린트는 Edamadaka et al., [*arXiv* 2606.21395 (2026)](https://doi.org/10.48550/arXiv.2606.21395)에 있습니다.
ALM 모델과 데이터셋의 라이선스는 Apache-2.0입니다. 정확한 식별자는 예제의 manifest에 있습니다.
[ALM 모델](https://huggingface.co/LearningMatter/AtomisticLanguageModels) ·
[ALM-Bench](https://huggingface.co/datasets/LearningMatter/ALM-Bench)

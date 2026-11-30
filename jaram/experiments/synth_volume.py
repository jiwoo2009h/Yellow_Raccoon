"""세부실험 3-1: 부피를 아는 합성 도형으로 3D 부피(시각 헐) 계산 정확도 반복 시험

도형 3종(구, 원기둥, 가로로 긴 타원체)을 방향별 실루엣(흰 도형/검은 배경) 이미지로 만들어
vision3d.compute_scan 에 그대로 넣고, 계산된 부피를 실제 부피와 비교합니다.

- 조건 2종: 측면 4장(0°·90°·180°·270°)만 / 측면 4장 + 위 사진 1장
- 조건마다 6회: 1회는 이상적인 촬영, 5회는 촬영 오차 흉내
  (화분을 돌리거나 다시 놓을 때 생길 수 있는 차이: 0° 사진을 뺀 측면 사진마다
   배율 0.85~1.15배, 좌우 위치 ±40px 무작위)
- 난수 시드를 2026 으로 고정해 누가 돌려도 같은 결과가 나옵니다.

실행 (jaram 폴더에서):
    python experiments/synth_volume.py
    python experiments/synth_volume.py --json 결과.json   # 결과를 JSON 파일로도 저장
"""
import argparse
import json
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vision3d import compute_scan  # noqa: E402

H, W, BASE = 900, 800, 700  # 측면 사진 크기와 바닥선(px)
SHAPES = ["sphere", "cylinder", "ellipsoid"]
NAMES = {"sphere": "구 (반지름 100px)", "cylinder": "원기둥 (반지름 100px, 높이 300px)",
         "ellipsoid": "타원체 (반지름 140·90·70px)"}

# 실제 부피
TRUE = {"sphere": 4 / 3 * math.pi * 100 ** 3,
        "cylinder": math.pi * 100 ** 2 * 300,
        "ellipsoid": 4 / 3 * math.pi * 140 * 90 * 70}
# 구의 이론적인 시각 헐 부피: 측면 4장 = 두 원기둥의 교집합, +위 = 세 원기둥의 교집합
HULL_SPHERE = (16 / 3 * 100 ** 3, 8 * (2 - math.sqrt(2)) * 100 ** 3)


def side_mask(shape, angle, scale, shift):
    """수평 방향 angle(°)에서 본 실루엣. scale·shift 는 촬영 오차 흉내(배율, 좌우 위치)."""
    img = np.zeros((H, W), np.uint8)
    th = math.radians(angle)
    cx = W / 2 + shift
    if shape == "sphere":
        r = 100 * scale
        cv2.circle(img, (int(round(cx)), int(round(BASE - r))), int(round(r)), 255, -1)
    elif shape == "cylinder":
        r, h = 100 * scale, 300 * scale
        cv2.rectangle(img, (int(round(cx - r)), int(round(BASE - h))), (int(round(cx + r)), BASE), 255, -1)
    elif shape == "ellipsoid":  # 반지름 a=140(가로), b=90(높이), c=70(앞뒤)
        a, b, c = 140, 90, 70
        half = math.sqrt((a * math.cos(th)) ** 2 + (c * math.sin(th)) ** 2) * scale
        cv2.ellipse(img, (int(round(cx)), int(round(BASE - b * scale))),
                    (int(round(half)), int(round(b * scale))), 0, 0, 360, 255, -1)
    return img


def top_mask(shape):
    """위에서 본 실루엣"""
    img = np.zeros((800, 800), np.uint8)
    if shape in ("sphere", "cylinder"):
        cv2.circle(img, (400, 400), 100, 255, -1)
    else:
        cv2.ellipse(img, (400, 400), (140, 70), 0, 0, 360, 255, -1)
    return img


def run(seed=2026, trials=6):
    rng = np.random.default_rng(seed)
    out = {}
    for shape in SHAPES:
        for use_top in (False, True):
            errs = []
            for trial in range(trials):
                if trial == 0:  # 이상적인 촬영
                    scales, shifts = [1, 1, 1, 1], [0, 0, 0, 0]
                else:  # 촬영 오차 흉내
                    scales = [1.0] + list(rng.uniform(0.85, 1.15, 3))
                    shifts = list(rng.uniform(-40, 40, 4))
                views = [(a, side_mask(shape, a, s, d)) for a, s, d in zip((0, 90, 180, 270), scales, shifts)]
                res = compute_scan(views, top_mask=top_mask(shape) if use_top else None)
                errs.append((res["volume_px"] / TRUE[shape] - 1) * 100)
            key = f"{shape}_{'top' if use_top else 'side'}"
            out[key] = {"ideal": errs[0], "shaky_mean": float(np.mean(errs[1:])),
                        "shaky_sd": float(np.std(errs[1:], ddof=1)), "all": errs}
            if shape == "sphere":
                hv = HULL_SPHERE[1 if use_top else 0]
                out[key]["vs_hull_ideal"] = (errs[0] / 100 + 1) * TRUE[shape] / hv * 100 - 100
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="결과를 저장할 JSON 파일 경로")
    args = ap.parse_args()
    out = run()
    print("실제 부피 대비 오차(%)")
    print(f"{'도형':<34}{'조건':<14}{'이상적 촬영':>10}{'촬영 오차 흉내 5회(평균±표준편차)':>26}")
    for shape in SHAPES:
        for cond, label in (("side", "측면 4장"), ("top", "측면 4장+위")):
            r = out[f"{shape}_{cond}"]
            print(f"{NAMES[shape]:<34}{label:<14}{r['ideal']:>+10.1f}{r['shaky_mean']:>+18.1f} ± {r['shaky_sd']:.1f}")
    print("\n구의 이론적인 시각 헐 부피 대비(이상적 촬영): 측면 4장 %+.1f%%, 측면 4장+위 %+.1f%%"
          % (out["sphere_side"]["vs_hull_ideal"], out["sphere_top"]["vs_hull_ideal"]))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

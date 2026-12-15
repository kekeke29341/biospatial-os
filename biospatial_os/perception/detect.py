"""2D detection: RGB(-D) -> per-instance masks.

`Detector` is the abstraction the perception node depends on. In the target
system this is Grounding DINO + SAM 2 producing pixel-accurate masks over
transparent labware. On this Mac we instead read PyBullet's segmentation buffer
(body-id per pixel) via `SimMaskDetector` — a perfect oracle that lets us exercise
the *downstream* 3D pipeline (depth -> cloud -> 6DoF pose) honestly. Swapping in a
real SAM 2 backend only changes how the mask is produced.

WP7 adds `GroundingDINOSAM2Detector` as the real swap-point (optional heavy deps /
checkpoints — never downloaded automatically). `ColorSeedMaskDetector` is a
CPU-only fallback for scaffolding smoke when weights are absent.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from ..interfaces.messages import DetectedObject


INSTALL_GDINO_SAM2 = """\
Optional deps for Grounding DINO + SAM 2 (not installed by default):

  # PyTorch already present in many venvs; pin CUDA build yourself if needed
  pip install transformers open_clip_torch

  # Grounding DINO (IDEA-Research) — pick ONE of:
  pip install groundingdino-py
  #   or clone https://github.com/IDEA-Research/GroundingDINO and `pip install -e .`

  # SAM 2 (Meta):
  pip install sam-2
  #   or clone https://github.com/facebookresearch/sam2 and `pip install -e .`

Checkpoints (download manually; large — do not auto-fetch in CI):
  # Grounding DINO SwinT OGC (~700MB)
  #   https://github.com/IDEA-Research/GroundingDINO/releases
  # SAM 2.1 Hiera-Small (~180MB) — prefer small for Jetson/edge
  #   https://github.com/facebookresearch/sam2#model-checkpoints

Then construct:
  GroundingDINOSAM2Detector(
      gdino_config=..., gdino_weights=...,
      sam2_config=..., sam2_weights=...,
      device=\"cuda\",  # or \"cpu\"
  )
"""


class OptionalDependencyError(RuntimeError):
    """Raised when optional detection backends / weights are missing."""


class Detector(ABC):
    @abstractmethod
    def detect(self, rgb: np.ndarray, seg: np.ndarray | None = None,
               prompt: str | None = None) -> list[DetectedObject]:
        ...


class SimMaskDetector(Detector):
    """Turns PyBullet's segmentation buffer into per-labware instance masks.

    `body_to_labware` maps PyBullet body ids to (key, label). Only bodies present
    in this map are emitted; the table/arm are ignored.
    """

    def __init__(self, body_to_labware: dict[int, tuple[str, str]]):
        self.body_to_labware = dict(body_to_labware)

    def detect(self, rgb: np.ndarray, seg: np.ndarray | None = None,
               prompt: str | None = None) -> list[DetectedObject]:
        if seg is None:
            raise ValueError("SimMaskDetector requires the segmentation buffer")
        seg = np.asarray(seg)
        # PyBullet packs body id in the low 24 bits of the segmentation value.
        body_ids = seg & ((1 << 24) - 1)
        out: list[DetectedObject] = []
        for body_id, (key, label) in self.body_to_labware.items():
            mask = body_ids == body_id
            if mask.any():
                out.append(DetectedObject(label=label, mask=mask, key=key, score=1.0))
        return out


@dataclass(frozen=True)
class BackendStatus:
    name: str
    import_ok: bool
    weights_ok: bool
    device: str
    detail: str

    def ready(self) -> bool:
        return self.import_ok and self.weights_ok


def _probe_cuda() -> tuple[str, str]:
    try:
        import torch
    except (ImportError, OSError) as exc:
        return "cpu", f"CPU fallback (torch unavailable: {type(exc).__name__})"
    try:
        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0)
            return "cuda", f"cuda:0 ({name})"
        return "cpu", "CPU fallback (torch.cuda.is_available()=False)"
    except Exception as exc:  # noqa: BLE001
        return "cpu", f"CPU fallback (cuda probe failed: {exc})"


class ColorSeedMaskDetector(Detector):
    """Dependency-light RGB heuristic for WP7 scaffolding smoke.

    Not a substitute for Grounding DINO + SAM 2. Uses per-class RGB centroids
    (or defaults) and nearest-color assignment with a mild morphological open.
    Numbers from this backend must be labeled PROVISIONAL / FALLBACK.
    """

    DEFAULT_CENTROIDS: dict[str, tuple[float, float, float]] = {
        # Approx. PyBullet labware palette (R,G,B 0-255). Tuned for sim_provisional.
        "well_plate": (210.0, 170.0, 90.0),
        "tube_rack": (90.0, 140.0, 190.0),
        "centrifuge": (120.0, 120.0, 125.0),
    }

    def __init__(
        self,
        class_names: Sequence[str] | None = None,
        centroids: dict[str, tuple[float, float, float]] | None = None,
        max_dist: float = 55.0,
    ):
        self.class_names = list(class_names) if class_names else list(self.DEFAULT_CENTROIDS)
        self.centroids = dict(centroids) if centroids else dict(self.DEFAULT_CENTROIDS)
        self.max_dist = float(max_dist)

    def calibrate_from_masks(
        self,
        rgb: np.ndarray,
        masks: dict[str, np.ndarray],
        max_dist_scale: float = 2.5,
    ) -> None:
        """Set centroids from GT masks on one RGB (train split smoke only)."""
        img = np.asarray(rgb)
        if img.ndim == 2:
            img = np.stack([img, img, img], axis=-1)
        if img.shape[-1] == 4:
            img = img[..., :3]
        dists = []
        for name, m in masks.items():
            m = np.asarray(m, dtype=bool)
            if not m.any():
                continue
            pix = img[m].astype(np.float32)
            c = pix.mean(axis=0)
            self.centroids[name] = (float(c[0]), float(c[1]), float(c[2]))
            if name not in self.class_names:
                self.class_names.append(name)
            # radius covering ~most of the class cloud
            d = np.linalg.norm(pix - c[None, :], axis=1)
            dists.append(float(np.percentile(d, 90)))
        if dists:
            self.max_dist = max(self.max_dist, max_dist_scale * float(np.median(dists)))

    def detect(self, rgb: np.ndarray, seg: np.ndarray | None = None,
               prompt: str | None = None) -> list[DetectedObject]:
        del seg  # unused
        img = np.asarray(rgb)
        if img.ndim == 2:
            img = np.stack([img, img, img], axis=-1)
        if img.shape[-1] == 4:
            img = img[..., :3]
        h, w = img.shape[:2]
        flat = img.reshape(-1, 3).astype(np.float32)

        names = list(self.class_names)
        if prompt:
            # comma-separated subset filter
            wanted = {p.strip() for p in prompt.split(",") if p.strip()}
            names = [n for n in names if n in wanted] or names

        # Soft competition: assign each pixel to nearest class if within max_dist
        cents = []
        for name in names:
            cents.append(np.asarray(self.centroids.get(name, (128.0, 128.0, 128.0)), dtype=np.float32))
        if not cents:
            return []
        C = np.stack(cents, axis=0)  # Kx3
        # NxK distances
        dist = np.linalg.norm(flat[:, None, :] - C[None, :, :], axis=2)
        nearest = dist.argmin(axis=1)
        nearest_d = dist[np.arange(dist.shape[0]), nearest]

        out: list[DetectedObject] = []
        for i, name in enumerate(names):
            mask = ((nearest == i) & (nearest_d < self.max_dist)).reshape(h, w)
            mask = _morph_open(mask, k=1)
            if mask.any():
                score = float(
                    1.0 - min(1.0, nearest_d[mask.reshape(-1)].mean() / max(self.max_dist, 1.0))
                )
                out.append(DetectedObject(label=name, mask=mask, key=name, score=score))
        return out


def _morph_open(mask: np.ndarray, k: int = 1) -> np.ndarray:
    """Binary morphological open without scipy/cv2 (erode then dilate)."""
    m = np.asarray(mask, dtype=bool)
    for _ in range(k):
        m = _erode3(m)
    for _ in range(k):
        m = _dilate3(m)
    return m


def _erode3(m: np.ndarray) -> np.ndarray:
    pads = [
        np.pad(m, ((1, 0), (0, 0)), constant_values=False)[:-1, :],
        np.pad(m, ((0, 1), (0, 0)), constant_values=False)[1:, :],
        np.pad(m, ((0, 0), (1, 0)), constant_values=False)[:, :-1],
        np.pad(m, ((0, 0), (0, 1)), constant_values=False)[:, 1:],
        m,
    ]
    out = pads[0]
    for p in pads[1:]:
        out = out & p
    return out


def _dilate3(m: np.ndarray) -> np.ndarray:
    pads = [
        np.pad(m, ((1, 0), (0, 0)), constant_values=False)[:-1, :],
        np.pad(m, ((0, 1), (0, 0)), constant_values=False)[1:, :],
        np.pad(m, ((0, 0), (1, 0)), constant_values=False)[:, :-1],
        np.pad(m, ((0, 0), (0, 1)), constant_values=False)[:, 1:],
        m,
    ]
    out = pads[0]
    for p in pads[1:]:
        out = out | p
    return out


class GroundingDINOSAM2Detector(Detector):
    """Real-lab swap-point: text-prompt boxes (Grounding DINO) → masks (SAM 2).

    Heavy packages and checkpoints are optional. Construction raises
    `OptionalDependencyError` with install instructions when unavailable.
    Never downloads weights itself.
    """

    def __init__(
        self,
        gdino_config: str | None = None,
        gdino_weights: str | None = None,
        sam2_config: str | None = None,
        sam2_weights: str | None = None,
        device: str | None = None,
        box_threshold: float = 0.30,
        text_threshold: float = 0.25,
        class_prompts: dict[str, str] | None = None,
    ):
        status = self.dependency_status(
            gdino_config=gdino_config,
            gdino_weights=gdino_weights,
            sam2_config=sam2_config,
            sam2_weights=sam2_weights,
            device=device,
        )
        if not status.ready():
            raise OptionalDependencyError(
                f"Grounding DINO + SAM 2 not ready: {status.detail}\n\n{INSTALL_GDINO_SAM2}"
            )
        self.device = status.device if device is None else device
        self.box_threshold = float(box_threshold)
        self.text_threshold = float(text_threshold)
        self.class_prompts = class_prompts or {
            "well_plate": "translucent 96 well plate . clear microplate",
            "tube_rack": "tube rack . pipette tip box",
            "centrifuge": "benchtop centrifuge",
        }
        self._gdino = None
        self._sam2 = None
        self._gdino_config = gdino_config
        self._gdino_weights = gdino_weights
        self._sam2_config = sam2_config
        self._sam2_weights = sam2_weights
        self._load()

    @classmethod
    def dependency_status(
        cls,
        gdino_config: str | None = None,
        gdino_weights: str | None = None,
        sam2_config: str | None = None,
        sam2_weights: str | None = None,
        device: str | None = None,
    ) -> BackendStatus:
        from pathlib import Path

        missing: list[str] = []
        torch_ok = False
        try:
            import torch  # noqa: F401
            torch_ok = True
        except (ImportError, OSError) as exc:
            missing.append(f"torch ({type(exc).__name__}: {exc})")
        gdino_ok = False
        try:
            import groundingdino  # noqa: F401
            gdino_ok = True
        except (ImportError, OSError):
            missing.append("groundingdino")
        sam_ok = False
        try:
            import sam2  # noqa: F401
            sam_ok = True
        except (ImportError, OSError):
            missing.append("sam2")

        import_ok = bool(torch_ok and gdino_ok and sam_ok)
        weight_paths = [gdino_weights, sam2_weights]
        weights_ok = all(p is not None and Path(p).is_file() for p in weight_paths)
        if gdino_config is not None and not Path(gdino_config).is_file():
            weights_ok = False
            missing.append(f"gdino_config missing: {gdino_config}")
        if sam2_config is not None and not Path(sam2_config).is_file():
            weights_ok = False
            missing.append(f"sam2_config missing: {sam2_config}")
        if not weights_ok:
            missing.append("checkpoint files (pass gdino_weights + sam2_weights)")

        auto_dev, dev_msg = _probe_cuda()
        use_dev = device or auto_dev
        detail_parts = []
        if missing:
            detail_parts.append("missing: " + ", ".join(missing))
        detail_parts.append(dev_msg)
        return BackendStatus(
            name="grounding_dino_sam2",
            import_ok=import_ok,
            weights_ok=weights_ok,
            device=use_dev,
            detail="; ".join(detail_parts),
        )

    def _load(self) -> None:
        # Late imports — only after dependency_status says ready.
        import torch
        from groundingdino.util.inference import load_model as load_gdino

        self._torch = torch
        self._gdino = load_gdino(self._gdino_config, self._gdino_weights)
        self._gdino = self._gdino.to(self.device)
        self._gdino.eval()

        from sam2.build_sam import build_sam2
        from sam2.sam2_image_predictor import SAM2ImagePredictor

        sam = build_sam2(self._sam2_config, self._sam2_weights, device=self.device)
        self._sam2 = SAM2ImagePredictor(sam)

    def detect(self, rgb: np.ndarray, seg: np.ndarray | None = None,
               prompt: str | None = None) -> list[DetectedObject]:
        del seg
        from groundingdino.util.inference import predict as gdino_predict
        import groundingdino.datasets.transforms as T
        from PIL import Image

        img = np.asarray(rgb)
        if img.shape[-1] == 4:
            img = img[..., :3]
        pil = Image.fromarray(img.astype(np.uint8))
        transform = T.Compose(
            [
                T.RandomResize([800], max_size=1333),
                T.ToTensor(),
                T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )
        tensor, _ = transform(pil, None)
        tensor = tensor.to(self.device)

        prompts = dict(self.class_prompts)
        if prompt:
            # single free-text prompt applied as one class key
            prompts = {"object": prompt}

        out: list[DetectedObject] = []
        self._sam2.set_image(img.astype(np.uint8))
        for key, text in prompts.items():
            boxes, logits, _phrases = gdino_predict(
                model=self._gdino,
                image=tensor,
                caption=text,
                box_threshold=self.box_threshold,
                text_threshold=self.text_threshold,
                device=self.device,
            )
            if boxes is None or len(boxes) == 0:
                continue
            # boxes: cxcywh normalized → xyxy pixels
            h, w = img.shape[:2]
            boxes_xyxy = _cxcywh_to_xyxy(boxes.detach().cpu().numpy(), w, h)
            best_i = int(logits.argmax().item()) if hasattr(logits, "argmax") else 0
            box = boxes_xyxy[best_i : best_i + 1]
            masks, scores, _ = self._sam2.predict(
                box=box,
                multimask_output=False,
            )
            mask = np.asarray(masks[0], dtype=bool)
            score = float(scores[0]) if scores is not None else float(logits[best_i])
            out.append(DetectedObject(label=key, mask=mask, key=key, score=score))
        return out


def _cxcywh_to_xyxy(boxes: np.ndarray, w: int, h: int) -> np.ndarray:
    b = np.asarray(boxes, dtype=np.float32)
    if b.size == 0:
        return b.reshape(0, 4)
    cx, cy, bw, bh = b[:, 0] * w, b[:, 1] * h, b[:, 2] * w, b[:, 3] * h
    x0 = cx - bw / 2.0
    y0 = cy - bh / 2.0
    x1 = cx + bw / 2.0
    y1 = cy + bh / 2.0
    return np.stack([x0, y0, x1, y1], axis=1)


def build_detector(
    backend: str = "auto",
    **kwargs: Any,
) -> tuple[Detector, BackendStatus]:
    """Factory: auto → GroundingDINO+SAM2 if ready else ColorSeed fallback."""
    backend = (backend or "auto").lower()
    if backend in ("auto", "grounding_dino_sam2", "gdino_sam2", "sam2"):
        status = GroundingDINOSAM2Detector.dependency_status(
            gdino_config=kwargs.get("gdino_config"),
            gdino_weights=kwargs.get("gdino_weights"),
            sam2_config=kwargs.get("sam2_config"),
            sam2_weights=kwargs.get("sam2_weights"),
            device=kwargs.get("device"),
        )
        if status.ready() and backend != "color":
            try:
                det = GroundingDINOSAM2Detector(
                    gdino_config=kwargs.get("gdino_config"),
                    gdino_weights=kwargs.get("gdino_weights"),
                    sam2_config=kwargs.get("sam2_config"),
                    sam2_weights=kwargs.get("sam2_weights"),
                    device=kwargs.get("device"),
                    class_prompts=kwargs.get("class_prompts"),
                )
                return det, status
            except OptionalDependencyError as exc:
                if backend != "auto":
                    raise
                status = BackendStatus(
                    name=status.name,
                    import_ok=False,
                    weights_ok=False,
                    device=status.device,
                    detail=str(exc).split("\n", 1)[0],
                )
        if backend != "auto":
            raise OptionalDependencyError(status.detail + "\n\n" + INSTALL_GDINO_SAM2)
        # fall through to color seed
        fb = ColorSeedMaskDetector(class_names=kwargs.get("class_names"))
        return fb, BackendStatus(
            name="color_seed_fallback",
            import_ok=True,
            weights_ok=True,
            device="cpu",
            detail=f"FALLBACK color seed; GDINO/SAM2: {status.detail}",
        )

    if backend in ("color", "color_seed", "fallback"):
        det = ColorSeedMaskDetector(class_names=kwargs.get("class_names"))
        return det, BackendStatus(
            name="color_seed_fallback",
            import_ok=True,
            weights_ok=True,
            device="cpu",
            detail="explicit color-seed backend",
        )

    if backend == "sim":
        mapping = kwargs.get("body_to_labware")
        if not mapping:
            raise ValueError("backend=sim requires body_to_labware=")
        return SimMaskDetector(mapping), BackendStatus(
            name="sim_mask",
            import_ok=True,
            weights_ok=True,
            device="cpu",
            detail="PyBullet segmentation oracle",
        )

    raise ValueError(f"unknown detector backend: {backend!r}")

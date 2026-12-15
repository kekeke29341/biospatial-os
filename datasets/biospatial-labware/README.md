# biospatial-labware

**Open parametric labware + instrument + lab-scene catalog for Physical AI in biology labs.**

Version: see `manifest.json` · License: **PolyForm Noncommercial 1.0.0** (same as the repository; commercial use needs a separate license)

This dataset is the licensed asset layer of BioSpatial: reproducible SBS/SLAS-scale
proxies, instrument adjudication hooks, and university wet-lab scene templates.
The simulation code lives in the parent repository. **Geometry and metadata here
are meant to be cited and reused.**

## Why this exists

Robot foundation models see cups and blocks. Lab robots need:

- ANSI/SLAS footprints and grasp spans
- translucent vs opaque optics tags
- mass ranges for centrifuge balance
- scene slots (nest / instrument / clutter) for closed experiment loops

Starting from a **published catalog** lets universities and vendors contribute
SKUs without waiting for a closed sim stack.

## Layout

```
schema/           JSON Schema for labware / instruments / scenes
catalog/labware/  one JSON record per SKU class
catalog/instruments/
catalog/scenes/   university wet-lab templates
assets/proxies/   original parametric OBJ meshes (generated)
scripts/          generate / validate / build
manifest.json     versioned index
```

## Quick start

```bash
# from repo root
python datasets/biospatial-labware/scripts/build_catalog.py
python datasets/biospatial-labware/scripts/validate_catalog.py

# load in Python
from biospatial_os.labware_dataset import load_catalog, labware_to_spec
cat = load_catalog()
print(cat.manifest["counts"])
spec = labware_to_spec(cat.labware["ansi_sbs_96_shallow"], cat)
```

Render a contact sheet of proxies:

```bash
python experiments/render_labware_catalog.py
```

## Design rules (non-negotiable)

1. **Original geometry.** Proxies are generated from published standard
   dimensions, not ripped vendor CAD.
2. **License hygiene.** Optional third-party meshes are *linked* with license +
   attribution, not vendored unless Apache/MIT/CC0/CC-BY compatible.
3. **Adjudication hooks.** Instruments declare how physics scores a load
   (`rotor_imbalance`, `press_fit`, …) so sim success ≠ pose tolerance alone.
4. **Scene-first.** University wet-lab loops are first-class (`scenes/`), not
   afterthoughts bolted onto a single pick-place demo.

## v0 contents

| Class | Count (v0.2-dev) |
|---|---|
| Labware | 12 (plates, racks, tips, tubes, petri, reservoir) |
| Instruments | 410 records (instrument registry + variants) |
| Scenes | 4 university wet-lab templates |

## Roadmap

| Milestone | Deliverable |
|---|---|
| v0.1 | Schema + proxies + university scenes + loader |
| v0.2-dev (now) | World reference harvest + composite scene + more prep instruments |
| v0.2 | Per-SKU RGB-D / mask / depth renders (synthetic) |
| v0.3 | Optional CC-BY mesh pack + USD / MJCF exports |
| v1.0 | DOI + Hugging Face mirror + contribution guide |

外部の参照写真と社内調査メモは公開版に含めていません。ジオメトリはすべて自作のパラメトリックメッシュです。

## Citation

```bibtex
@misc{biospatial_labware_2026,
  title        = {BioSpatial Labware Dataset},
  author       = {BioSpatial},
  year         = {2026},
  howpublished = {https://github.com/kekeke29341/biospatial-os},
  note         = {PolyForm-Noncommercial-1.0.0 parametric labware and lab-scene catalog}
}
```

## Related BioSpatial docs

- `docs/university-lab-loop.md` — problem framing
- `docs/iiv-bench.md` — centrifuge adjudication
- `docs/mujoco-integration.md` — physics twins

# Contributing to biospatial-labware

## Add a labware SKU

1. Add `catalog/labware/<id>.json` matching `schema/labware.schema.json`.
2. Prefer extending `scripts/generate_proxies.py` with an original parametric
   mesh. Do **not** commit proprietary CAD.
3. If linking an external open mesh, put it under `optional_downloads` with
   `url`, `license`, and `attribution` — do not vendor CC-BY-NC or unknown
   licenses.
4. Run:

```bash
python datasets/biospatial-labware/scripts/build_catalog.py
python datasets/biospatial-labware/scripts/validate_catalog.py
pytest tests/test_labware_dataset.py
```

## Add an instrument

Declare `load_interfaces` and `adjudication.mode` so sim can score physics after
pose success (see centrifuge `rotor_imbalance`).

## Add a lab scene

Scenes are the unit of the university auto-lab-loop track: nests, instruments,
spawn distributions. Keep `setting` accurate (`university_wet_lab`, …).

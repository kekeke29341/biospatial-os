# Contributing

個人プロジェクトです。見て、試して、直して、カタログを足してくれる人を歓迎します。

This is a personal project. Issues and pull requests are welcome.

## A good first change

Add or fix a labware, instrument, or scene record:

[datasets/biospatial-labware/CONTRIBUTING.md](datasets/biospatial-labware/CONTRIBUTING.md)

```bash
python datasets/biospatial-labware/scripts/build_catalog.py
python datasets/biospatial-labware/scripts/validate_catalog.py
pytest tests/test_labware_dataset.py
```

Meshes must be original geometry from published dimensions, or a link to a mesh whose license allows redistribution. Don't commit proprietary CAD.

## Before you open a pull request

```bash
pytest -q
```

`bash scripts/ci.sh` runs that, the slow mobile-manipulation test, and the labware catalog validation on Python 3.12.

- Don't commit `.env`, API keys, `audit*.jsonl`, or screen recordings.
- Don't vendor MuJoCo Menagerie meshes (`third_party/mujoco_menagerie/` is ignored on purpose).
- Prefer a small change that a stranger can run from the README.

## What to read

Start at the root [README](README.md) and [docs/README.md](docs/README.md). The catalog README is the asset guide. `docs/ros2-interface.md`, `docs/isaac-integration.md`, and `docs/mujoco-integration.md` are backend and porting notes.

Some files under `docs/` are working notes. They can be shared with the repository under the same license. They are not the contribution guide.

## License

The repository, including the labware catalog, is PolyForm Noncommercial 1.0.0. You may use, modify, and redistribute it for non-commercial purposes. Commercial use needs a separate license from the copyright holder. See [COMMERCIAL.md](COMMERCIAL.md). A pull request does not change that.

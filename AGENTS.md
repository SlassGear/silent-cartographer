# The Silent Cartographer — Agent Instructions

- Fetch the kakunouko program once with `python3 desktop/package.py kit`; the tests and the app need it.
- Run Python tests with `PYTHONPATH=src python3 -m unittest discover -s tests -v`.
- Build desktop UI with `npm --prefix desktop run build`.
- Run headless Electron E2E tests with `SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test`.
- Rebuild desktop icons from the SG-05 cartridge pixels with `python3 desktop/branding/build_icons.py`.
- Build installers with `python3 desktop/package.py desktop` then `npm --prefix desktop run pack`; pushing a `v*` tag builds Linux and Windows installers in CI.
- Tests must not touch this computer's `~/.local/share/slassgear`, `~/Models` or `SLASSGEAR_HOME`: use `tests/support.py` and `isolated()` in `desktop/tests/app.mjs`.
- `python3 desktop/comfy_pack.py --output <folder>` builds the small runtime pack; put its sizes and hashes into `src/silent_cartographer/data/components.json`.
- Keep all pinned weights `.safetensors`-only (except pre-existing trusted `~/Models/shared` `.pth` utilities like `RealESRGAN_x4plus.pth` / `toonout.pth`). Never add unverified `.ckpt` or executable netdisk packages.
- Preserve 12GB VRAM safety invariants on RTX 4070 SUPER: cross-model stages must go through pixel-space handoff (`flux2-vae` / `ae.safetensors` <-> `qwen_image_vae`), flush VRAM between models, and enable tiled VAE when output exceeds 4 MP.
- Release: bump `pyproject.toml`, `src/silent_cartographer/__init__.py` and `desktop/package.json` together, run the release workflow once without a tag (Windows finds bugs Linux does not), then push the tag, check the draft's checksums and publish. Installers and runtime packs (`runtime-N`, prerelease) are released in this repository only.

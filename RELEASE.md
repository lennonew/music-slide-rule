# Releasing Musical Slide Rule

## Cutting a release

```sh
git tag v1.0.0 && git push origin v1.0.0
```

Pushing any `v*` tag triggers the pipeline in
[.github/workflows/release.yml](.github/workflows/release.yml). Nothing else
needs to be done — the release is created automatically when every build
succeeds.

## Pipeline stages

Each stage must fully succeed before the next begins:

| Stage | Runners | What it does |
| ----- | ------- | ------------ |
| **test** | `windows-2025`, `ubuntu-24.04`, `macos-15` (Apple Silicon), `macos-15-intel` | Runs `tests/test_app.py` on every target OS so a broken build never reaches the release. Linux installs Tk + xvfb for the headless display. |
| **build** | same four, via matrix | Installs dependencies from requirements.txt, builds with PyInstaller via the shared spec, stages the executable with LICENSE and README into an archive, uploads it as an artifact (`if-no-files-found: error`). |
| **release** | `ubuntu-24.04` | Downloads all artifacts, writes `SHA256SUMS.txt`, creates the GitHub Release with auto-generated notes and attaches every archive plus the checksums. |

Because `release` waits for *every* build leg, a failed or missing
architecture yields no release at all — an arch is never claimed unless its
build succeeded, and nothing partial is ever published.

## Release assets

Per tag (`v1.0.0` shown):

- `MusicalSlideRule-v1.0.0-windows-x64.zip`
- `MusicalSlideRule-v1.0.0-linux-x86_64.tar.gz`
- `MusicalSlideRule-v1.0.0-macos-apple-silicon.tar.gz`
- `MusicalSlideRule-v1.0.0-macos-intel.tar.gz`
- `SHA256SUMS.txt`

Each archive contains the executable plus LICENSE and README.md.

## Notes & maintenance

- **Permissions**: the workflow defaults to `contents: read`; only the
  release job escalates to `contents: write`.
- **Runner labels** (verified December 2026): `macos-13` retired Dec 2025,
  `macos-14` Nov 2026 — hence `macos-15` / `macos-15-intel`. GitHub retires
  the Intel macOS image in fall 2027; when that happens, drop the
  `macos-x86_64` matrix leg.
- **Python version** is pinned once via the workflow-level
  `PYTHON_VERSION` env var — change it there only.
- Validate workflow edits locally with
  [actionlint](https://github.com/rhysd/actionlint) before pushing tags.
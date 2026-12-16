# Releasing Music Slide Rule

## Cutting a release

```sh
git tag v1.0.0 && git push origin v1.0.0
```

Pushing any `v*` tag triggers the pipeline in
[.github/workflows/release.yml](.github/workflows/release.yml). Nothing else
needs to be done. The release is created automatically when every build
succeeds.

## Monitoring GitHub Actions

- Open the **Actions** tab of the repository and select the *Release* run to
  watch each stage (test → build → release) live.
- A failed leg can be re-run from its run page (**Re-run failed jobs**);
  successful legs are not repeated.
- The release only appears once *all six* build legs have succeeded; a red
  ✗ anywhere means nothing was published yet.

## Pipeline stages

Each stage must fully succeed before the next begins:

| Stage | Runners | What it does |
| ----- | ------- | ------------ |
| **test** | all six targets below | Runs `tests/test_app.py` on every platform so a broken build never reaches the release. Linux installs Tk + xvfb for the headless display. |
| **build** | same matrix | Installs dependencies from requirements.txt, builds with PyInstaller via the shared spec, *validates* the executable exists and is non-empty, stages it with LICENSE and README into an archive, uploads it as an artifact (`if-no-files-found: error`). |
| **release** | `ubuntu-24.04` | Downloads all artifacts, writes `SHA256SUMS.txt`, creates the GitHub Release with auto-generated notes and attaches every archive plus the checksums. |

Because `release` waits for *every* build leg, a failed or missing
architecture yields no release at all. An arch is never claimed unless its
build succeeded, and nothing partial is ever published.

## Build targets

| Target | Runner label | Archive |
| ------ | ------------ | ------- |
| Windows x64 | `windows-2025` | `MusicSlideRule-v1.0.0-windows-x64.zip` |
| Windows ARM64 | `windows-11-arm` | `MusicSlideRule-v1.0.0-windows-arm64.zip` |
| Linux x86_64 | `ubuntu-24.04` | `MusicSlideRule-v1.0.0-linux-x64.tar.gz` |
| Linux ARM64 | `ubuntu-24.04-arm` | `MusicSlideRule-v1.0.0-linux-arm64.tar.gz` |
| macOS Intel x86_64 | `macos-15-intel` | `MusicSlideRule-v1.0.0-macos-intel.zip` |
| macOS Apple Silicon ARM64 | `macos-15` | `MusicSlideRule-v1.0.0-macos-arm64.zip` |

Plus `SHA256SUMS.txt`. Each archive contains the executable plus LICENSE and
README.md. The project name and version come from workflow env / the tag, so
they stay correct for future releases automatically.

## Downloading & verifying a release

- **Download**: repository → **Releases** → pick the tag → *Assets*.
- **Verify checksums** (from the folder containing the downloads):

  ```sh
  # Linux / macOS (--ignore-missing skips archives you didn't download)
  sha256sum -c SHA256SUMS.txt --ignore-missing
  ```

  ```powershell
  # Windows PowerShell: compare against SHA256SUMS.txt manually, or:
  Get-FileHash .\MusicSlideRule-v1.0.0-windows-x64.zip -Algorithm SHA256
  ```

## Known platform limitations

- **Audio**: playback uses `winsound` on Windows and `sounddevice`
  (PortAudio) elsewhere, so all six targets produce sound. Headless CI
  runners have no audio device; the app degrades to silent there by design.
- **WSL audio**: WSL distros expose sound via a PulseAudio server, but
  PortAudio speaks ALSA. Install `libasound2-plugins` and point ALSA at
  pulse (`~/.asoundrc`: `pcm.!default { type pulse }`). The Linux build
  deliberately uses the *system* libasound (not a bundled copy) so newer
  distros' plugin modules resolve correctly. Audio under WSLg can sound
  slightly crackly because it crosses an RDP hop into Windows; the native
  Windows and macOS builds are unaffected.
- **Fonts**: the UI requests Segoe UI; other platforms fall back to their
  default font.
- **macOS Intel**: GitHub retires the Intel macOS runner image in fall 2027.
  When that happens, drop the `macos-intel` matrix leg (noted inline).
- **Runner labels** verified December 2026: `macos-13` retired Dec 2025 and
  `macos-14` Nov 2026, hence `macos-15` / `macos-15-intel`.

## Notes & maintenance

- **Permissions**: the workflow defaults to `contents: read`; only the
  release job escalates to `contents: write`.
- **Action pinning**: all third-party actions are pinned to full commit SHAs
  with version comments (checkout v5.1.0, setup-python v5.6.0,
  upload-artifact v4.6.2, download-artifact v4.3.0). Bump them deliberately.
- **Python version** is pinned once via the workflow-level `PYTHON_VERSION`
  env var; change it there only.
- Validate workflow edits locally with
  [actionlint](https://github.com/rhysd/actionlint) before pushing tags.
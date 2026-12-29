# Cutting a release

This is the release checklist for Musical Slide Rule. Everything below is
driven by one action: **pushing a version tag**. The CI workflow owns
push/PR testing ([ci.yml](.github/workflows/ci.yml)); the release workflow
([release.yml](.github/workflows/release.yml)) owns tag-triggered building
and publishing.

## 1. Prepare

1. **Decide the version** (semantic versioning: `MAJOR.MINOR.PATCH`).
   Review [CHANGELOG.md](CHANGELOG.md): the release version must already
   have a dated section there; the published release notes are extracted
   from that exact section, so the two can never disagree.
2. **Update the version constant** in [pyproject.toml](pyproject.toml)
   (`project.version`). The release workflow *fails* if the tag does not
   match this value, so a mismatch is caught, not published.
3. Commit both on `main` and let CI run green on all six targets.

## 2. Tag and publish

```sh
git tag v1.0.0            # the version, prefixed with v
git push origin v1.0.0
```

Pushing the tag starts the release workflow, which for every target
platform:

1. verifies the tag matches the `pyproject.toml` version;
2. runs `ruff`, `mypy` and the full `pytest` suite (a failed test blocks
   the release);
3. builds the executable with
   `pyinstaller --noconfirm music-slide-rule.spec`;
4. **smoke-runs the packaged executable** (`--smoke` builds the whole UI
   and exits non-zero on any problem), so a published artefact is proven
   to start, not merely to exist;
5. renames the artefact for its platform
   (`MusicalSlideRule-1.0.0-windows-x64.exe`, …) and writes a per-file
   SHA-256 checksum.

The publish job waits for *all six* build jobs (`fail-fast: false`,
`needs: build`), then collects every artefact, writes a combined
`SHA256SUMS.txt`, extracts the release notes from the CHANGELOG section
for that version, and creates the GitHub release with
`gh release create`. A failed build or test therefore cannot accidentally
produce a published release.

## 3. Verify

On the [releases page](https://github.com/lennonew/music-slide-rule/releases):

- the release title and tag match (`v1.0.0`);
- the notes are the CHANGELOG section for that version;
- six executables are attached (Windows x64/ARM64, Linux x86_64/ARM64,
  macOS ARM64/x86_64) plus `SHA256SUMS.txt`;
- every artefact is non-empty (an empty build fails the workflow before
  this point).

## Target platforms

| Platform | Runner | Artefact |
| -------- | ------ | -------- |
| Windows x64 | `windows-2025` | `MusicalSlideRule-<ver>-windows-x64.exe` |
| Windows ARM64 | `windows-11-arm` | `MusicalSlideRule-<ver>-windows-arm64.exe` |
| Linux x86_64 | `ubuntu-24.04` | `MusicalSlideRule-<ver>-linux-x64` |
| Linux ARM64 | `ubuntu-24.04-arm` | `MusicalSlideRule-<ver>-linux-arm64` |
| macOS Apple Silicon | `macos-15` | `MusicalSlideRule-<ver>-macos-arm64` |
| macOS Intel | `macos-15-intel` | `MusicalSlideRule-<ver>-macos-x64` |

The build configuration is the single
[music-slide-rule.spec](music-slide-rule.spec) on every platform; see
[BUILD.md](BUILD.md) for what it bundles and why PyInstaller.

## Notes

- **Do not overwrite an existing release.** Re-pushing the same tag fails
  at `gh release create` (the release already exists); delete or amend the
  release deliberately if you mean to replace it.
- **Executables are unsigned.** Windows shows a SmartScreen prompt on
  first launch and macOS a Gatekeeper prompt; both are documented as known
  limitations in the README until a code-signing certificate exists.
- **Checksums.** Anyone can verify a download with
  `sha256sum -c SHA256SUMS.txt` (or `shasum -a 256` on macOS).
# Security policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 1.0.0   | yes       |

## Reporting a vulnerability

Musical Slide Rule is a desktop app: it reads a settings file, writes
MIDI files and (optionally) listens to a MIDI keyboard. That makes most
security questions about dependencies and file handling rather than
network attack surface, but report anything unusual:

- Open a [GitHub issue](https://github.com/lennonew/music-slide-rule/issues)
  for anything non-sensitive.
- For something sensitive (a dependency advisory, a path-traversal
  question, or anything you would rather not publish), use the
  repository's **Security → Advisories** page to report privately, or
  email the maintainer if you prefer.

Please include the platform, the app version (or commit) and, where
relevant, the dependency you are asking about.

## Dependency monitoring

[Dependabot](.github/dependabot.yml) checks the Python packages and the
pinned GitHub Actions weekly, so security updates arrive as pull
requests rather than surprises. The runtime dependencies are few on
purpose: `customtkinter`, `pillow`, `sounddevice` and `numpy` (the last
two only on non-Windows platforms), with `python-rtmidi` optional.
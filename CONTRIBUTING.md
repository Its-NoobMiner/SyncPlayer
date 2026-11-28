# Contributing to SyncPlayer

Thanks for helping make synchronized playback more reliable across platforms. You can contribute without signing credentials or access to the production service.

## Getting started

- Read the [README](README.md) and pick a reproducible issue or improvement.
- Fork the repository, create a descriptive branch and keep changes focused.
- Use synthetic media fixtures or media you own. Never include a private movie, room ticket, server secret, personal data or production configuration.
- Run `python -m pytest -q` after installing the development dependencies. For web or Android changes, run the relevant client tests and note any platform checks you could not run.
- Explain your change, why it is needed and what tests you ran in the pull request. Include screenshots for UI changes when useful, with private data removed.

## Areas of interest

- Playback synchronization and timing accuracy
- Network reconnect and room protocol behavior
- Windows, Android and web interoperability
- Accessibility, keyboard controls and English/Persian localization
- Self-hosting, documentation, reproducible builds and security

We welcome respectful, constructive discussion. By contributing, you agree to license your contributions under the applicable repository license and confirm you have the right to submit them.

For security-sensitive reports, follow [SECURITY.md](SECURITY.md) rather than filing a public issue.

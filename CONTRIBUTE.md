# Contribute to Lightning Piggy Clock

The app targets MicroPythonOS 0.25.0 on an 800 × 480 touchscreen. You can run the Python tests and build a package without a board, network connection or wallet.

## Local checks

Use Python 3.11 or newer. From the repository root, create a virtual environment and install the development tools.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
python -m unittest discover -s tests -v
mpy-cross -O3 -march=rv32imc -o clock.mpy app/assets/piggy_clock.py
mpy-cross -O3 -march=rv32imc -o blocks.mpy app/assets/piggy_blocks.py
python package.py
```

The Python tests simulate the clock, touchscreen and audio APIs. Cross-compilation checks compatibility with the ESP32-P4. The release package contains Python source and the runtime assets. Keep new runtime files in the explicit list in `package.py` and update the package test alongside it. Follow the [installation guide](README.md) to try a local build.

Rebuild the transparent pink wallet shortcut with `rsvg-convert docs/images/wallet.svg -o app/res/lightning-piggy.png`. Keep the 24 × 24 canvas and the full button tap area.

Run `python scripts/banner.py` to rebuild the README banner from the fixed-width block lettering. Its SVG paths keep the rows aligned across mobile and desktop fonts.

## Test a change

- **Blockclock** — check a fresh snapshot, streamed updates, offline recovery and a seven-digit height. Switch to Classic and confirm the stream closes.
- **Display** — check the full clock face and settings at 800 × 480, including 12-hour time and dim mode.
- **Alarm** — set an alarm a minute ahead, preview at low volume and leave the clock open. Check the repeat, snooze, dismiss and silent fallback.
- **Time zones** — use simulated times and synthetic network identifiers. Cover daylight saving changes and reconnecting after losing Wi-Fi.

## Send a pull request

Describe the change and which checks you ran. Include screenshots from the emulator for visible changes. Keep logs, credentials, device paths, private URLs, network names and personal screenshots out of commits and issue reports. Use the [security policy](SECURITY.md) for sensitive reports.

## Releases

CI runs on pull requests, pushes to main and version tags. It checks formatting, tests, documentation, secrets and cross-compilation, then builds a downloadable package with a SHA-256 checksum. Maintainers can publish a GitHub release by pushing a tag matching the manifest version, such as `v1.2.0`, from a tested main commit. The release job uses the package from that workflow run.

### BadgeHub

The release job calls the [BadgeHub workflow](.github/workflows/badgehub.yml) after GitHub publishes a stable version. It downloads the MPK and checksum from that release, checks the package ID and version, and publishes the MPK and its icon for `mpos_api_0`. It verifies the public version and package digest. A store failure leaves the GitHub release available.

For first-time setup, register `com.lightningpiggy.clock` as a Utility project on BadgeHub and save its project API token in the GitHub Actions repository secret `BADGEHUB_API_TOKEN`. Use a dedicated project. The workflow manages the draft metadata, `Piggy-Clock.mpk` and `icon_64x64.png`. It stops if other draft files need review.

To publish an existing release or retry after fixing a token, open **Actions → BadgeHub → Run workflow** on **main**. The default dry run checks the latest stable download without contacting BadgeHub. Clear the verification-only checkbox to publish. Repeating the same verified release skips the upload. A version already published with a different package requires a new release.

The curated [MicroPythonOS catalogue](https://github.com/MicroPythonOS/apps) is separate. Its maintainers review the index, icon and MPK in a pull request.

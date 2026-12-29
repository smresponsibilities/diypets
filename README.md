<a href="https://allmcps.com/mcp/diypets?verify=8cee6e23-5be2-497b-8ba5-1adcc8fd6764"><img src="https://allmcps.com/api/badge/diypets?style=featured" alt="AllMCPs" height="32" /></a>

# diypets

[![smresponsibilities/diypets MCP server](https://glama.ai/mcp/servers/smresponsibilities/diypets/badges/score.svg)](https://glama.ai/mcp/servers/smresponsibilities/diypets)
[![WinGet](https://img.shields.io/winget/v/smresponsibilities.diypets?label=WinGet&color=0078D4)](https://github.com/microsoft/winget-pkgs/tree/master/manifests/s/smresponsibilities/diypets)
[![crates.io](https://img.shields.io/crates/v/diypets)](https://crates.io/crates/diypets)
[![GitHub release](https://img.shields.io/github/v/release/smresponsibilities/diypets)](https://github.com/smresponsibilities/diypets/releases/latest)
[![AllMCPs Verified](https://allmcps.com/api/badge/diypets)](https://allmcps.com/mcp/diypets?verify=8cee6e23-5be2-497b-8ba5-1adcc8fd6764)

![DIYPets — Make your own desktop pets](brand/social-preview-v2/diypets-social-card.png)

Free animated pets that walk around your desktop. Choose one of five built-in animals, keep up to eight pets on screen, or create your own sprite. You can also connect Claude Code or Cursor to make your pets react while you work.

DIYPets is open source, written in Rust, and works without an AI agent.

Live sandbox: [shivammahajan.com/diypets](https://shivammahajan.com/diypets/) · Package: [crates.io/crates/diypets](https://crates.io/crates/diypets)

![DIYPets built-in mascots](docs/og-image.png)

## Install

Choose **one** method for your computer. If you only want to try the pets, the [browser playground](https://shivammahajan.com/diypets/#playground) needs no installation.

| Computer | Recommended method |
| :--- | :--- |
| Windows x64 | [WinGet](#windows-x64) |
| Apple Silicon Mac or x86-64 Linux | [Release installer](#linux-x86-64--macos-apple-silicon) |
| Already use Scoop or Homebrew? | [Other package managers](#other-package-managers) |

Native rendering and interactions vary by platform and display server. The browser playground is independent of native desktop support.

### Windows (x64)

Open PowerShell or Windows Terminal:

```powershell
winget install diypets
```

If WinGet finds multiple matches, select the official package explicitly with `winget install --id smresponsibilities.diypets --exact --source winget`.

Once installation finishes, open a new terminal and run `diypets` to start your first pet.

To update later, quit the pet and close Settings and Creator, then run:

```powershell
winget upgrade diypets
```

If the upgrade query is ambiguous, use `winget upgrade --id smresponsibilities.diypets --exact --source winget`.

Alternatively, download and review the PowerShell installer before running it:

```powershell
$installer = Join-Path $env:TEMP "diypets-install.ps1"
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/smresponsibilities/diypets/main/install.ps1 -OutFile $installer
```

Review the downloaded script, then run:

```powershell
& $installer
```

### Linux (x86-64) / macOS (Apple Silicon)

In a terminal, download the installer:

```bash
curl -fsSL https://raw.githubusercontent.com/smresponsibilities/diypets/main/install.sh -o diypets-install.sh
```

Review it, then run:

```bash
bash diypets-install.sh
```

Follow the PATH instructions printed by the installer before running `diypets`.

Both installation scripts verify the published SHA-256 checksum and retain bundled assets. On Linux the installer also checks shared-library resolution for all three binaries before replacing installed files. On Ubuntu 24.04 x86-64, install the required runtime libraries (including `libgtk-3-0t64`, `libayatana-appindicator3-1`, `libxdo3`, `libgl1`, `libegl1`, `libxkbcommon-x11-0`, `libxcb-shape0`, `libxcb-xfixes0` and `libxcb-render0`) if missing. Equivalent package names vary by distribution. You can also download and extract a matching archive from [GitHub Releases](https://github.com/smresponsibilities/diypets/releases/latest). Start a new terminal or follow the PATH instructions. Other architectures must build from source.

### Other package managers

**Scoop (Windows x64)** — requires Scoop already installed:

```powershell
scoop bucket add diypets https://github.com/smresponsibilities/diypets-bucket
scoop install diypets
```

Update with `scoop update diypets`. The bucket only needs to be added once.

**Homebrew (Apple Silicon macOS / Linux x64)** — requires Homebrew already installed:

```bash
brew install smresponsibilities/diypets/diypets
```

Update with `brew upgrade smresponsibilities/diypets/diypets`. If the tap is already installed, `brew install diypets` and `brew upgrade diypets` are shorter alternatives when the formula name is unambiguous.

**Cargo (build from source)** — requires Rust and platform development dependencies:

```bash
cargo install diypets --locked
```

Run the same command again to update to the latest published crate. Keep `--locked` for reproducible dependency resolution.

Published on [crates.io](https://crates.io/crates/diypets) and the [WinGet community catalog](https://github.com/microsoft/winget-pkgs/tree/master/manifests/s/smresponsibilities/diypets). Scoop and Homebrew use the [project's bucket](https://github.com/smresponsibilities/diypets-bucket) and [tap](https://github.com/smresponsibilities/homebrew-diypets). Package manager versions may lag behind GitHub Releases. For the complete bundled assets, prefer the checksum-verified release archive or installation scripts.

The WinGet manifest declares the Microsoft Visual C++ v14 x64 runtime (`Microsoft.VCRedist.2015+.x64`). For manual ZIP or Scoop installation, install the current [Microsoft x64 redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) if required. Run `diypets --version` and `diypets doctor` to check your installation.

The macOS runner uses a native alpha surface. Linux requires a composited X11 session or XWayland with a depth-32 ARGB visual and support for desktop window positioning. The Linux X11 runner also needs the runtime XKB library (Debian/Ubuntu: `sudo apt install libxkbcommon-x11-0`; Fedora: `libxkbcommon-x11`). Native Wayland global desktop movement is not supported; the runner exits with a diagnostic if no usable X11 display/compositor is available. XWayland compositor-specific behavior requires validation. Fullscreen auto-hide detection is currently Windows-only. See [the P0 audit](docs/cross-platform-rendering-p0.md) for outstanding native acceptance gates.

## Start using DIYPets

Run `diypets` in a terminal. A pet should appear on your desktop. Open Settings or Creator from a second terminal if the first is still running.

| Command (run one at a time) | What it does |
| :--- | :--- |
| `diypets` | Start your desktop pet |
| `diypets-settings` | Choose a pet, change its size or behavior |
| `diypets-creator` | Create or edit a sprite |
| `diypets say "Build passed"` | Show a speech bubble on a running pet |
| `diypets export-gif pet.xml` | Export a GIF from your own XML pack (replace `pet.xml` with its path) |
| `diypets --version` | Check your installed version and build |
| `diypets doctor` | Find settings and logs |

To stop the pet, choose **Quit** from the DIYPets tray/menu-bar icon where available. On Windows, the pet context menu also provides interactions. If no pet appears, follow the troubleshooting steps below.

### Update reminders

DIYPets checks for a newer compatible stable GitHub release after startup and daily while running. The pet and tray can announce the release; Settings provides manual checks, an automatic-check toggle, release notes, a one-day reminder and a skip-version action. Checks share a local cache; no telemetry or automatic binary replacement. Your installed package manager may lag behind GitHub: follow the original installation method above and close DIYPets before upgrading. A notification is not proof that a package-manager update is ready. Offline checks back off and never block the desktop.

In the update banner, open **Upgrade options** and choose your original installation method. DIYPets never guesses package ownership or executes the command; you can copy a supported, package-scoped command. Choose the **same installation method** you originally used. Quit the pet, Settings and Creator first. Check the available package version before upgrading; a GitHub release does not establish registry availability.

| Original installation | Manual upgrade |
| --- | --- |
| WinGet | `winget upgrade --id smresponsibilities.diypets --exact` |
| Scoop | `scoop update diypets` |
| Homebrew | `brew upgrade smresponsibilities/diypets/diypets` |
| Cargo | `cargo install diypets --locked` |
| Manual archive or installer | Review the official release and checksum; follow the original installation instructions above |
| Other package manager or unknown origin | Check the original package source; do not mix installers |

No commands are executed by the reminder. **Check package source** in Upgrade options explicitly checks whether the displayed stable version is listed by crates.io, WinGet, Scoop, Homebrew, AUR, Nix or DEB (where supported). It uses bounded read-only HTTPS metadata requests, no installed-package detection, no package-manager invocation and no automatic registry polling. A listed version does not prove installability, verified archive bytes or successful installation; check your original package manager before upgrading. Nix checks the official tagged flake plus the matching Cargo manifest; DEB checks the exact stable GitHub release for the amd64 package and its checksum metadata. These checks do not establish nixpkgs, APT repository or install availability. See [next stable Linux package acceptance](docs/next-stable-linux-packages.md).

### Troubleshooting

- **Command not found:** Open a new terminal and check PATH. For a manually extracted Windows ZIP, run `.\diypets.exe` from its folder.
- **No pet visible:** Check whether Quiet Mode or fullscreen auto-hide is enabled, where available. Open Settings, then run `diypets doctor` and inspect the reported log directory.
- **Different version from the website:** Package-manager versions may lag behind the latest GitHub release. Run `diypets --version` to check what is installed.

The settings file can be located beside a complete extracted app/asset tree, or in the user data directory:

| Platform | Default user data directory |
| :--- | :--- |
| Windows | `%APPDATA%\diypets` |
| macOS | `~/Library/Application Support/diypets` |
| Linux | `$XDG_DATA_HOME/diypets` or `~/.local/share/diypets` |

A Windows Scoop install keeps bundled pets under Scoop but reads and writes preferences in `%APPDATA%\diypets`. A manually extracted portable copy with its own `assets/` still keeps preferences alongside the application. Older releases through 0.4.4 can instead report `settings.toml` inside a Scoop version directory. Before cleaning up an old version, check its reported path; back up that file if you want its preferences. This change does not move, replace, or delete an existing settings file.

Use the paths printed by `diypets doctor` rather than assuming settings and logs share a directory. When [reporting a bug](https://github.com/smresponsibilities/diypets/issues/new), include the version, OS, display server (Linux), reproduction steps and relevant log excerpts. Remove any personal paths or other sensitive information before sharing logs.

## What's included

| Component | Details |
| :--- | :--- |
| Runner (`diypets`) | Desktop mascot rendering, motion, and multi-pet herds (up to 8). Win32 uses `UpdateLayeredWindow`; rendering, window-ledge walking, squash-and-stretch and fullscreen auto-hide behavior varies by OS. Native Wayland global desktop positioning is not supported by this runner. |
| Packs | Five built-in pixel mascots (Highland Cow, Dog, Polar Bear, Goat, Stegosaurus) plus an on-demand eSheep XML pack catalog. |
| Studio (`diypets-creator`) | 128x128 layered pixel editor, Marquee Select, Mirror X, Onion Skinning, 1-click Auto-Outline, SVG auto-rigging, 4x EPX RotSprite rotation, live sandbox and XML export. |
| Agent MCP (`diypets mcp`) | Stdio and local HTTP MCP server for agent-driven reactions, custom SVG mascots and herd management. |

## MCP configuration

`mcp-name: io.github.smresponsibilities/diypets`

Add the stdio server to the appropriate configuration file for Claude Desktop, Cursor or Claude Code:

```json
{
  "mcpServers": {
    "diypets": {
      "command": "diypets",
      "args": ["mcp"]
    }
  }
}
```

For Claude Code or Cursor lifecycle hooks, use `diypets hooks install claude-code` or `diypets hooks install cursor`. Use `diypets hooks status` to inspect installed hooks and `diypets hooks uninstall all` to remove DIYPets hook entries. Add `--project` for project-scoped configuration.

### MCP tools

| Tool | Purpose |
| :--- | :--- |
| `launch_app` | Launch the desktop app from the stdio bridge if not running. |
| `say` | Display a speech bubble (up to 160 characters). |
| `react_pet` | Trigger a mascot reaction and optional speech bubble. |
| `create_pet_from_svg` | Auto-rig, install and optionally spawn a mascot from inline SVG (up to 64 KiB) or a local SVG path. |
| `spawn_pet` | Add a mascot to the herd (up to eight pets). |
| `drop_ball` | Drop a physics toy for the herd. |
| `set_follow_cursor` | Toggle cursor-following play mode. |
| `list_herd` | Return active mascot count and pack IDs. |

The headless stdio bridge can initialize and list tools without a display. Desktop reactions require the running desktop app. The local HTTP endpoint accepts non-browser loopback clients and rejects unrelated browser origins (including other localhost ports); use the stdio transport for browser-based MCP inspectors via their local proxy.

## Building & testing

```bash
cargo test --locked --all-targets
cargo clippy --locked --all-targets -- -D warnings
python scripts/validate_sprites.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [TICKETS.md](TICKETS.md) for open starter issues and roadmap items.

## License

Licensed under MIT. Third-party credits and notices remain in CREDITS.md.

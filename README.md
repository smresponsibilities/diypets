# diypets  [![smresponsibilities/diypets MCP server](https://glama.ai/mcp/servers/smresponsibilities/diypets/badges/score.svg)](https://glama.ai/mcp/servers/smresponsibilities/diypets)  Cross-platform desktop mascot engine written in Rust (~7.8 MB idle RAM), with multi-pet herds, a built-in 2D/SVG sprite studio, and an MCP server for coding agents.  Live sandbox: [shivammahajan.com/diypets](https://shivammahajan.com/diypets/) · Package: [crates.io/crates/diypets](https://crates.io/crates/diypets)  ![DIYPets built-in mascots](docs/og-image.png)

## Install

### Windows (x64)

Install from the Microsoft WinGet community catalog:

```powershell
winget install diypets
```

If needed, use the exact package identifier:

```powershell
winget install --id smresponsibilities.diypets --exact
```

To update the installed package, close running DIYPets executables and run:

```powershell
winget upgrade --id smresponsibilities.diypets --exact
```

Alternatively, download and review the PowerShell installer before running it:

```powershell
$installer = Join-Path $env:TEMP "diypets-install.ps1"
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/smresponsibilities/diypets/main/install.ps1 -OutFile $installer
& $installer
```

### Linux (x86-64) / macOS (Apple Silicon)

```bash
curl -fsSL https://raw.githubusercontent.com/smresponsibilities/diypets/main/install.sh -o diypets-install.sh
bash diypets-install.sh
```

Both installation scripts verify the published SHA-256 checksum and retain bundled assets. On Ubuntu 24.04 x86-64, install the Linux runtime prerequisites before running the installer:

```bash
sudo apt-get install libgtk-3-0t64 libayatana-appindicator3-1 libxdo3 libgl1 libegl1 libxkbcommon-x11-0 libxcb-shape0 libxcb-xfixes0 libxcb-render0
```

The Linux installer checks the shared-library requirements of all three executables before changing an existing installation. Other Linux distributions use their equivalent library packages; it never installs system packages automatically. You can also download and extract a matching archive from [GitHub Releases](https://github.com/smresponsibilities/diypets/releases/latest). Start a new terminal or follow the PATH instructions. Other architectures must build from source.

### Other package managers

```bash
# Scoop (own bucket, Windows)
scoop bucket add diypets https://github.com/smresponsibilities/diypets-bucket
scoop install diypets

# Homebrew (own tap, macOS arm64 / Linux x64)
brew install smresponsibilities/tap/diypets

# From source via Cargo
cargo install diypets
```

Published on [crates.io](https://crates.io/crates/diypets) and [WinGet](https://github.com/microsoft/winget-pkgs/pull/487350). Package manager versions may lag behind GitHub Releases.

## Usage  ```bash diypets                       # start desktop pet runner diypets say "Build passed"    # trigger a speech bubble on the active pet diypets mcp                   # run stdio MCP server for Claude / Cursor / Codex diypets hooks install all     # auto-wire Claude Code & Cursor lifecycle hooks diypets export-gif pet.xml    # export a lossless transparent looping GIF diypets doctor                # print config path, logs, herd state, and build info diypets --version             # print version, git commit, and target triple diypets-settings              # open herd & behavior settings UI diypets-creator               # open 2D/SVG pet studio ```  Right-click any pet or the system tray icon to drop a bouncy ball, toggle Follow Cursor, headpat, sleep, or clone up to 8 pets. Settings live in `%APPDATA%\diypets\settings.toml` (Windows) or `~/.config/diypets/settings.toml` (macOS/Linux); rotating logs auto-prune after 7 days in the sibling `logs/` directory.  ## What's included  | Component | Details | | :--- | :--- | | Runner (`diypets`) | Per-pixel layered transparency (Win32 `UpdateLayeredWindow`, Cocoa, X11/Wayland), window-ledge walking, squash-and-stretch physics, fullscreen auto-hide, multi-pet herds (up to 8). | | Packs | 5 built-in pixel mascots (Highland Cow, Dog, Polar Bear, Goat, Stegosaurus) plus on-demand eSheep XML pack catalog (27+ community packs). | | Studio (`diypets-creator`) | 128x128 layered pixel editor, Marquee Select, Mirror X, Onion Skinning, 1-click Auto-Outline, SVG auto-rigging, 4x EPX RotSprite rotation, live sandbox, and XML export. | | Agent MCP (`diypets mcp`) | Stdio & local HTTP MCP server for agent-driven reactions, custom SVG mascots, and herd management. |  ## MCP configuration  `mcp-name: io.github.smresponsibilities/diypets`  Add to Claude Desktop, Cursor, or Claude Code (`mcp.json`):  ```json {   "mcpServers": {     "diypets": {       "command": "diypets",       "args": ["mcp"]     }   } } ```  ### MCP tools  | Tool | Purpose | | :--- | :--- | | `launch_app` | Launch the desktop app from the stdio bridge if not running. | | `say` | Display a speech bubble (up to 160 characters). | | `react_pet` | Trigger a mascot reaction and optional speech bubble. | | `create_pet_from_svg` | Auto-rig, install and optionally spawn a mascot from inline SVG (up to 64 KiB) or a local SVG path. | | `spawn_pet` | Add a mascot to the herd (up to eight pets). | | `drop_ball` | Drop a physics toy for the herd. | | `set_follow_cursor` | Toggle cursor-following play mode. | | `list_herd` | Return active mascot count and pack IDs. |  The headless stdio bridge can initialize and list tools without a display. Desktop reactions require the running desktop app. The local HTTP endpoint accepts non-browser loopback clients and rejects unrelated browser origins (including other localhost ports); use the stdio transport for browser-based MCP inspectors via their local proxy. Close running DIYPets executables before upgrading on Windows.  ## Building & testing  ```bash cargo test --all-targets cargo clippy --all-targets -- -D warnings python scripts/validate_sprites.py   # checks sprite transparency, foot baselines, and generates walk GIFs ```  See [CONTRIBUTING.md](CONTRIBUTING.md) and [TICKETS.md](TICKETS.md) for open starter issues and roadmap items.  ## License  Dual-licensed under MIT or Apache-2.0.

## Runtime prerequisites

Windows portable installs (including Scoop and the PowerShell script) require the current [Microsoft Visual C++ v14 x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/) (`Microsoft.VCRedist.2015+.x64`). WinGet declares this dependency. The script does not install system prerequisites. The Windows Settings and Creator candidate uses Direct3D 12; release acceptance must verify actual rendered desktop windows. Linux releases target Ubuntu 24.04's glibc baseline; current v0.4.3 Linux binaries are not compatible with that baseline. Do not replace published archives in place.

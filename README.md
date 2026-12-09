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

Both installation scripts verify the published SHA-256 checksum and retain bundled assets. You can also download and extract a matching archive from [GitHub Releases](https://github.com/smresponsibilities/diypets/releases/latest). Start a new terminal or follow the PATH instructions. Other architectures must build from source.

### Other package managers

```bash
# Scoop (own bucket, Windows)
scoop bucket add diypets https://github.com/smresponsibilities/diypets-bucket
scoop install diypets

# Homebrew (own tap, macOS arm64 / Linux x64)
brew install smresponsibilities/diypets/diypets

# From source via Cargo
cargo install diypets --locked
```

Published on [crates.io](https://crates.io/crates/diypets) and the [WinGet community catalog](https://github.com/microsoft/winget-pkgs/tree/master/manifests/s/smresponsibilities/diypets). Scoop and Homebrew use the [project's bucket](https://github.com/smresponsibilities/diypets-bucket) and [tap](https://github.com/smresponsibilities/homebrew-diypets). Package manager versions may lag behind GitHub Releases. For the complete bundled assets, prefer the checksum-verified release archive or installation scripts.

The WinGet manifest declares the Microsoft Visual C++ v14 x64 runtime. For manual ZIP or Scoop installation, install the current [Microsoft x64 redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) if required. Run `diypets --version` and `diypets doctor` to check your installation.

Native rendering and desktop interaction behavior varies by platform/display server. Browser demos work without native installation.

## Usage  ```bash diypets                       # start desktop pet runner diypets say "Build passed"    # trigger a speech bubble on the active pet diypets mcp                   # run stdio MCP server for Claude / Cursor / Codex diypets hooks install all     # auto-wire Claude Code & Cursor lifecycle hooks diypets export-gif pet.xml    # export a lossless transparent looping GIF diypets doctor                # print config path, logs, herd state, and build info diypets --version             # print version, git commit, and target triple diypets-settings              # open herd & behavior settings UI diypets-creator               # open 2D/SVG pet studio ```  Right-click any pet or the system tray icon to drop a bouncy ball, toggle Follow Cursor, headpat, sleep, or clone up to 8 pets. Settings live in `%APPDATA%\diypets\settings.toml` (Windows) or `~/.config/diypets/settings.toml` (macOS/Linux); rotating logs auto-prune after 7 days in the sibling `logs/` directory.  ## What's included  | Component | Details | | :--- | :--- | | Runner (`diypets`) | Desktop mascot rendering, motion, and multi-pet herds (up to 8). Win32 uses `UpdateLayeredWindow`; rendering, window-ledge walking, squash-and-stretch and fullscreen auto-hide behavior varies by OS. Native Wayland global desktop positioning is not guaranteed. | | Packs | 5 built-in pixel mascots (Highland Cow, Dog, Polar Bear, Goat, Stegosaurus) plus on-demand eSheep XML pack catalog (27+ community packs). | | Studio (`diypets-creator`) | 128x128 layered pixel editor, Marquee Select, Mirror X, Onion Skinning, 1-click Auto-Outline, SVG auto-rigging, 4x EPX RotSprite rotation, live sandbox, and XML export. | | Agent MCP (`diypets mcp`) | Stdio & local HTTP MCP server for agent-driven reactions, custom SVG mascots, and herd management. |  ## MCP configuration  `mcp-name: io.github.smresponsibilities/diypets`  Add to Claude Desktop, Cursor, or Claude Code (`mcp.json`):  ```json {   "mcpServers": {     "diypets": {       "command": "diypets",       "args": ["mcp"]     }   } } ```  ### MCP tools  | Tool | Purpose | | :--- | :--- | | `launch_app` | Launch the desktop app from the stdio bridge if not running. | | `say` | Display a speech bubble (up to 160 characters). | | `react_pet` | Trigger a mascot reaction and optional speech bubble. | | `create_pet_from_svg` | Auto-rig, install and optionally spawn a mascot from inline SVG (up to 64 KiB) or a local SVG path. | | `spawn_pet` | Add a mascot to the herd (up to eight pets). | | `drop_ball` | Drop a physics toy for the herd. | | `set_follow_cursor` | Toggle cursor-following play mode. | | `list_herd` | Return active mascot count and pack IDs. |  The headless stdio bridge can initialize and list tools without a display. Desktop reactions require the running desktop app. The local HTTP endpoint accepts non-browser loopback clients and rejects unrelated browser origins (including other localhost ports); use the stdio transport for browser-based MCP inspectors via their local proxy. Close running DIYPets executables before upgrading on Windows.  ## Building & testing  ```bash cargo test --all-targets cargo clippy --all-targets -- -D warnings python scripts/validate_sprites.py   # checks sprite transparency, foot baselines, and generates walk GIFs ```  See [CONTRIBUTING.md](CONTRIBUTING.md) and [TICKETS.md](TICKETS.md) for open starter issues and roadmap items.  ## License  Dual-licensed under MIT or Apache-2.0.
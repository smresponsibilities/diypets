# diypets

[![smresponsibilities/diypets MCP server](https://glama.ai/mcp/servers/smresponsibilities/diypets/badges/score.svg)](https://glama.ai/mcp/servers/smresponsibilities/diypets)

Cross-platform desktop mascot engine written in Rust, with multi-pet herds, a built-in 2D/SVG sprite studio, and an MCP server for coding agents.

Live sandbox: [shivammahajan.com/diypets](https://shivammahajan.com/diypets/) · Package: [crates.io/crates/diypets](https://crates.io/crates/diypets)

![DIYPets built-in mascots](docs/og-image.png)

## Install

### Windows (x64)

Install from the Microsoft WinGet community catalog using the exact package identifier:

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

## Usage

```bash
diypets                         # start desktop pet runner
diypets say "Build passed"      # display a speech bubble on the active pet
diypets mcp                     # run the stdio MCP server
diypets hooks install all       # install Claude Code and Cursor lifecycle hooks
diypets export-gif pet.xml      # export a transparent looping GIF
diypets doctor                  # print config path, logs, herd state and build info
diypets --version               # print version, git commit and target triple
diypets-settings                # open herd and behavior settings
diypets-creator                 # open the 2D/SVG pet studio
```

Launch `diypets` first; use `diypets-settings` to select a pet or change its behavior. On Windows, the pet context menu also provides interactions. Tray and window interactions vary by platform.

### Troubleshooting

If a command is not found, open a new terminal and check PATH. If a pet does not appear, run `diypets doctor` and inspect the reported log directory. The settings file can be located beside a complete extracted app/asset tree, or in the user data directory:

| Platform | Default user data directory |
| :--- | :--- |
| Windows | `%APPDATA%\diypets` |
| macOS | `~/Library/Application Support/diypets` |
| Linux | `$XDG_DATA_HOME/diypets` or `~/.local/share/diypets` |

Use the paths printed by `diypets doctor` rather than assuming settings and logs share a directory. When [reporting a bug](https://github.com/smresponsibilities/diypets/issues/new), include the version, OS, display server (Linux), reproduction steps and relevant log excerpts. Remove any personal paths or other sensitive information before sharing logs.

## What's included

| Component | Details |
| :--- | :--- |
| Runner (`diypets`) | Desktop mascot rendering, motion, and multi-pet herds (up to 8). Win32 uses `UpdateLayeredWindow`; rendering, window-ledge walking, squash-and-stretch and fullscreen auto-hide behavior varies by OS. Native Wayland global desktop positioning is not guaranteed. |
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

Dual-licensed under MIT or Apache-2.0.

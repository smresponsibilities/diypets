"""Smoke-test actual packaged binaries on a Windows CI host.

This does not establish pristine-machine compatibility or GUI rendering.
"""
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

EXPECTED = {"launch_app", "say", "react_pet", "create_pet_from_svg",
            "spawn_pet", "drop_ball", "set_follow_cursor", "list_herd"}


def main():
    archive = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="diypets-smoke-") as folder:
        root = Path(folder)
        app = root / "installed with spaces"
        work = root / "unrelated working directory"
        work.mkdir()
        # The archive must have passed audit_windows_package.py first.
        with zipfile.ZipFile(archive) as z:
            z.extractall(app)
        env = dict(os.environ)
        for name in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME"):
            path = root / name
            path.mkdir()
            env[name] = str(path)
        def run(binary, *args, input=None):
            cmd = [str(app / (binary + ".exe")), *map(str, args)]
            result = subprocess.run(cmd, input=input, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                    env=env, cwd=work, timeout=60, check=False)
            if result.returncode:
                raise RuntimeError(f"{cmd}: exit {result.returncode & 0xffffffff:#x}; {result.stderr}")
            return result.stdout
        run("diypets", "--check-builtins")
        run("diypets-settings", "--check-builtins")
        svg = work / "robin.svg"
        svg.write_text('<svg viewBox="0 0 128 128"><g id="body"><ellipse cx="64" cy="64" rx="22" ry="15" fill="#e25848"/></g><g id="wing"><ellipse cx="70" cy="64" rx="12" ry="7" fill="#a83428"/></g></svg>', encoding="utf-8")
        output = work / "robin_pack"
        run("diypets-creator", "--from-svg", svg, "--name", "Robin", "--archetype", "bird",
            "--author", "CI", "--out", output)
        if not all((output / x).is_file() and (output / x).stat().st_size for x in ("deskpet.xml", "icon.png")):
            raise RuntimeError("Creator did not produce the expected assets")
        requests = [
            {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"package-smoke","version":"1"}}},
            {"jsonrpc":"2.0","method":"notifications/initialized"},
            {"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}},
            {"jsonrpc":"2.0","id":3,"method":"ping"}
        ]
        stdout = run("diypets", "mcp", input="".join(json.dumps(q)+"\n" for q in requests))
        responses = [json.loads(line) for line in stdout.splitlines()]
        if [r.get("id") for r in responses] != [1,2,3]:
            raise RuntimeError(f"Unexpected JSON-RPC responses: {responses}")
        if responses[0]["result"]["serverInfo"]["name"] != "diypets":
            raise RuntimeError("Incorrect MCP server name")
        tools = responses[1]["result"]["tools"]
        if len(tools) != len(EXPECTED) or {x["name"] for x in tools} != EXPECTED:
            raise RuntimeError("Incorrect MCP tool inventory")
        if responses[2]["result"] != {}:
            raise RuntimeError("Unexpected MCP ping response")
        print("All three extracted executables passed headless checks; MCP returned eight tools.")


if __name__ == "__main__":
    main()

"""Command-line agents and TUIs installed with mise, as entries that open in
a terminal (like Omarchy's own TUI launchers).

Omarchy writes small wrappers into ~/.local/bin for every agent it offers
(`mise use -g "<tool>"` then `exec mise x "<tool>" -- "<bin>"`), installed or
not: a wrapper installs its tool on first run. So an entry is listed only
when mise has really installed the tool (~/.local/share/mise/installs/<dir>),
and dated by when that folder was created, so only a fresh install counts as
new. Agents mise installed without a wrapper (codex) are found by name.

Since Omarchy 4.6 the agents also come as system packages (/usr/bin/claude,
/usr/bin/agy, /usr/bin/codex, …) and the mise copies are removed. Those are
found by name in the system bin folders, dated by the binary, and started by
their bare command name so the session PATH picks Omarchy's account wrapper.
Omarchy's ~/.local/bin wrappers are never taken for an installed tool: they
install the tool on first run."""
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from i18n import _

BIN_DIR = Path.home() / ".local/bin"
MISE_DIR = Path.home() / ".local/share/mise"
SYSTEM_BIN_DIRS = (Path("/usr/local/bin"), Path("/usr/bin"))
MAX_WRAPPER_BYTES = 4096
MAX_WRAPPERS = 400
_EXEC_RE = re.compile(r'^exec mise x "([^"\n]{1,512})" -- "([A-Za-z0-9._-]{1,64})" "\$@"$', re.MULTILINE)

# Display names; anything else shows its command name.
NAMES = {
    "claude": "Claude Code", "codex": "Codex", "copilot": "GitHub Copilot CLI",
    "cursor-agent": "Cursor Agent", "opencode": "OpenCode", "crush": "Crush", "grok": "Grok",
    "omp": "Oh My Pi", "muse": "Muse", "gemini": "Gemini CLI", "pi": "pi", "amp": "Amp",
    "goose": "Goose", "aider": "Aider", "qwen": "Qwen Code", "openclaw": "OpenClaw",
    "ghui": "ghui", "hunk": "hunk", "agy": "Antigravity CLI",
}
# Agents mise may install without an Omarchy wrapper; found by their shim.
KNOWN_AGENTS = ("codex", "claude", "copilot", "cursor-agent", "opencode", "gemini", "crush",
                "amp", "goose", "aider", "qwen", "openclaw", "pi", "agy", "grok")
# Wrapped by Omarchy too, but plain commands, not something to open in a window.
NOT_APPS = {"gh", "node", "npm", "npx", "bun", "deno", "python", "python3", "uv", "go", "cargo", "mise"}


def install_dir_candidates(spec):
    """mise's folder names for a tool spec: "opencode", "npm:@a/b" -> "npm-a-b"."""
    base = spec.split("[", 1)[0]
    plain = re.sub(r"[:/@]+", "-", base).strip("-")
    names = [plain, base.rsplit("/", 1)[-1].split(":", 1)[-1].lstrip("@")]
    # Only plain folder names inside mise's installs: never "..", ".", or a path.
    return [n for n in names if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}", n) and ".." not in n]


def wrapper_tools(bin_dir=BIN_DIR):
    """{command: tool spec} from Omarchy's mise wrappers."""
    tools = {}
    try:
        paths = sorted(p for p in bin_dir.iterdir() if p.is_file())[:MAX_WRAPPERS]
    except OSError:
        return tools
    for path in paths:
        head = _read_small_file(path, MAX_WRAPPER_BYTES)
        if head is None:
            continue
        match = _EXEC_RE.search(head.decode("utf-8", errors="ignore"))
        if match and match.group(2) == path.name:
            tools[path.name] = match.group(1)
    return tools


def _read_small_file(path, limit):
    """A regular file's bytes when it holds at most `limit` of them, else None: opened once, without
    following a link or waiting on a FIFO, checked on the open handle."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        data = os.read(fd, limit + 1)
        return data if len(data) <= limit else None
    except OSError:
        return None
    finally:
        os.close(fd)


def birth_time(path):
    """When path was created (seconds), or its change time when the file
    system does not tell."""
    try:
        out = subprocess.run(["stat", "-c", "%W", "--", str(path)], capture_output=True, text=True,
                             timeout=2, check=True).stdout.strip()
        born = int(out)
        if born > 0:
            return born
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        return int(path.stat().st_ctime)
    except OSError:
        return None


def icon_for(command):
    """A theme icon named like the command (one the user added), else a terminal."""
    for root in (Path.home() / ".local/share/icons/hicolor", Path("/usr/share/icons/hicolor")):
        if any(root.glob(f"*/apps/{command}.*")):
            return command
    if any(Path("/usr/share/pixmaps").glob(f"{command}.*")):
        return command
    return "utilities-terminal"


_COMMAND_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def system_binary(command, system_dirs=SYSTEM_BIN_DIRS):
    """The packaged executable for a known agent in a system bin folder, or None."""
    if command not in KNOWN_AGENTS or not _COMMAND_RE.fullmatch(command or ""):
        return None
    for folder in system_dirs:
        path = folder / command
        try:
            if path.is_file() and os.access(path, os.X_OK):
                return path
        except OSError:
            continue
    return None


def cli_entries(known_commands, bin_dir=BIN_DIR, mise_dir=MISE_DIR, system_dirs=SYSTEM_BIN_DIRS):
    """Entries for installed CLI tools that no .desktop file opens already.
    known_commands: command names other entries launch (claude for foot -e …/claude)."""
    installs = mise_dir / "installs"
    tools = dict(wrapper_tools(bin_dir))
    for name in KNOWN_AGENTS:
        if name not in tools and (mise_dir / "shims" / name).exists():
            tools[name] = name
    launcher = shutil.which("omarchy-launch-tui")
    entries = []
    for command in sorted(set(tools) | set(KNOWN_AGENTS)):
        if command in known_commands or command in NOT_APPS:
            continue
        spec = tools.get(command)
        folder = None
        if spec is not None:
            folder = next((installs / c for c in install_dir_candidates(spec) if c and (installs / c).is_dir()), None)
        if folder is not None:
            target = bin_dir / command if (bin_dir / command).exists() else mise_dir / "shims" / command
        else:
            # Only the known agents, so a non-agent wrapper behaves as before 2.6.6.
            folder = system_binary(command, system_dirs) if command in KNOWN_AGENTS else None
            if folder is None:
                continue  # Offered by Omarchy, not installed.
            target = command  # Resolved by the session PATH (Omarchy's account wrappers).
        app_id = f"org.omarchy.{command}"
        argv = ([launcher, f"--app-id={app_id}", str(target)] if launcher
                else ["xdg-terminal-exec", f"--app-id={app_id}", "-e", str(target)])
        entries.append({
            "name": NAMES.get(command, command),
            "exec": " ".join(argv),
            "argv": argv,
            "icon": icon_for(command),
            "desktop_path": "",
            "actions": [],
            "description": _("Command-line tool, opens in a terminal"),
            "categories": ["Development"],
            "desktop_id": f"cli:{command}",
            "startup_class": app_id,
            "cli_command": command,
            "installed_at": birth_time(folder),
        })
    return entries

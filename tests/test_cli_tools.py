"""CLI agents from Omarchy's mise wrappers: listed only when installed, dated by the install."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import i18n  # noqa: E402
i18n._lang = "en"
import cli_tools  # noqa: E402

WRAPPER = '#!/bin/bash\nexport MISE_MINIMUM_RELEASE_AGE=0\nmise use -g --quiet "{spec}" || exit 1\nexec mise x "{spec}" -- "{bin}" "$@"\n'


class CliToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.bin, self.mise = root / "bin", root / "mise"
        (self.mise / "installs").mkdir(parents=True)
        (self.mise / "shims").mkdir()
        self.bin.mkdir()
        self.system = root / "usr-bin"
        self.system.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def wrapper(self, name, spec):
        (self.bin / name).write_text(WRAPPER.format(spec=spec, bin=name))

    def ids(self, known=()):
        return {e["desktop_id"]: e for e in cli_tools.cli_entries(set(known), self.bin, self.mise, (self.system,))}

    def packaged(self, name, executable=True):
        path = self.system / name
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755 if executable else 0o644)

    def test_only_installed_tools_are_listed(self):
        self.wrapper("crush", "crush")
        self.wrapper("cursor-agent", "cursor-agent")
        (self.mise / "installs" / "cursor-agent").mkdir()
        entries = self.ids()
        self.assertEqual(set(entries), {"cli:cursor-agent"})
        entry = entries["cli:cursor-agent"]
        self.assertEqual(entry["name"], "Cursor Agent")
        self.assertEqual(entry["startup_class"], "org.omarchy.cursor-agent")
        self.assertIn(str(self.bin / "cursor-agent"), entry["argv"])
        self.assertTrue(entry["installed_at"])

    def test_prefixed_specs_and_agents_without_wrapper(self):
        self.wrapper("ghui", "npm:@kitlangton/ghui")
        (self.mise / "installs" / "npm-kitlangton-ghui").mkdir()
        (self.mise / "installs" / "codex").mkdir()
        (self.mise / "shims" / "codex").write_text("")
        self.assertEqual(set(self.ids()), {"cli:ghui", "cli:codex"})

    def test_skips_tools_other_entries_open_and_plain_commands(self):
        for name in ("claude", "gh"):
            self.wrapper(name, name)
            (self.mise / "installs" / name).mkdir()
        self.assertEqual(self.ids(known={"claude"}), {})

    def test_foreign_or_large_files_are_ignored(self):
        (self.bin / "evil").write_text('exec mise x "x" -- "other" "$@"\n')   # name mismatch
        (self.bin / "big").write_text("#" * 5000 + WRAPPER.format(spec="big", bin="big"))
        (self.mise / "installs" / "x").mkdir()
        (self.mise / "installs" / "big").mkdir()
        self.assertEqual(self.ids(), {})

    def test_system_packaged_agents_are_listed_by_bare_command(self):
        # Omarchy 4.6: agents come as packages, the mise copies are gone, but
        # Omarchy's first-run wrapper may still sit in ~/.local/bin.
        self.wrapper("claude", "claude")
        self.packaged("claude")
        self.packaged("agy")
        self.packaged("codex", executable=False)
        entries = self.ids()
        self.assertEqual(set(entries), {"cli:claude", "cli:agy"})
        self.assertEqual(entries["cli:agy"]["name"], "Antigravity CLI")
        self.assertEqual(entries["cli:claude"]["argv"][-1], "claude")
        self.assertTrue(entries["cli:agy"]["installed_at"])

    def test_omarchy_4_5_mise_agents_unchanged(self):
        # Omarchy 4.5: agents only through mise (wrapper or bare shim), no packages.
        self.wrapper("claude", "claude")
        (self.mise / "installs" / "claude").mkdir()
        self.wrapper("agy", "antigravity-cli")
        (self.mise / "installs" / "antigravity-cli").mkdir()
        (self.mise / "installs" / "codex").mkdir()
        (self.mise / "shims" / "codex").write_text("")
        entries = self.ids()
        self.assertEqual(set(entries), {"cli:claude", "cli:agy", "cli:codex"})
        self.assertEqual(entries["cli:claude"]["argv"][-1], str(self.bin / "claude"))
        self.assertEqual(entries["cli:agy"]["argv"][-1], str(self.bin / "agy"))
        self.assertEqual(entries["cli:codex"]["argv"][-1], str(self.mise / "shims" / "codex"))

    def test_wrapper_without_install_or_package_is_not_listed(self):
        self.wrapper("claude", "claude")
        self.packaged("not-an-agent")
        self.assertEqual(self.ids(), {})

    def test_non_agent_wrapper_is_not_taken_from_system_packages(self):
        # Before 2.6.6 an uninstalled non-agent wrapper was skipped; it still is.
        self.wrapper("ghui", "npm:@kitlangton/ghui")
        self.packaged("ghui")
        self.packaged("-agy")
        self.assertEqual(self.ids(), {})
        self.assertIsNone(cli_tools.system_binary("ghui", (self.system,)))

    def test_mise_install_wins_over_package(self):
        self.wrapper("opencode", "opencode")
        (self.mise / "installs" / "opencode").mkdir()
        self.packaged("opencode")
        self.assertEqual(self.ids()["cli:opencode"]["argv"][-1], str(self.bin / "opencode"))

    def test_packaged_agent_known_from_desktop_entry_is_skipped(self):
        self.packaged("codex")
        self.assertEqual(self.ids(known={"codex"}), {})


if __name__ == "__main__":
    unittest.main()

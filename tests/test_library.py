import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CheckedInLibraryTest(unittest.TestCase):
    def assert_skill_entry(self, file, plugin, entry, name):
        library = plugin / "upstream" / entry["source"]
        original = library / entry["path"]
        instructions = re.split(r"\n---(?:\n|\Z)", original.read_text(), maxsplit=1)[1].lstrip("\n")
        header, body = re.split(r"\n---\n", file.read_text(), maxsplit=1)
        self.assertIn(f"name: {name}", header.splitlines())
        self.assertTrue(body.endswith(instructions), f"Missing upstream instructions in {file}")
        context = body.removesuffix(instructions)
        self.assertEqual({(file.parent.resolve() / link).resolve(strict=True)
                          for link in re.findall(r'\]\(([^)]+)\)', context)},
                         {path.resolve() for path in (original.parent, library, plugin / "docs/harnesses.md")})

    def test_native_packages_use_short_names_and_resolve_workflows(self):
        examples = {
            "cc": "frontend-design",
            "google": "gemini-api",
            "mattpocock": "code-review",
            "mongodb": "query-optimizer",
            "postgres": "pg-graph",
            "pstack": "how",
            "tstack": "full-stop",
        }
        for name, short_name in examples.items():
            with self.subTest(plugin=name):
                plugin = ROOT / "plugins" / name
                manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_text())
                native = {path.parent.name: path for path in (plugin / manifest["skills"]).glob("*/SKILL.md")}
                catalog = json.loads((plugin / "catalog.json").read_text())
                self.assertEqual(set(native), {entry["native_name"] for entry in catalog})
                self.assertFalse((plugin / "standalone-skills").exists())
                self.assertIn(short_name, native)
                for entry in catalog:
                    skill_name = entry["native_name"]
                    self.assert_skill_entry(native[skill_name], plugin, entry, skill_name)

    def test_real_library_can_move_and_install_in_every_provider_directory(self):
        registry = ROOT / ".cache/installations.json"
        previous_registry = registry.read_bytes() if registry.exists() else None
        with tempfile.TemporaryDirectory(prefix="skills-library-test-") as temporary:
            base = Path(temporary)
            checkout = base / "relocated checkout"

            def ignore(directory, names):
                return {".git", ".cache", "__pycache__", "node_modules", "dist"} & set(names) if Path(directory) == ROOT else set()

            shutil.copytree(ROOT, checkout, symlinks=True, ignore=ignore)
            home = base / "user home"
            for args in [("check",), ("install", "--agent", "all", "--global", "--home", str(home))]:
                result = subprocess.run([sys.executable, str(checkout / "scripts/skills.py"), *args],
                                        cwd=checkout, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((checkout / "skills").exists())
            skills = {}
            for file in (checkout / "plugins").glob("*/catalog.json"):
                for entry in json.loads(file.read_text()):
                    skills[entry["name"]] = file.parent, entry
            targets = [".agents/skills", ".claude/skills", ".pi/agent/skills", ".gemini/config/skills",
                       ".gemini/antigravity-cli/skills", ".config/opencode/skills", ".cursor/skills",
                       ".dsh/skills"]
            for relative in targets:
                directory = home / relative
                self.assertEqual({path.name for path in directory.iterdir()}, set(skills))
                for name, (plugin, entry) in skills.items():
                    installed = directory / name
                    folder = checkout / ".cache/skill-files" / plugin.name / name
                    self.assertEqual(installed.resolve(), folder.resolve())
                    self.assert_skill_entry(installed / "SKILL.md", plugin, entry, name)
            self.assertEqual(registry.read_bytes() if registry.exists() else None, previous_registry)


if __name__ == "__main__":
    unittest.main()

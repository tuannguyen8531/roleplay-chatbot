"""Prevent reintroduction of obsolete imports and model-layer coupling."""

import ast
import unittest

from src.paths import PROJECT_ROOT


class ArchitectureTests(unittest.TestCase):
    def test_imports_respect_new_package_and_layer_ownership(self):
        for path in (PROJECT_ROOT / "src").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                imports = []
                if isinstance(node, ast.ImportFrom):
                    imports = [node.module or ""]
                elif isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                for name in imports:
                    self.assertFalse(name == "app" or name.startswith("app."), f"{path}: {name}")
                    if "models" in path.relative_to(PROJECT_ROOT / "src").parts:
                        self.assertFalse(
                            name.startswith(("src.services", "src.application", "src.api", "src.cli", "src.graph")),
                            f"{path}: {name}",
                        )

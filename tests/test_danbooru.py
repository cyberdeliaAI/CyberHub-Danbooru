"""Danbooru routes, status and resource serving. Run: python3 -m unittest discover -s tests."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class StubModule:
    """Minimal stand-in for core.Module: settings come from a plain dict."""
    def __init__(self, hub):
        self.hub = hub

    def setting(self, key, default=None):
        value = self.hub.settings_values.get(key)
        if value is not None:
            return value
        schema = getattr(self, "settings_schema", {}).get(key, {})
        return schema.get("default", default)


core = types.ModuleType("core")
core.Module = StubModule
server = types.ModuleType("core.server")
server.build_shell = lambda registry, settings, active_key, page_title, body_html, **_: (
    f"<html data-key='{active_key}' data-title='{page_title}'>{body_html}</html>")
spec = importlib.util.spec_from_file_location("danbooru_test", ROOT / "modules/danbooru/__init__.py")
danbooru = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"core": core, "core.server": server}):
    spec.loader.exec_module(danbooru)


class Hub:
    def __init__(self, resources, settings=None):
        self.resources = resources
        self.settings_values = settings or {}
        self.registry = None
        self.settings = None

    def resource_path(self, *parts):
        return os.path.join(self.resources, *parts)


class Handler:
    def __init__(self):
        self.status, self.json, self.html, self.served = None, None, None, None

    def respond_json(self, obj, status=200):
        self.status, self.json = status, obj

    def respond_html(self, html, status=200):
        self.status, self.html = status, html

    def serve_file(self, path, immutable=False):
        self.status, self.served = 200, path


class DanbooruRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.res = Path(self.tmp.name) / "resources"
        (self.res / "danbooru").mkdir(parents=True)
        (self.res / "guides").mkdir()
        (self.res / "danbooru" / "tags.csv").write_text("1girl,0,10,\n", encoding="utf-8")
        (self.res / "danbooru" / "tags.json").write_text('["1girl"]', encoding="utf-8")
        (self.res / "danbooru" / "What_is_Danbooru.md").write_text("# What is Danbooru?\n", encoding="utf-8")
        (self.res / "guides" / "Pony_Prompting_Master_Guide.pdf").write_bytes(b"%PDF-1.4\n")
        self.module = danbooru.DanbooruModule(Hub(str(self.res)))

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, route, qs=None):
        handler = Handler()
        self.module.routes_get()[route](handler, qs or {})
        return handler

    def prefix(self, prefix, rest):
        handler = Handler()
        self.module.prefix_routes()[prefix](handler, rest)
        return handler

    def test_identity_routes_and_settings_keys_are_preserved(self):
        self.assertEqual(danbooru.DanbooruModule.name, "Danbooru")
        self.assertEqual(set(self.module.routes_get()), {
            "/danbooru", "/api/danbooru/status", "/api/danbooru/guide", "/api/danbooru/what-is-danbooru"})
        self.assertEqual(set(self.module.prefix_routes()), {"/danbooru/assets/", "/danbooru/guides/"})
        self.assertEqual(list(self.module.settings_schema), ["csv_file", "model_file", "tags_file"])

    def test_manifest_and_class_versions_match(self):
        manifest = json.loads((ROOT / "module.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "danbooru")
        self.assertEqual(manifest["version"], danbooru.DanbooruModule.version)

    def test_status_reports_defaults_and_guides(self):
        data = self.get("/api/danbooru/status").json
        self.assertTrue(data["csv_ready"])
        self.assertEqual(data["csv_source"], "default")
        self.assertFalse(data["model_ready"])
        self.assertFalse(data["auto_tag_ready"])
        self.assertEqual(data["tags_name"], "tags.json")
        self.assertEqual([(g["id"], g["ready"]) for g in data["guides"]],
                         [("illustrious-noobai", False), ("pony", True)])

    def test_override_wins_for_status_assets_and_settings_diagnostics(self):
        other = Path(self.tmp.name) / "custom.csv"
        other.write_text("solo,0,5,\n", encoding="utf-8")
        self.module.hub.settings_values["csv_file"] = str(other)
        # Settings diagnostics calls _resource(key) and expects (path, source).
        self.assertEqual(self.module._resource("csv_file"), (str(other), "override"))
        self.assertEqual(self.get("/api/danbooru/status").json["csv_source"], "override")
        self.assertEqual(self.prefix("/danbooru/assets/", "csv").served, str(other))

    def test_assets_allow_only_known_names(self):
        self.assertEqual(self.prefix("/danbooru/assets/", "CSV").served, str(self.res / "danbooru" / "tags.csv"))
        self.assertEqual(self.prefix("/danbooru/assets/", "../settings.json").status, 404)
        missing = self.prefix("/danbooru/assets/", "model")
        self.assertEqual(missing.status, 404)
        self.assertIn("resources/danbooru/model_fp16.onnx", missing.json["error"])

    def test_guides_serve_only_listed_pdfs(self):
        self.assertEqual(self.prefix("/danbooru/guides/", "pony").served,
                         str(self.res / "guides" / "Pony_Prompting_Master_Guide.pdf"))
        self.assertEqual(self.prefix("/danbooru/guides/", "Pony.pdf").status, 200)
        self.assertEqual(self.prefix("/danbooru/guides/", "illustrious-noobai").status, 404)
        for bad in ("../danbooru/tags.csv", "Pony_Prompting_Master_Guide.pdf", "", "pony/../../x"):
            handler = self.prefix("/danbooru/guides/", bad)
            self.assertEqual(handler.status, 404, bad)
            self.assertIsNone(handler.served)

    def test_what_is_danbooru_and_page(self):
        self.assertEqual(self.get("/api/danbooru/what-is-danbooru").json["markdown"], "# What is Danbooru?\n")
        self.assertEqual(self.get("/api/danbooru/guide").json["name"], "What_is_Danbooru.md")
        page = self.get("/danbooru").html
        self.assertIn("data-key='danbooru'", page)
        self.assertEqual(page.count("<script>"), 2)
        for storage_key in ("dbt_vanilla_pools", "dbt_vanilla_favs", "dbt_vanilla_hist", "danbooru-settings.json"):
            self.assertIn(storage_key, page)


if __name__ == "__main__":
    unittest.main()

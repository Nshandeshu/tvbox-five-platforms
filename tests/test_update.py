import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "update", Path(__file__).resolve().parents[1] / "scripts" / "update.py"
)
update = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(update)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.selection = {
            "upstream": "https://raw.githubusercontent.com/owner/repo/main/js.json",
            "site_keys": ["b", "a"],
        }
        self.upstream = {
            "sites": [
                {"key": "a", "name": "A", "type": 3, "api": "./js/a.js"},
                {"key": "b", "name": "B", "type": 3, "api": "./js/b.js"},
                {"key": "other", "name": "Other", "type": 3, "api": "./other.js"},
            ],
            "spider": "./jar/main.jar;md5;1234",
            "flags": ["qq", "youku"],
            "parses": [{"name": "Do not copy", "url": "https://example.com/?token=private"}],
            "lives": [{"name": "Do not copy"}],
            "wallpaper": "https://example.com/image.jpg",
        }

    def test_selection_order_and_exact_allowlist(self):
        result = update.build_config(self.upstream, self.selection)
        self.assertEqual([s["key"] for s in result["sites"]], ["b", "a"])
        self.assertEqual(set(result), {"sites", "spider", "flags", "parses"})
        self.assertEqual(result["parses"], [])

    def test_relative_api_and_jar_md5(self):
        result = update.build_config(self.upstream, self.selection)
        self.assertEqual(result["sites"][0]["api"],
                         "https://raw.githubusercontent.com/owner/repo/main/js/b.js")
        self.assertTrue(result["spider"].endswith("/main/jar/main.jar;md5;1234"))

    def test_nested_and_string_ext(self):
        base = self.selection["upstream"]
        result = update.absolute_refs({"ext": {"json": "./sub/a.json"}}, base)
        self.assertEqual(result["ext"]["json"], base.rsplit("/", 1)[0] + "/sub/a.json")
        result = update.absolute_refs({"ext": '{"json":"./sub/a.json"}'}, base)
        self.assertIn("https://raw.githubusercontent.com/", result["ext"])

    def test_root_and_protocol_relative_urls(self):
        result = update.absolute_refs({"api": "/a.js", "jar": "//cdn.example.com/a.jar"},
                                      self.selection["upstream"])
        self.assertEqual(result["api"], "https://raw.githubusercontent.com/a.js")
        self.assertEqual(result["jar"], "https://cdn.example.com/a.jar")

    def test_preserve_opaque_parameters(self):
        data = {"api": "csp_Bili", "ext": "opaque-data", "name": "./not-a-url"}
        self.assertEqual(update.absolute_refs(data, self.selection["upstream"]), data)

    def test_missing_selected_site_is_error(self):
        self.selection["site_keys"].append("missing")
        with self.assertRaisesRegex(ValueError, "disappeared"):
            update.build_config(self.upstream, self.selection)

    def test_duplicate_selected_key_is_error(self):
        self.upstream["sites"].append(copy.deepcopy(self.upstream["sites"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            update.build_config(self.upstream, self.selection)

    def test_invalid_selection_is_error(self):
        for keys in ([], ["a", "a"], [None], "a"):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                update.validate_selection({**self.selection, "site_keys": keys})

    def test_malformed_upstream_is_error(self):
        for value in ([], {}, {"sites": None}, {"sites": []}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                update.build_config(value, self.selection)

    def test_selected_site_requires_api(self):
        del self.upstream["sites"][0]["api"]
        with self.assertRaisesRegex(ValueError, "API"):
            update.build_config(self.upstream, self.selection)

    def test_reject_credentials_in_selected_content(self):
        for value in ({"cookie": "private"}, {"token": "private"},
                      {"url": "https://user:pass@example.com/a"},
                      {"url": "https://example.com/a?api_key=private"},
                      '{"url":"https://example.com/?token=private"}'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                update.assert_public(value)

    def test_reject_insecure_upstream(self):
        for url in ("http://example.com/a", "file:///a", "https://user:pass@example.com/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                update.validate_selection({**self.selection, "upstream": url})

    def test_input_not_mutated(self):
        before = copy.deepcopy(self.upstream)
        update.build_config(self.upstream, self.selection)
        self.assertEqual(self.upstream, before)

    def test_upstream_path_change_is_followed(self):
        self.upstream["sites"][0]["api"] = "./new-location/a.js"
        result = update.build_config(self.upstream, self.selection)
        self.assertTrue(result["sites"][1]["api"].endswith("/main/new-location/a.js"))

    def test_main_failure_keeps_existing_subscription(self):
        for failure in (OSError("offline"), ValueError("invalid JSON")):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "output.json"
                selection = Path(directory) / "selection.json"
                output.write_text("previous subscription", encoding="utf-8")
                selection.write_text(json.dumps(self.selection), encoding="utf-8")
                argv = ["update.py", "--selection", str(selection), "--output", str(output)]
                with patch.object(update.sys, "argv", argv):
                    with patch.object(update, "fetch_json", side_effect=failure):
                        with self.assertRaises(type(failure)):
                            update.main()
                self.assertEqual(output.read_text(), "previous subscription")

    def test_main_missing_site_keeps_existing_subscription(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.json"
            selection = Path(directory) / "selection.json"
            output.write_text("previous subscription", encoding="utf-8")
            selection.write_text(json.dumps(self.selection), encoding="utf-8")
            argv = ["update.py", "--selection", str(selection), "--output", str(output)]
            with patch.object(update.sys, "argv", argv):
                with patch.object(update, "fetch_json", return_value={"sites": []}):
                    with self.assertRaises(ValueError):
                        update.main()
            self.assertEqual(output.read_text(), "previous subscription")

    def test_no_change_does_not_rewrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "config.json"
            result = update.build_config(self.upstream, self.selection)
            self.assertTrue(update.save_config(result, output))
            before = output.stat().st_mtime_ns
            self.assertFalse(update.save_config(result, output))
            self.assertEqual(output.stat().st_mtime_ns, before)

    def test_atomic_failure_preserves_previous_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "config.json"
            output.write_text("old", encoding="utf-8")
            with patch.object(update.os, "replace", side_effect=OSError("simulated")):
                with self.assertRaises(OSError):
                    update.save_config({"sites": []}, output)
            self.assertEqual(output.read_text(), "old")
            self.assertEqual(list(Path(directory).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()

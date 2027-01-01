#!/usr/bin/env python3
"""Build a small TVBox subscription without executing upstream scripts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import parse_qsl, urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 5 * 1024 * 1024
URL_FIELDS = {"api", "ext", "jar", "spider", "url", "json", "server", "address"}
SECRET_FIELD = re.compile(
    r"(?:^|[_-])(?:cookie|token|password|passwd|secret|api[_-]?key|authorization)(?:$|[_-])",
    re.I,
)


def assert_public(value):
    """Fail closed on credential fields and credential-bearing HTTP URLs."""
    if isinstance(value, dict):
        for key, child in value.items():
            if SECRET_FIELD.search(str(key)) and child not in (None, "", [], {}):
                raise ValueError("Refusing to publish a nonempty credential field")
            assert_public(child)
    elif isinstance(value, list):
        for child in value:
            assert_public(child)
    elif isinstance(value, str):
        # Also inspect URLs embedded in an ext JSON string, not only plain URLs.
        for match in re.finditer(r'https?://[^\s\"\'<>]+', value):
            url = urlsplit(match.group())
            if url.username is not None or url.password is not None:
                raise ValueError("Refusing to publish a URL with user credentials")
            for key, _ in parse_qsl(url.query, keep_blank_values=True):
                if SECRET_FIELD.search(key):
                    raise ValueError("Refusing to publish a URL with credential parameters")


def absolute_refs(value, base, field=""):
    if isinstance(value, dict):
        return {k: absolute_refs(v, base, k) for k, v in value.items()}
    if isinstance(value, list):
        return [absolute_refs(v, base, field) for v in value]
    if isinstance(value, str) and field in URL_FIELDS:
        # Do not rewrite csp_*, JavaScript snippets, or opaque ext parameters.
        if value.startswith(("./", "../", "/")):
            return urljoin(base, value)
        if field == "ext" and value.lstrip().startswith(("{", "[")):
            try:
                nested = json.loads(value)
            except json.JSONDecodeError:
                return value
            return json.dumps(absolute_refs(nested, base), ensure_ascii=False)
    return value


def validate_selection(selection):
    url = selection.get("upstream", "")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.fragment:
        raise ValueError("upstream must be an HTTPS URL without a fragment")
    assert_public(url)
    keys = selection.get("site_keys")
    if (not isinstance(keys, list) or not keys
            or any(not isinstance(k, str) or not k.strip() for k in keys)
            or len(keys) != len(set(keys))):
        raise ValueError("site_keys must be a nonempty list of unique strings")
    return url, keys


def build_config(upstream, selection):
    url, keys = validate_selection(selection)
    if not isinstance(upstream, dict) or not isinstance(upstream.get("sites"), list):
        raise ValueError("Upstream is not a TVBox sites configuration")
    selected = {}
    for site in upstream["sites"]:
        if not isinstance(site, dict) or site.get("key") not in keys:
            continue
        key = site["key"]
        if key in selected:
            raise ValueError("Upstream contains duplicate selected keys")
        if not isinstance(site.get("name"), str) or not site["name"].strip():
            raise ValueError("Selected site has no name: " + key)
        if not isinstance(site.get("api"), str) or not site["api"].strip():
            raise ValueError("Selected site has no API: " + key)
        if site.get("type") not in (0, 1, 2, 3, 4):
            raise ValueError("Selected site has an unsupported type: " + key)
        selected[key] = site
    missing = [key for key in keys if key not in selected]
    if missing:
        raise ValueError("Selected sites disappeared; keeping old output: " + ", ".join(missing))

    # Explicit allowlist: never copy unrelated sites, lives, wallpaper, or parsers.
    config = {"sites": [selected[key] for key in keys], "parses": []}
    for field in ("spider", "flags"):
        if field in upstream:
            config[field] = upstream[field]
    if "spider" in config and not isinstance(config["spider"], str):
        raise ValueError("Invalid upstream spider")
    if "flags" in config and (
        not isinstance(config["flags"], list)
        or any(not isinstance(flag, str) for flag in config["flags"])
    ):
        raise ValueError("Invalid upstream flags")
    config = absolute_refs(config, url)
    assert_public(config)
    return config


def fetch_json(url):
    validate_selection({"upstream": url, "site_keys": ["validate"]})
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": "tvbox-five-platforms/1.0"})
            with urlopen(request, timeout=30) as response:
                validate_selection({"upstream": response.url, "site_keys": ["validate"]})
                content = response.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                raise ValueError("Upstream config exceeds 5 MiB")
            return json.loads(content.decode("utf-8-sig"))
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def save_config(config, output):
    text = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    data = text.encode("utf-8")
    if output.exists() and output.read_bytes() == data:
        return False
    output.parent.mkdir(parents=True, exist_ok=True)
    # Validate everything first, then replace atomically. Failures leave the old file alone.
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
            name = stream.name
            stream.write(data)
        os.replace(name, output)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, default=ROOT / "selection.json")
    parser.add_argument("--output", type=Path, default=ROOT / "five-platforms.json")
    args = parser.parse_args()
    selection = json.loads(args.selection.read_text(encoding="utf-8"))
    url, _ = validate_selection(selection)
    config = build_config(fetch_json(url), selection)
    changed = save_config(config, args.output)
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    print("Updated" if changed else "Unchanged", args.output.name)
    print("Sites:", len(config["sites"]), "SHA256:", digest)
    for site in config["sites"]:
        print(" -", site["key"], site["name"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print("Update failed; existing output was not replaced:", exc, file=sys.stderr)
        sys.exit(1)

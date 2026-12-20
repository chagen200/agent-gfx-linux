#!/usr/bin/env python3
"""Build the Decky plugin zip and the custom-store manifest together.

Run this before publishing a release so the zip and the manifest hash can
never drift apart:

    python tools/build_decky_zip.py            # zip + manifest, for the version in package.json
    python tools/build_decky_zip.py --check    # verify zip hash == manifest hash, exit 1 on drift

The zip is written deterministically (fixed timestamps, sorted entries). Entries
are STORED (uncompressed) rather than DEFLATED on purpose: zlib's compressed
output is NOT byte-identical across platforms/versions, so a DEFLATED zip built
in CI hashes differently from the same sources built locally and the store
manifest's sha256 drifts (Decky's store verifies that hash on install). STORED
makes the archive a pure function of its inputs, so any machine yields the same
sha256.

Outputs
-------
  decky/AgentGFx-decky.zip      install artifact ("Install from ZIP" / store artifact)
  decky/store/plugins.json      custom-store root: a JSON array of StorePlugin
  decky/store/versions.json     update map: { "<name>": [version, hash, artifact] }
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile

REPO_SLUG = "chagen200/agent-gfx-linux"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(REPO_ROOT, "decky", "AgentGFx")
STORE_DIR = os.path.join(REPO_ROOT, "decky", "store")
ZIP_NAME = "AgentGFx-decky.zip"
ZIP_PATH = os.path.join(REPO_ROOT, "decky", ZIP_NAME)
# Files that make up a plugin install; order is fixed for determinism.
ZIP_FILES = [
    "AgentGFx/main.py",
    "AgentGFx/package.json",
    "AgentGFx/plugin.json",
    "AgentGFx/README.md",
    "AgentGFx/dist/index.js",
]
FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # earliest representable DOS timestamp


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def plugin_meta() -> dict:
    pkg = _read_json(os.path.join(PLUGIN_DIR, "package.json"))
    plug = _read_json(os.path.join(PLUGIN_DIR, "plugin.json"))
    publish = plug.get("publish", {}) or {}
    return {
        "name": plug.get("name", "Agent GFx"),
        "author": plug.get("author", ""),
        "description": publish.get("description") or plug.get("description", ""),
        "version": pkg.get("version", "0.0.0"),
        "tags": publish.get("tags") or pkg.get("keywords") or [],
        "image_url": publish.get("image", ""),
    }


def build_zip() -> str:
    if os.path.exists(ZIP_PATH):
        os.remove(ZIP_PATH)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_STORED) as z:
        for arcname in ZIP_FILES:
            src = os.path.join(REPO_ROOT, "decky", arcname)
            if not os.path.exists(src):
                sys.exit(f"missing required plugin file: {arcname}")
            info = zipfile.ZipInfo(arcname, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_STORED
            # Force UNIX host id in the ZIP central directory: zipfile derives
            # create_system from the running OS (Windows=0/FAT, Linux=3/UNIX),
            # which made the same sources hash differently per platform.
            info.create_system = 3
            info.external_attr = 0o644 << 16
            with open(src, "rb") as fh:
                # Normalise CRLF -> LF so archive bytes never depend on the
                # checkout's core.autocrlf (Windows CRLF vs CI LF changed the
                # sha256 and broke Decky's manifest hash check).
                z.writestr(info, fh.read().replace(b"\r\n", b"\n"))
    return ZIP_PATH


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def artifact_url(version: str) -> str:
    return f"https://github.com/{REPO_SLUG}/releases/download/v{version}/{ZIP_NAME}"


def write_manifest(meta: dict, digest: str) -> None:
    os.makedirs(STORE_DIR, exist_ok=True)
    entry = {
        "id": 1,
        "name": meta["name"],
        "author": meta["author"],
        "description": meta["description"],
        "tags": meta["tags"],
        "image_url": meta["image_url"],
        "visible": True,
        "versions": [
            {"name": meta["version"], "hash": digest, "artifact": artifact_url(meta["version"])}
        ],
    }
    with open(os.path.join(STORE_DIR, "plugins.json"), "w", encoding="utf-8") as fh:
        json.dump([entry], fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(os.path.join(STORE_DIR, "versions.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {meta["name"]: [meta["version"], digest, artifact_url(meta["version"])]},
            fh,
            indent=2,
            ensure_ascii=False,
        )
        fh.write("\n")


def manifest_hash() -> str | None:
    path = os.path.join(STORE_DIR, "plugins.json")
    if not os.path.exists(path):
        return None
    data = _read_json(path)
    try:
        return data[0]["versions"][0]["hash"]
    except (KeyError, IndexError, TypeError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify instead of rebuild")
    args = ap.parse_args()

    meta = plugin_meta()

    if args.check:
        want = manifest_hash()
        if not os.path.exists(ZIP_PATH):
            print("FAIL: zip not built yet")
            return 1
        got = sha256(ZIP_PATH)
        if want == got:
            print(f"OK: {ZIP_NAME} sha256 matches manifest ({got})")
            return 0
        print(f"FAIL: manifest hash {want} != zip hash {got}")
        return 1

    build_zip()
    digest = sha256(ZIP_PATH)
    write_manifest(meta, digest)
    size = os.path.getsize(ZIP_PATH)
    print(f"{ZIP_NAME}: {size} bytes")
    print(f"version:  {meta['version']}")
    print(f"sha256:   {digest}")
    print(f"artifact: {artifact_url(meta['version'])}")
    print("wrote:    decky/store/plugins.json, decky/store/versions.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

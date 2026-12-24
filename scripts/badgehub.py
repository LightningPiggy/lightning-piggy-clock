"""Publish the verified Piggy Clock GitHub release to its BadgeHub project."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import time
from zipfile import ZipFile

SLUG = "com.lightningpiggy.clock"
PROJECT = "/api/v3/projects/" + SLUG
PACKAGE = "Piggy-Clock.mpk"
ICON = "icon_64x64.png"


def version_tuple(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a stable version")
    return tuple(map(int, version.split(".")))


def release(folder, tag):
    path = folder / PACKAGE
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if (folder / "SHA256SUMS").read_text().split() != [digest, PACKAGE]:
        raise ValueError("Release checksum mismatch")
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read(SLUG + "/MANIFEST.JSON"))
        if manifest["fullname"] != SLUG or tag != "v" + manifest["version"]:
            raise ValueError("Package identity or version mismatch")
        version_tuple(manifest["version"])
        icon = archive.read(SLUG + "/" + ICON)
    metadata = {
        "project_type": "app",
        "name": manifest["name"],
        "author": manifest["publisher"],
        "description": manifest["short_description"],
        "long_description": manifest["long_description"]
        + " Blockclock uses public data from mempool.space. Audible alarms require the"
        " Lightning Piggy wallet app’s sound files and a speaker. No wallet connection is needed.",
        "git_url": "https://github.com/LightningPiggy/lightning-piggy-clock",
        "version": manifest["version"],
        "categories": ["Utility"],
        "badges": ["mpos_api_0"],
        "application": [{"type": "micropython", "executable": PACKAGE}],
        "icon_map": {"64x64": ICON},
    }
    return metadata, {PACKAGE: payload, ICON: icon}


def request(method, route, data=None, *, file=None):
    # Only the fixed project endpoint receives credentials. Never follow redirects.
    headers = {"User-Agent": "LightningPiggyClock/BadgeHub"}
    if route:
        headers["badgehub-api-token"] = os.environ["BADGEHUB_API_TOKEN"]
    if file:
        boundary = secrets.token_hex(24)
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        data = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
            + data
            + f"\r\n--{boundary}--\r\n".encode()
        )
    elif data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()

    conn = http.client.HTTPSConnection("badgehub.eu", timeout=30)
    try:
        conn.request(method, PROJECT + route, body=data, headers=headers)
        response = conn.getresponse()
        if response.status == 404 and not route:
            return None  # The first draft has no public version.
        if response.status not in (200, 204):
            raise RuntimeError(f"BadgeHub {method} {route or SLUG} failed (HTTP {response.status})")
        body = response.read()
        return json.loads(body) if body else None
    finally:
        conn.close()


def matches(project, version, digest):
    if project is None:
        return False
    current = project["version"]
    published = current["app_metadata"]["version"]
    if version_tuple(published) > version_tuple(version):
        raise ValueError("Refusing to replace a newer release")
    if published != version:
        return False
    for item in current["files"]:
        if item["full_path"] == PACKAGE and item["sha256"] == digest:
            return True
    raise ValueError("This version already exists with different contents")


def publish(metadata, files):
    version = metadata["version"]
    digest = hashlib.sha256(files[PACKAGE]).hexdigest()
    if matches(request("GET", ""), version, digest):
        print(f"BadgeHub already lists the verified {version} release.")
        return

    # Reuse the same two filenames across releases. Never delete a maintainer's files.
    draft = request("GET", "/draft")["version"]
    extra = {f["full_path"] for f in draft["files"]} - set(files) - {"metadata.json"}
    if extra:
        raise ValueError("Review unexpected files in the BadgeHub draft before publishing")
    for name, data in files.items():
        request("POST", "/draft/files/" + name, data, file=name)
    request("PATCH", "/draft/metadata", metadata)
    draft = request("GET", "/draft")["version"]
    checksums = {f["full_path"]: f["sha256"] for f in draft["files"]}
    if any(checksums.get(k) != hashlib.sha256(v).hexdigest() for k, v in files.items()):
        raise ValueError("BadgeHub draft checksum mismatch")
    if draft["app_metadata"]["version"] != version:
        raise ValueError("BadgeHub draft version mismatch")
    request("PATCH", "/publish")
    for delay in (1, 2, 4, 8, 15, 30):
        time.sleep(delay)
        if matches(request("GET", ""), version, digest):
            print(f"Verified {version} at https://badgehub.eu/page/project/{SLUG}")
            return
    raise RuntimeError("The published MPK could not be verified on BadgeHub")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    metadata, files = release(Path("release"), args.tag)
    print(f"Verified {SLUG} {args.tag} for mpos_api_0")
    if args.dry_run:
        print("Dry run complete. No BadgeHub changes made.")
    elif not os.environ.get("BADGEHUB_API_TOKEN"):
        raise SystemExit("Set the BADGEHUB_API_TOKEN Actions secret and rerun BadgeHub.")
    else:
        publish(metadata, files)

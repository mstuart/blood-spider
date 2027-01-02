#!/usr/bin/env python3
"""Write the Scoop manifest for a local Windows release ZIP to stdout."""

import argparse
import json
from pathlib import Path
import zipfile

from formula import REPOSITORY, digest
from package import VERSION


def manifest(directory):
    archive = directory / f"blood-spider-{VERSION}-windows-x86_64.zip"
    return {
        "version": VERSION,
        "description": "Extract structured data from HTML and check selectors for drift",
        "homepage": REPOSITORY,
        "license": "MIT",
        "architecture": {
            "64bit": {
                "url": f"{REPOSITORY}/releases/download/v{VERSION}/{archive.name}",
                "hash": digest(archive),
            },
        },
        "bin": "spider.exe",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing the Windows x86-64 ZIP")
    args = parser.parse_args()
    try:
        print(json.dumps(manifest(args.directory), indent=4))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.error(str(error))

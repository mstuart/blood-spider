"""Build the local VSIX from an explicit file list, with no npm install."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as xml
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
FILES = ["package.json", "extension.js", "inspector.js", "README.md", "LICENSE"]
PACKAGE = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))


def manifest():
    root = xml.Element(
        "PackageManifest",
        Version="2.0.0",
        xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011",
    )
    metadata = xml.SubElement(root, "Metadata")
    xml.SubElement(
        metadata,
        "Identity",
        Language="en-US",
        Id=PACKAGE["name"],
        Version=PACKAGE["version"],
        Publisher=PACKAGE["publisher"],
    )
    xml.SubElement(metadata, "DisplayName").text = PACKAGE["displayName"]
    xml.SubElement(metadata, "Description").text = PACKAGE["description"]
    xml.SubElement(metadata, "Categories").text = ",".join(PACKAGE["categories"])
    properties = xml.SubElement(metadata, "Properties")
    for key, value in {
        "Engine": PACKAGE["engines"]["vscode"],
        "ExtensionKind": ",".join(PACKAGE["extensionKind"]),
        "ExecutesCode": "true",
    }.items():
        xml.SubElement(
            properties, "Property", Id=f"Microsoft.VisualStudio.Code.{key}", Value=value
        )
    xml.SubElement(metadata, "License").text = "extension/LICENSE"
    install = xml.SubElement(root, "Installation")
    xml.SubElement(install, "InstallationTarget", Id="Microsoft.VisualStudio.Code")
    xml.SubElement(root, "Dependencies")
    assets = xml.SubElement(root, "Assets")
    for kind, path in {
        "Code.Manifest": "package.json",
        "Services.Content.Details": "README.md",
        "Services.Content.License": "LICENSE",
    }.items():
        xml.SubElement(
            assets,
            "Asset",
            Type=f"Microsoft.VisualStudio.{kind}",
            Path=f"extension/{path}",
            Addressable="true",
        )
    return xml.tostring(root, encoding="utf-8", xml_declaration=True)


def content_types():
    root = xml.Element(
        "Types", xmlns="http://schemas.openxmlformats.org/package/2006/content-types"
    )
    for extension, mime in {
        "json": "application/json",
        "js": "text/javascript",
        "md": "text/markdown",
        "vsixmanifest": "text/xml",
    }.items():
        xml.SubElement(root, "Default", Extension=extension, ContentType=mime)
    xml.SubElement(
        root, "Override", PartName="/extension/LICENSE", ContentType="text/plain"
    )
    return xml.tostring(root, encoding="utf-8", xml_declaration=True)


def build(path):
    contents = {
        "extension.vsixmanifest": manifest(),
        "[Content_Types].xml": content_types(),
    }
    for name in FILES:
        contents[f"extension/{name}"] = (ROOT / name).read_bytes()
    if path.suffix != ".vsix":
        raise ValueError("Expected a .vsix output path")
    with ZipFile(path, "w") as archive:
        for name, data in contents.items():
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        default=ROOT / f"blood-spider-{PACKAGE['version']}.vsix",
    )
    options = parser.parse_args()
    build(options.output)
    print(options.output)

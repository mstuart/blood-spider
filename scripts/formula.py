#!/usr/bin/env python3
"""Write the Homebrew formula for one complete native release to stdout."""

import argparse
import hashlib
from pathlib import Path
import tarfile
import zipfile

from package import VERSION

REPOSITORY = "https://github.com/mstuart/blood-spider"


def digest(path):
    """Check the packaged executable without extracting or running anything."""
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            if not archive.getinfo("spider.exe").file_size or archive.testzip():
                raise ValueError(f"Invalid Windows package {path}")
    else:
        with tarfile.open(path, "r:gz") as archive:
            for name in ("spider", "spider-pool"):
                entry = archive.getmember(name)
                if not entry.isfile() or not entry.size or not entry.mode & 0o111:
                    raise ValueError(f"Missing {name} in {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def formula(directory):
    base = f"blood-spider-{VERSION}"
    url = f"{REPOSITORY}/releases/download/v{VERSION}/{base}"
    mac = digest(directory / f"{base}-macos-arm64.tar.gz")
    arm = digest(directory / f"{base}-linux-arm64.tar.gz")
    intel = digest(directory / f"{base}-linux-x86_64.tar.gz")
    windows = digest(directory / f"{base}-windows-x86_64.zip")
    # Windows is a separate download. Record its checksum alongside the
    # native Homebrew targets without offering it as an install candidate.
    return f'''# {base}-windows-x86_64.zip SHA-256 {windows}
class BloodSpider < Formula
  desc "Extract structured data from HTML and check selectors for drift"
  homepage "{REPOSITORY}"
  version "{VERSION}"
  license "MIT"

  depends_on "curl"

  on_macos do
    url "{url}-macos-arm64.tar.gz"
    sha256 "{mac}"
    depends_on arch: :arm64
  end

  on_linux do
    on_arm do
      url "{url}-linux-arm64.tar.gz"
      sha256 "{arm}"
    end

    on_intel do
      url "{url}-linux-x86_64.tar.gz"
      sha256 "{intel}"
    end
  end

  def install
    bin.install "spider-pool"
    libexec.install "spider"
    (bin/"spider").write_env_script libexec/"spider", PATH: "#{{Formula["curl"].opt_bin}}:$PATH"
    doc.install "THIRD-PARTY-NOTICES.md", "notices"
  end

  test do
    assert_equal "spider #{{version}}", shell_output("#{{bin}}/spider --version").strip
    (testpath/"page.html").write("<h1>Notebook</h1>")
    assert_match "Notebook", shell_output("#{{bin}}/spider extract page.html --css h1")
  end
end'''


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing all four release archives")
    args = parser.parse_args()
    try:
        print(formula(args.directory))
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
        parser.error(str(error))

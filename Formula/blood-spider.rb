# blood-spider-0.70.0-windows-x86_64.zip SHA-256 ec9718a05fb9bd006ec042e8f59cad4adc7218039d5963cec84604440567ca78
class BloodSpider < Formula
  desc "Extract structured data from HTML and check selectors for drift"
  homepage "https://github.com/mstuart/blood-spider"
  version "0.70.0"
  license "MIT"

  depends_on "curl"

  on_macos do
    url "https://github.com/mstuart/blood-spider/releases/download/v0.70.0/blood-spider-0.70.0-macos-arm64.tar.gz"
    sha256 "a10abba6e4f9c80355c91097d1f2f56972c78261697e750c74bd1aff13672740"
    depends_on arch: :arm64
  end

  on_linux do
    on_arm do
      url "https://github.com/mstuart/blood-spider/releases/download/v0.70.0/blood-spider-0.70.0-linux-arm64.tar.gz"
      sha256 "023575ffb0fda6f33c105007dc2c052ae8415ca7a8f36aa788719e90da4d9856"
    end

    on_intel do
      url "https://github.com/mstuart/blood-spider/releases/download/v0.70.0/blood-spider-0.70.0-linux-x86_64.tar.gz"
      sha256 "fa51c4eca3cc4880845e60e38e3d20ef25708514e5f91c8eb36a4dd4f99f45a7"
    end
  end

  def install
    bin.install "spider-pool"
    libexec.install "spider"
    (bin/"spider").write_env_script libexec/"spider", PATH: "#{Formula["curl"].opt_bin}:$PATH"
    doc.install "THIRD-PARTY-NOTICES.md", "notices"
  end

  test do
    assert_equal "spider #{version}", shell_output("#{bin}/spider --version").strip
    (testpath/"page.html").write("<h1>Notebook</h1>")
    assert_match "Notebook", shell_output("#{bin}/spider extract page.html --css h1")
  end
end

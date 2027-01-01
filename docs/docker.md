# Run Blood Spider in Docker

Build the Linux image on an x86-64 or ARM64 host from the repository root. You'll need Docker with BuildKit and network access to download the Ubuntu packages, Blood toolchain, and locked dependencies.

```sh
docker build --tag blood-spider:local .
docker run --rm blood-spider:local --help
```

BuildKit selects the compiler and validates its checksum for the target architecture. For a native build, omit `--platform`. Building for another architecture requires a suitable builder or emulation.

If your network uses a private certificate authority, add `--secret id=build_ca,src=/path/to/ca-bundle.pem` to the build command before the final dot. Supply a PEM bundle that includes your trusted roots. BuildKit mounts the bundle only while downloading the compiler and dependencies.

The image runs `spider` as UID and GID 10001 in `/work`. It includes curl, the [HTTPS helper](https.md) at `/usr/local/bin/spider-pool`, CA certificates, Python, lxml for XPath, and the [worker package](pipeline.md). Browser automation and rendering require a separate installation of Node.js and Chromium.

## Verify a saved page offline

The image includes the product page, extraction schema, and regression snapshot. Use `--network none` to isolate the container while you check the output.

```sh
examples=/usr/share/doc/blood-spider/examples
docker run --rm --network none blood-spider:local test "$examples/regression.json"
docker run --rm --network none blood-spider:local extract "$examples/original.html" \
  --schema "$examples/product.json" --format jsonl
docker run --rm --network none blood-spider:local xpath "$examples/original.html" \
  --xpath 'string(//h1)'
```

The snapshot should pass. The JSON Lines record includes the key `FN-01`, and the XPath expression returns `"Field Notes"`.

## Read files from the host

Mount a directory of readable HTML and schema files at `/work`. This example uses the repository's `examples` directory. The host shell saves the output, so the mount can stay read-only.

```sh
docker run --rm --network none \
  --mount "type=bind,src=$PWD/examples,dst=/work,readonly" \
  blood-spider:local extract original.html --schema product.json --format jsonl > products.jsonl
```

For checkpoints or cookie jars, mount a separate writable directory and grant the container user access. On Linux with a rootful Docker daemon, you can use `--user "$(id -u):$(id -g)"` to match the host account. A container's loopback address points to the container itself.

To run a pipeline command, override the entry point with Python. Use `--spider /usr/local/bin/spider` with `work` and keep the SQLite database on a writable mount so it survives container removal.

```sh
docker run --rm --entrypoint python3 blood-spider:local -m pipeline --help
```

## Use a release image

The [container workflow](../.github/workflows/docker.yml) builds and tests Linux images on native x86-64 and ARM64 runners. It publishes a combined image index for a release tag after both builds pass. Docker selects the matching image when you pull it. A release tag of `v0.70.0` maps to `ghcr.io/mstuart/blood-spider:0.70.0`. Use `ghcr.io/mstuart/blood-spider:0.70.0` in place of `blood-spider:local` after the release workflow finishes. To check the available platforms before pulling, run the following command.

```sh
docker buildx imagetools inspect ghcr.io/mstuart/blood-spider:0.70.0
```

Maintainers can run **Container image** manually for a build and offline checks. Publishing is off by default. To publish manually, select a `vX.Y.Z` tag matching the package version and enable **publish**. After the first push, verify the package's visibility in GitHub Packages before sharing the pull command.

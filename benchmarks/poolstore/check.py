"""Exercise the offline comparison verifier and optionally run two live smoke trials."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import windows


def offline():
    recorded = windows.read_verified(windows.ARCHIVE)
    for key, value in (("samples", 0), ("pss_kib", 1), ("shmem_kib", 0)):
        bad = deepcopy(recorded)
        bad["memory"]["rows"][0][key] = value
        try:
            windows.verify(bad)
        except ValueError:
            continue
        raise AssertionError(key)
    data = json.loads(compare.ARCHIVE.read_bytes())
    assert compare.verify(data) == (144, 0)
    for key, value in (("round", 1), ("requests", 129), ("connections", 5), ("ms", -1),
                       ("sha", "0"*64), ("semantic_sha", "0"*64), ("pps", 1), ("cpu_ms", 0)):
        bad = deepcopy(data)
        bad["first"]["sustained"]["https"]["rows"][0][key] = value
        try:
            compare.verify(bad)
        except ValueError:
            continue
        raise AssertionError(key)


def smoke(client, worker):
    suite = compare.suite
    paths = {"fast": client.resolve(strict=True), "fast-pool": worker.resolve(strict=True)}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tls = suite.network.certificate(folder)
        ca = str(folder / "ca.pem")
        env = suite.network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="1")
        pages = suite.documents(*suite.WORKLOADS["large"])
        with suite.origin("https", tls, pages) as site:
            direct = compare.trial(site, "fast", paths, env, folder, False)
            sampled = compare.trial(site, "fast", paths, env, folder, True)
        assert direct["sha"] == sampled["sha"]
        assert sampled["samples"] and sampled["shmem_kib"] > 0
        assert 0 < sampled["pss_kib"] <= sampled["rss_sum_kib"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", type=Path, nargs=2, metavar=("CLIENT", "WORKER"))
    args = parser.parse_args()
    offline()
    if args.smoke:
        smoke(*args.smoke)
    print("Pool comparison checks passed")

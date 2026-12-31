"""Check bulk scheduling, duplicate submissions and recovery. No HTTP requests."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sqlite3
import subprocess
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", required=True, type=Path)
    parser.add_argument("--urls",type=int,default=1_000_000)
    args = parser.parse_args()
    if args.urls < 100 or args.urls > 1_000_000:
        parser.error("choose 100 to 1,000,000 distinct URL paths")
    binary = args.spider.resolve(strict=True)
    report = dict(unique=args.urls,binary=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  version=subprocess.check_output([binary,"--version"],text=True).strip())
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)/"frontier"

        def cli(action,*options,stdin=None):
            return json.loads(subprocess.check_output([binary,"frontier",action,folder,*options],
                                                      stdin=stdin,timeout=450))
        path = Path(temp)/"input"
        with path.open("w",encoding="ascii") as source:
            for n in range(args.urls):
                source.write(f"https://s{n%100}.invalid/p/{n}\n")
            for n in range(0,args.urls,10):
                source.write(f"https://s{n%100}.invalid/p/{n}#top\n")
        with path.open("rb") as source:
            start=time.perf_counter_ns()
            response=cli("enqueue",stdin=source)
            report["enqueue_ns"]=time.perf_counter_ns()-start
        report.update(response)
        report["peak_kib"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        report["bytes"]=sum(f.stat().st_size for f in folder.glob("*") if f.is_file())
        assert response["submitted"]==args.urls+len(range(0,args.urls,10))
        start=time.perf_counter_ns()
        report["status"]=cli("status")
        report["status_ns"]=time.perf_counter_ns()-start
        assert report["status"] == dict(pending=args.urls,failed=0,succeeded=0,leased=0)
        start=time.perf_counter_ns()
        leases=[cli("claim","--jobs","16") for _ in range(3)]
        report["three_claims_ns"]=time.perf_counter_ns()-start
        assert len({l["origin"] for l in leases}) == len(leases)
        report["leased"]=sum(len(l["items"]) for l in leases)
        assert cli("status")["leased"]==report["leased"]
        with sqlite3.connect(f"file:{folder}/frontier.db?mode=ro",uri=True) as db:
            assert db.execute("SELECT count(DISTINCT url) FROM queue").fetchone()[0]==args.urls
            assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
        report["unique_per_second"]=round(args.urls*1e9/report["enqueue_ns"],2)
        print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()

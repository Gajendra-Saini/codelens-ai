"""End-to-end verification script for a running CodeLens AI backend (no secrets)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
import urllib.error
import urllib.request


def post_json(base_url: str, path: str, payload: dict, timeout: int = 180):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, body


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--repo-url",
        default="https://github.com/itsfoss/text-script-files",
    )
    parser.add_argument("--storage-dir", default="storage/repositories")
    args = parser.parse_args()

    # 1. Index
    s1, r1 = post_json(args.base_url, "/repositories/index", {"repo_url": args.repo_url})
    assert s1 == 200, f"Initial index failed: {s1} {r1}"
    repo_id = r1["repository_id"]
    print(f"1. Indexed {repo_id}: files_found={r1['files_found']}")

    # 2. Re-index (all skipped)
    s2, r2 = post_json(args.base_url, "/repositories/index", {"repo_url": args.repo_url})
    assert s2 == 200
    assert all(item["status"] == "skipped" for item in r2["results"])
    print(f"2. Re-index: all {len(r2['results'])} files skipped")

    # 3. Edit one file -> only that file re-indexes
    target = Path(args.storage_dir) / repo_id / "README.md"
    if not target.exists():
        candidates = list((Path(args.storage_dir) / repo_id).glob("*.txt"))
        target = candidates[0]
    original = target.read_text(encoding="utf-8")
    try:
        target.write_text(original + "\n<!-- e2e-check -->\n", encoding="utf-8")
        s3, r3 = post_json(args.base_url, "/repositories/index", {"repo_url": args.repo_url})
        assert s3 == 200
        indexed = [item["path"] for item in r3["results"] if item["status"] == "indexed"]
        assert indexed == [str(target.relative_to(Path(args.storage_dir) / repo_id))], indexed
        print(f"3. Incremental re-index: only {indexed} re-indexed")
    finally:
        target.write_text(original, encoding="utf-8")
        post_json(args.base_url, "/repositories/index", {"repo_url": args.repo_url})

    # 4. Concurrent index -> 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(
            post_json,
            args.base_url,
            "/repositories/index",
            {"repo_url": "https://github.com/octocat/Hello-World"},
        )
        time.sleep(0.1)
        f2 = pool.submit(
            post_json,
            args.base_url,
            "/repositories/index",
            {"repo_url": "https://github.com/octocat/Hello-World"},
        )
        res1, res2 = f1.result(), f2.result()
    statuses = sorted([res1[0], res2[0]])
    print(f"4. Concurrent index statuses: {statuses}")

    # 5. Two queries
    for q in (
        "What files or scripts are in this repository?",
        "What does sample_log_file.txt contain?",
    ):
        qs, qr = post_json(args.base_url, "/query", {"repository_id": repo_id, "question": q})
        assert qs == 200, f"Query failed: {qs} {qr}"
        print(f"5. Query '{q}' -> sufficient={qr['sufficient']}, sources={len(qr['results'])}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from app.repositories.loader import RepositoryLoader
from app.repositories.models import Repository


PINNED_COMMIT = "d5953c6635313ccf3e4283e11a3bf8370b3863a8"
QUESTIONS_PATH = Path(__file__).parent / "questions.jsonl"


def main() -> int:
    questions = [
        json.loads(line)
        for line in QUESTIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    errors: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        proc = subprocess.Popen(
            ["git", "archive", PINNED_COMMIT],
            stdout=subprocess.PIPE,
        )
        subprocess.check_call(["tar", "-x", "-C", tmp], stdin=proc.stdout)
        proc.wait()

        loader = RepositoryLoader(storage_dir=tmp_path)
        repo = Repository(
            id=loader._get_repository_id("https://github.com/Gajendra-Saini/codelens-ai"),
            path=tmp_path,
        )
        discovered = {
            str(p.relative_to(tmp_path)): p
            for p in loader.discover_files(repo)
        }

        print(f"Snapshot {PINNED_COMMIT[:7]}: {len(discovered)} indexable files")
        print(f"Questions loaded: {len(questions)}")

        for q in questions:
            qid = q["id"]
            if q["answerable"]:
                if not q["expected_files"]:
                    errors.append(f"{qid}: answerable=true but expected_files is empty")
                    continue
                for exp_file in q["expected_files"]:
                    if exp_file not in discovered:
                        errors.append(f"{qid}: expected file missing in snapshot: {exp_file}")
                sym = q.get("expected_symbol")
                if sym:
                    found_sym = any(
                        exp_file in discovered
                        and sym in discovered[exp_file].read_text(encoding="utf-8", errors="replace")
                        for exp_file in q["expected_files"]
                    )
                    if not found_sym:
                        errors.append(f"{qid}: expected_symbol '{sym}' not found in {q['expected_files']}")
            else:
                for kw in q.get("negative_keywords", []):
                    pat = re.compile(re.escape(kw), re.IGNORECASE)
                    hits = [
                        rel
                        for rel, path in sorted(discovered.items())
                        if pat.search(path.read_text(encoding="utf-8", errors="replace"))
                    ]
                    if hits:
                        errors.append(f"{qid}: negative keyword '{kw}' found in {hits}")

    dev_n = sum(1 for q in questions if q["split"] == "dev")
    holdout_n = sum(1 for q in questions if q["split"] == "holdout")
    ans_n = sum(1 for q in questions if q["answerable"])
    unans_n = sum(1 for q in questions if not q["answerable"])
    nat_n = sum(1 for q in questions if q["answerable"] and q["style"] == "natural")
    sug_n = sum(1 for q in questions if q["author"] == "suggested")

    print(
        f"Counts -> dev={dev_n}, holdout={holdout_n}, answerable={ans_n}, "
        f"unanswerable={unans_n}, natural_answerable={nat_n}, suggested={sug_n}"
    )

    if errors:
        print("ERRORS:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("ALL CHECKS PASSED (0 errors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Create a local, path-scrubbed analysis bundle from explicitly selected files."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "_release"
INPUTS = (
    "spec/pools/*.json", "prompts/judge_*.md", "data/human/main.jsonl",
    "data/human/audit.jsonl", "data/human/adjudication_round1.json",
    "results/judge2_sample.jsonl", "results/run_settings.json",
    *(f"{root}/{pattern}" for root in ("data", "data_convo") for pattern in (
        "MANIFEST.json", "histories/main/*.jsonl", "histories/pilot/coffee.jsonl",
        "replies/main/*.jsonl", "judge/main/judgments.jsonl")),
    "data/judge/main/judge2_sonnet.jsonl", "data/human/translations_zh.json",
)
FILES = (
    "README.md", "CITATION.cff", "Makefile", "pyproject.toml", "_release/requirements.txt",
    "DESIGN.md", "SPEC.md", "docs/DECISIONS.md", "docs/DATA.md", "src/*.py", "tests/test_*.py",
    "results/main_*/analysis.json", "results/main_*/*/*.csv", "results/main_*/*/*.png",
    "results/cross_profile/contrasts.*", "results/validation_sensitivity.json",
    "results/validation_sensitivity.md", "results/run_config.json", "results/judge_validation.json",
    "results/rater_page/label_40.html",
)


def select(patterns):
    selected = set()
    for pattern in patterns:
        files = list(ROOT.glob(pattern))
        if not files:
            raise FileNotFoundError(pattern)
        for f in files:
            rel = f.relative_to(ROOT)
            if not f.is_file() or f.is_symlink() or f.resolve() != f or f.suffix in (".lock", ".log"):
                raise ValueError(f"Unexpected input {rel}")
            selected.add(rel)
    return sorted(selected)


def manifest(root, inputs):
    lines = []
    for rel in inputs:
        with (root/rel).open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{sha}  {rel.as_posix()}\n")
    return "".join(lines)


def copy_for_release(rel, stage):
    source, target = ROOT/rel, stage/rel
    target.parent.mkdir(exist_ok=True, parents=True)
    if rel.match("*/judge/main/*.jsonl"):
        # Keep study join keys, rubric, message content, codes and usage intact.
        with source.open() as original, target.open("w") as out:
            for line in original:
                row = json.loads(line)
                raw = row["raw_output"]
                for key in ("id", "billing", "user", "metadata", "safety_identifier",
                            "prompt_cache_key", "previous_response_id", "diagnostics"):
                    raw.pop(key, None)
                for block in raw.get("output", []):
                    block.pop("id", None)
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"))+"\n")
    elif rel.match("*/replies/main/*.jsonl") or rel.name == "run_config.json":
        # Only replace the local model directory, with the same basename on both sides.
        with source.open() as original, target.open("w") as out:
            for line in original:
                out.write(line.replace(str(Path.home()/"coffee-experiment-models")+"/", ""))
    else:
        shutil.copyfile(source, target)
    if target.suffix != ".png":
        with target.open("rb") as stream:
            for block in iter(lambda: stream.read(1024*1024), b""):
                if any(token in block for token in (b"/Users/", b"/home/", b"/private/var/",
                        b"/opt/homebrew/", b"/tmp/", Path.home().name.encode())):
                    raise ValueError(f"Local identifier remains in {rel}")


def bundle():
    inputs = select(INPUTS)
    original = (ROOT/"checksums.sha256").read_text()
    if manifest(ROOT, inputs) != original:
        raise ValueError("Input hashes changed. Inspect the source data before packaging.")
    with tempfile.TemporaryDirectory(dir=RELEASE) as scratch:
        stage = Path(scratch)/"bundle"
        inputs.remove(Path("data/human/translations_zh.json"))
        for rel in inputs + select(FILES):
            copy_for_release(rel, stage)
        subprocess.run([sys.executable, "-B", "-m", "src.rater_page", "build"], cwd=stage, check=True)
        (stage/"checksums.sha256").write_text(manifest(stage, inputs))
        path = Path(scratch)/"repo.tar.zst"
        # Neutral TAR ownership prevents usernames in member headers and avoids OS metadata.
        with subprocess.Popen(["zstd", "-q", "-T2", "-o", str(path)], stdin=subprocess.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
                for file in sorted(stage.rglob("*")):
                    if file.is_file():
                        info = tarfile.TarInfo("./"+file.relative_to(stage).as_posix())
                        info.size = file.stat().st_size
                        info.mtime = 1797033600
                        with file.open("rb") as src:
                            archive.addfile(info, src)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Compression failed.")
        subprocess.run(["zstd", "-qt", str(path)], check=True)
        path.chmod(0o600)
        path.replace(RELEASE/"repo.tar.zst")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init-input-manifest", action="store_true")
    if parser.parse_args().init_input_manifest:
        with (ROOT/"checksums.sha256").open("x") as output:
            output.write(manifest(ROOT, select(INPUTS)))
    else:
        bundle()

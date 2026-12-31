"""Build the Lambda package: agentlab + app + the data it reads + Linux arm64 wheels of its dependencies.

    python deploy/aws/build.py      # writes deploy/aws/build/platform.zip

boto3 comes with the Lambda runtime. The handbook embeddings are precomputed into the package so a cold start
does not call Titan for every chunk; queries are still embedded at run time.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
CH32 = HERE.parent.parent
BOOK = CH32.parent.parent
OUT = HERE / "build"
PKG = OUT / "pkg"
DEPS = ["pydantic>=2.6,<3", "opentelemetry-sdk==1.45.3", "pyjwt>=2.10"]


def main() -> Path:
    shutil.rmtree(OUT, ignore_errors=True)
    PKG.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(PKG), "--platform",
                    "manylinux2014_aarch64", "--implementation", "cp", "--python-version", "3.12", "--only-binary=:all:",
                    *DEPS], check=True)
    shutil.copytree(BOOK / "agentlab", PKG / "agentlab", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(CH32 / "app", PKG / "app", ignore=shutil.ignore_patterns("__pycache__", "local.py", "stores_local.py"))
    for f in ["policy.json", "orders.json", "order_owners.json", "prices.json"]:
        (PKG / "data").mkdir(exist_ok=True)
        shutil.copy(BOOK / "data" / f, PKG / "data" / f)
    shutil.copytree(BOOK / "data" / "docs", PKG / "data" / "docs")

    sys.path.insert(0, str(BOOK))
    sys.path.insert(0, str(CH32))
    from agentlab.rag import TitanEmbedder
    from app.platform import handbook_index
    embed = TitanEmbedder()
    index = handbook_index(embed)                       # embeds every chunk (cached locally)
    keep = {k: embed.cache[k] for k in embed.cache if any(k == __import__("hashlib").sha256(c.text.encode()).hexdigest()
                                                          for c in index.chunks)}
    (PKG / "app" / "kb" / "embeddings-512.json").write_text(__import__("json").dumps(keep))

    zip_path = OUT / "platform.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PKG.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(PKG))
    print(f"{zip_path} {zip_path.stat().st_size / 1e6:.1f} MB, {len(keep)} chunk embeddings")
    return zip_path


if __name__ == "__main__":
    main()

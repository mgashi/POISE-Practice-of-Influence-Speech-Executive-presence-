"""Upload the app to a Hugging Face Space (Gradio SDK). CI sets HF_SPACE_ID to mgashi/POISE by default.

Reads HF_TOKEN and HF_SPACE_ID from the environment. The Space's settings (SDK, Python
version, app file) come from the front matter of the root README.md, which is uploaded as is.
Switching the Space to Docker only needs `sdk: docker` + `app_port: 7860` there; the
Dockerfile is uploaded too so that switch needs no script change.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
FILES = ["README.md", "main.py", "requirements.txt", "packages.txt", "Dockerfile", ".dockerignore"]
DIRS = ["poise"]


def front_matter(readme: Path) -> dict[str, str]:
    match = re.match(r"^---\n(.*?)\n---\n", readme.read_text(encoding="utf-8"), flags=re.DOTALL)
    if not match:
        sys.exit("README.md has no Hugging Face front matter (--- ... ---)")
    pairs = (line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip().strip("\"'") for k, v in pairs}


def main() -> None:
    space_id = os.environ["HF_SPACE_ID"]
    meta = front_matter(ROOT / "README.md")
    sdk = meta.get("sdk", "")
    if sdk not in {"gradio", "docker"}:
        sys.exit(f"Unsupported sdk in README front matter: {sdk!r}")
    if len(meta.get("short_description", "")) > 60:
        sys.exit("short_description must be 60 characters or fewer")

    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(space_id, repo_type="space", space_sdk=sdk, private=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in FILES:
            shutil.copy2(ROOT / name, stage / name)
        for name in DIRS:
            shutil.copytree(ROOT / name, stage / name, ignore=shutil.ignore_patterns("__pycache__"))
        api.upload_folder(
            repo_id=space_id,
            repo_type="space",
            folder_path=stage,
            commit_message=f"Deploy {os.environ.get('GITHUB_SHA', 'local')[:7]}",
            delete_patterns=["*", "!.gitattributes"],  # remove files no longer in the app
        )
    print(f"Deployed ({sdk} SDK) to https://huggingface.co/spaces/{space_id}")


if __name__ == "__main__":
    main()

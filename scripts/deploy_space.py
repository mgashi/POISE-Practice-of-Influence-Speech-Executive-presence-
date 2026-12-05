"""Upload the app to a Hugging Face Space.

The Space uses the Docker SDK and builds the same Dockerfile as CI.
Reads HF_TOKEN and HF_SPACE_ID from the environment. The Space card in
space/README.md is published as the Space's README.md, so the GitHub README
stays free of Hugging Face front matter.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ["Dockerfile", ".dockerignore", "pyproject.toml", "uv.lock", "src", "content"]


def main() -> None:
    space_id = os.environ["HF_SPACE_ID"]
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(space_id, repo_type="space", space_sdk="docker", exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in INCLUDE:
            src = ROOT / name
            if src.is_dir():
                shutil.copytree(src, stage / name, ignore=shutil.ignore_patterns("__pycache__"))
            elif src.exists():
                shutil.copy2(src, stage / name)
        shutil.copy2(ROOT / "space" / "README.md", stage / "README.md")

        api.upload_folder(
            repo_id=space_id,
            repo_type="space",
            folder_path=stage,
            commit_message=f"Deploy {os.environ.get('GITHUB_SHA', 'local')[:7]}",
            delete_patterns=["*", "!.gitattributes"],
        )
    print(f"Deployed to https://huggingface.co/spaces/{space_id}")


if __name__ == "__main__":
    main()

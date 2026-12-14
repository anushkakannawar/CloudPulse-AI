"""Cache the pinned tokenizer/config and safetensors files for offline inference."""

from pathlib import Path
from urllib.request import urlopen
import shutil
import time
import hashlib
import argparse

MODELS = [
    (
        "encoder",
        "sentence-transformers/all-MiniLM-L6-v2",
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        [
            "modules.json",
            "1_Pooling/config.json",
            "sentence_bert_config.json",
            "config_sentence_transformers.json",
        ],
    ),
    (
        "reranker",
        "cross-encoder/ms-marco-TinyBERT-L-2-v2",
        "81d1926f67cb8eee2c2be17ca9f793c7c3bd20cc",
        [],
    ),
]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=Path("/opt/rag-models"))
parser.add_argument("--cache", type=Path)
args = parser.parse_args()
hashes = {
    "encoder": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "reranker": "a0e7364ddf91ff7028f1102e1b91ac7a72e3db4061241bd84efe45c72c9af03a",
}
for folder, repo, revision, extra in MODELS:
    for filename in [
        "config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        "vocab.txt",
        "model.safetensors",
        *extra,
    ]:
        path = args.output / folder / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        cached = args.cache / folder / filename if args.cache else None
        if cached and cached.is_file():
            shutil.copyfile(cached, path)
            if filename != "model.safetensors":
                continue
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() == hashes[folder]:
                    continue
        for attempt in range(3):
            try:
                url = f"https://huggingface.co/{repo}/resolve/{revision}/{filename}?download=true&t={int(time.time())}"
                with urlopen(url, timeout=90) as source, path.open("wb") as target:
                    shutil.copyfileobj(source, target)
                if filename == "model.safetensors":
                    with path.open("rb") as stream:
                        if (
                            hashlib.file_digest(stream, "sha256").hexdigest()
                            != hashes[folder]
                        ):
                            raise OSError("Weight checksum mismatch")
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2)

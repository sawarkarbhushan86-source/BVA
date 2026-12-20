"""Opt-in model downloads for the open-source local inference path."""

import argparse
import hashlib

import httpx
from dotenv import load_dotenv

load_dotenv()
from marketdata import CACHE

BASE = "https://huggingface.co/"
FILES = {
    "config.json": (
        "Xenova/finbert/resolve/main/config.json",
        "3629c9707884176d61af8452d8779ee167169db85d81e2183afe939a88c483b8",
    ),
    "tokenizer.json": (
        "Xenova/finbert/resolve/main/tokenizer.json",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    "model_quantized.onnx": (
        "Xenova/finbert/resolve/main/onnx/model_quantized.onnx",
        "56cd19c7068ca5670c326816845bb7d7edda508b68a228697a1460d0e821ce76",
    ),
    "qwen.gguf": (
        "Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
}


def checksum(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--finbert-only", action="store_true")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    folder = CACHE / "models"
    folder.mkdir(exist_ok=True, parents=True)
    for name, (url, expected) in FILES.items():
        if args.finbert_only and name == "qwen.gguf":
            continue
        dest = folder / name
        if not dest.is_file() or checksum(dest) != expected:
            if args.check:
                raise ValueError("Missing or invalid file " + name)
            temp = dest.with_suffix(".partial")
            with httpx.stream(
                "GET", BASE + url, follow_redirects=True, timeout=90
            ) as stream:
                stream.raise_for_status()
                with temp.open("wb") as f:
                    for chunk in stream.iter_bytes(1024 * 256):
                        f.write(chunk)
            if checksum(temp) != expected:
                raise ValueError(
                    "Unexpected weights. Check upstream version before use."
                )
            temp.replace(dest)
        print("Verified", name)

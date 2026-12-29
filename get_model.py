"""Download one pinned public GGUF into an ignored local directory."""
from pathlib import Path
import hashlib
import urllib.request

URL = ("https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/"
       "qwen2.5-0.5b-instruct-q4_k_m.gguf")
EXPECTED = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def download():
    dest = Path(__file__).parent / "local-model" / "assistant.gguf"
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        with dest.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() == EXPECTED:
                print("Verified existing Qwen model")
                return
        raise SystemExit("Existing assistant.gguf is different. Move it aside before continuing.")
    temp = dest.with_suffix(".partial")
    print("Downloading the 491 MB Qwen 2.5 0.5B Instruct Q4_K_M model…")
    digest = hashlib.sha256()
    with urllib.request.urlopen(URL, timeout=150) as request, temp.open("wb") as f:
        while chunk := request.read(1024 * 1024):
            digest.update(chunk)
            f.write(chunk)
    if digest.hexdigest() != EXPECTED:
        raise SystemExit("Model integrity check failed. The partial file was not activated.")
    temp.rename(dest)
    print("Verified", dest.name)


if __name__ == "__main__":
    download()

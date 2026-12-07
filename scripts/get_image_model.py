"""
One-time download of AKASHA's offline image model (Stable Diffusion Turbo, ≈2.4 GB) so that
"generate an image of …" and "make this photo look like a painting" work without internet.

    .venv\\Scripts\\python scripts\\get_image_model.py

Needs the `diffusers` package (pip install -r requirements.txt). Only the fp16 weights are fetched,
into the normal Hugging Face cache (%USERPROFILE%\\.cache\\huggingface).
"""

import os
import sys
import time

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")        # the Xet CDN dropped connections on this PC; plain HTTP works
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "akasha_core"))
import config  # noqa: E402


def main():
    try:
        import diffusers  # noqa: F401
        from huggingface_hub import snapshot_download
    except ImportError as e:
        print(f"❌ Missing package ({e.name}). Run:  .venv\\Scripts\\python -m pip install diffusers")
        sys.exit(1)
    print(f"Downloading {config.IMAGE_GEN_MODEL} (≈2.4 GB, one time)…")
    t0 = time.time()
    path = snapshot_download(
        config.IMAGE_GEN_MODEL,
        allow_patterns=["model_index.json", "*/config.json", "*.txt", "tokenizer/*", "scheduler/*",
                        "feature_extractor/*", "text_encoder/model.fp16.safetensors",
                        "unet/diffusion_pytorch_model.fp16.safetensors",
                        "vae/diffusion_pytorch_model.fp16.safetensors"])
    from tools.images import image_model_ready
    ok = image_model_ready()
    print(f"{'✅' if ok else '❌'} {'Ready' if ok else 'Incomplete'} in {time.time() - t0:.0f} s → {path}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

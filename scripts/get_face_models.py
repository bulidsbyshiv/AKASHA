"""
One-time download of the two small face models AKASHA uses to know who is in front of the camera
(OpenCV's official model zoo, github.com/opencv/opencv_zoo):

    face_detection_yunet_2023mar.onnx    ≈ 227 KB   finds faces (YuNet)
    face_recognition_sface_2021dec.onnx  ≈ 37 MB    turns a face into 128 numbers (SFace)

    .venv\\Scripts\\python scripts\\get_face_models.py

They are saved next to the gesture model in akasha_core/gesture/. Nothing else is downloaded,
and no face ever leaves this PC.
"""

import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "akasha_core", "gesture")
BASE = "https://github.com/opencv/opencv_zoo/raw/main/models/"
MODELS = [  # (file, folder in the zoo, exact size in bytes)
    ("face_detection_yunet_2023mar.onnx", "face_detection_yunet", 232589),
    ("face_recognition_sface_2021dec.onnx", "face_recognition_sface", 38696353),
]


def fetch(name: str, folder: str, size: int) -> bool:
    path = os.path.join(DEST, name)
    if os.path.exists(path) and os.path.getsize(path) == size:
        print(f"✅ {name} is already here")
        return True
    tmp = path + ".part"
    print(f"Downloading {name} ({size / 1e6:.1f} MB)…", flush=True)
    t0 = time.time()
    req = urllib.request.Request(BASE + f"{folder}/{name}", headers={"User-Agent": "akasha-setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
    got = os.path.getsize(tmp)
    if got != size:                      # a proxy/HTML error page or a cut download
        os.remove(tmp)
        print(f"❌ {name}: got {got} bytes, expected {size}")
        return False
    os.replace(tmp, path)
    print(f"✅ {name} in {time.time() - t0:.0f} s")
    return True


def main():
    ok = all(fetch(*m) for m in MODELS)
    if ok:
        sys.path.insert(0, os.path.join(ROOT, "akasha_core"))
        from gesture.face_id import FaceID
        try:
            FaceID()                     # loads both models with OpenCV
            print("✅ Both face models load in OpenCV. Switch Gestures on, then add faces in ⚙ Settings → Faces.")
        except Exception as e:
            ok = False
            print(f"❌ OpenCV couldn't load the models: {e}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

"""Decode an EC01 demonstration video and check its media parameters without writing files."""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    args = parser.parse_args()
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-xerror", "-i", str(args.video),
        "-vf", "blackdetect=d=0.1:pix_th=0.1:pic_th=0.98", "-an", "-f", "null", "-",
    ]
    result = subprocess.run(command, check=True, stderr=subprocess.PIPE, text=True)
    log = result.stderr
    expected = ("00:01:28.00", "Video: h264", "yuv420p", "1920x1080", "24 fps")
    if any(item not in log for item in expected) or not re.search(r"frame=\s*2112\b", log):
        raise SystemExit("Expected an 88-second, 1080p, 24 fps H.264/yuv420p video with 2,112 frames.")
    if "black_start:" in log:
        raise SystemExit("Unexpected black run lasting at least 0.1 seconds.")
    with args.video.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print(f"Decoded 2,112 frames in 88 s at 1920x1080 / 24 fps, no black runs. SHA-256 {digest}")


if __name__ == "__main__":
    main()

"""Synthetic panorama, no real people or copyrighted soundtrack."""

import cv2
import numpy as np


def create_demo(path, seconds=6, fps=12):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1024, 512))
    if not writer.isOpened():
        raise RuntimeError("The demo video encoder is not available")
    try:
        for n in range(seconds * fps):
            image = np.full((512, 1024, 3), (55, 35, 25), dtype=np.uint8)
            for x in range(0, 1024, 128):
                cv2.line(image, (x, 0), (x, 511), (80, 65, 50), 1)
            cv2.putText(
                image,
                "Orbicut - synthetic 360 demo",
                (60, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (240, 240, 240),
                2,
            )
            for member in range(3):
                x = int(400 + n * 2 + member * 45) % 1024
                cv2.circle(image, (x, 235), 13, (50, 180, 240), -1)
                cv2.rectangle(image, (x - 12, 250), (x + 12, 320), (60, 200, 80), -1)
            writer.write(image)
    finally:
        writer.release()

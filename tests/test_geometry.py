import numpy as np
import pytest

from orbicut.camera.projection import perspective


@pytest.mark.parametrize("yaw, expected", [(0, 100), (90, 150), (-90, 50)])
def test_camera_center_matches_panorama_longitude(yaw, expected):
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    frame[:, :, 0] = np.arange(200)
    view = perspective(frame, yaw, 90, 101, 51)
    assert view.shape == (51, 101, 3)
    assert int(view[25, 50, 0]) == pytest.approx(expected, abs=1)


def test_pitch_moves_the_center_along_latitude():
    frame = np.zeros((180, 360, 3), dtype=np.uint8)
    frame[:, :, 0] = np.arange(180)[:, None]
    assert int(perspective(frame, 30, 60, 101, 51, -20)[25, 50, 0]) == pytest.approx(110, abs=1)


def test_projection_wraps_without_black_seam():
    frame = np.full((100, 200, 3), 125, dtype=np.uint8)
    for yaw in [179, 180, 181, -180]:
        assert np.all(perspective(frame, yaw, 90, 80, 40) == 125)

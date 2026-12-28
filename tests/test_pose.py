import numpy as np
import pytest
import synth

from formcoach.pose import angle, incline, runs, smooth


@pytest.mark.parametrize("c, expected", [((2, 0), 180), ((1, 1), 90), ((0, 0), 0)])
def test_angle_at_the_middle_point(c, expected):
    a, b = np.array([0.0, 0]), np.array([1.0, 0])
    assert angle(a, b, np.array(c, float)) == pytest.approx(expected)


def test_incline_is_zero_up_and_positive_right():
    o = np.zeros(2)
    assert incline(o, np.array([0.0, -5])) == pytest.approx(0)
    assert incline(o, np.array([5.0, 0])) == pytest.approx(90)


def test_runs():
    assert runs([0, 1, 1, 0, 1]) == [(1, 3), (4, 5)]


def test_smoothing_removes_a_one_frame_jump_and_keeps_gaps():
    marks = synth.curl(1)
    marks[20, 15, 0] += 200
    marks[40:43] = np.nan
    out = smooth(marks, 30)
    assert out[20, 15, 0] == pytest.approx(marks[19, 15, 0], abs=2)
    assert np.isnan(out[40:43, :, 0]).all() and not np.isnan(out[39, 0, 0])

"""PCA projection: deterministic, centred, signed by a fixed convention, honest about zero variance."""

import numpy as np
import pytest

from app.errors import ApiError
from app.retrieval.projection import PROJECTION_LABEL, project_2d

RNG = np.random.default_rng(0)
DATA = RNG.normal(size=(20, 5)) * [5, 3, 1, 0.5, 0.1]


def test_pca_is_deterministic():
    """The same input gives byte-identical coordinates and ratios."""
    first, second = project_2d(DATA), project_2d(DATA.copy())
    assert np.array_equal(first[0], second[0]) and first[1] == second[1]


def test_pca_sign_convention():
    """Negating every input vector (which flips the raw SVD signs) leaves each component's orientation: its largest loading is positive."""
    coords, _ = project_2d(DATA)
    coords_neg, _ = project_2d(-DATA)
    # loading_k = the coordinate of the data point that is largest along component k, sign-fixed by the convention
    assert np.allclose(coords, -coords_neg)
    centred = DATA - DATA.mean(axis=0)
    for k in range(2):
        loading = np.linalg.lstsq(centred, coords[:, k], rcond=None)[0]
        assert loading[np.argmax(np.abs(loading))] > 0


def test_pca_output_is_centred():
    """Coordinates average to zero on both axes."""
    assert project_2d(DATA + 100)[0].mean(axis=0) == pytest.approx([0, 0], abs=1e-9)


def test_pca_explained_ratio_matches_hand_calculation():
    """For points (+-3, 0) and (0, +-1) the variances are 18 and 2, so the ratios are 0.9 and 0.1."""
    points = np.array([[3, 0], [-3, 0], [0, 1], [0, -1]], dtype=float)
    coords, ratio = project_2d(points)
    assert ratio == pytest.approx([0.9, 0.1])
    assert np.abs(coords[:, 0]).tolist() == pytest.approx([3, 3, 0, 0])


def test_pca_needs_three_points():
    """Two points are the 422 insufficient_points error."""
    with pytest.raises(ApiError) as e:
        project_2d(DATA[:2])
    assert e.value.status_code == 422 and e.value.code == "insufficient_points"


def test_pca_identical_vectors_have_zero_variance():
    """Identical vectors project to the origin with ratios 0.0, never NaN."""
    coords, ratio = project_2d(np.ones((4, 3)))
    assert ratio == [0.0, 0.0] and not np.isnan(coords).any() and not coords.any()


def test_projection_label_is_literal():
    """The UI renders this exact sentence from the API."""
    assert (
        PROJECTION_LABEL
        == "Illustrative 2D projection (PCA). Distances in this plot do not equal retrieval distances."
    )

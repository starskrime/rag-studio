import numpy as np

from app.errors import ApiError

PROJECTION_LABEL = "Illustrative 2D projection (PCA). Distances in this plot do not equal retrieval distances."


def project_2d(vectors: np.ndarray) -> tuple[np.ndarray, list[float]]:
    """PCA to two dimensions by a full SVD of the centred data: no randomness, so a repeat call is identical.
    Each component's sign is fixed so its largest-magnitude loading is positive (lowest index on ties).
    Returns the n x 2 coordinates and the share of the total variance each component holds (zeros when the
    vectors are all identical)."""
    if len(vectors) < 3:
        raise ApiError(
            "insufficient_points",
            "A projection needs at least 3 records.",
            422,
            {"n_points": len(vectors)},
        )
    centred = vectors.astype(np.float64) - vectors.mean(axis=0, dtype=np.float64)
    _, singular, components = np.linalg.svd(centred, full_matrices=False)
    top = components[:2]
    top *= np.sign(top[np.arange(2), np.argmax(np.abs(top), axis=1)])[:, None]
    total = (singular**2).sum()
    ratio = (singular[:2] ** 2 / total).tolist() if total > 0 else [0.0, 0.0]
    return centred @ top.T, ratio

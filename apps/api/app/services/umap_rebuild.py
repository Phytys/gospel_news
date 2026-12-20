"""Offline-only UMAP projection. The caller owns source order and persistence."""

from __future__ import annotations

import numpy as np

from ..embeddings import MAX_DIMENSIONS, validate_vector

# The four Gospels plus Thomas fit in ~4,700 rows, including passage chunks.
# Bound the dense float32 input to 80 MB before initiating any UMAP work.
MAX_ROWS = 10_000
MAX_CELLS = 20_000_000


def _project(matrix: np.ndarray) -> np.ndarray:
    # Keep JIT compilation and offline dependencies out of the web service.
    from threadpoolctl import threadpool_limits
    from umap import UMAP

    with threadpool_limits(limits=1):
        reducer = UMAP(
            n_components=2,
            metric="cosine",
            n_neighbors=min(15, len(matrix) - 1),
            min_dist=0.1,
            init="random",
            compatibility_layout=True,  # Keep umap_v1 on the original layout algorithm.
            random_state=42,
            n_epochs=200,
            n_jobs=1,
            low_memory=True,
        )
        return reducer.fit_transform(matrix)


def build_map(vectors: list[list[float]] | np.ndarray) -> list[tuple[float, float]]:
    """Project validated vectors to umap_v1 coordinates in the same order."""
    if isinstance(vectors, np.ndarray) and vectors.ndim == 2 and vectors.dtype == np.float32:
        rows, dimensions = vectors.shape
    elif isinstance(vectors, list) and vectors and isinstance(vectors[0], list):
        rows, dimensions = len(vectors), len(vectors[0])
    else:
        raise ValueError("Invalid map input")
    if not 4 <= rows <= MAX_ROWS:
        raise ValueError("Invalid number of map sources")
    if not 1 <= dimensions <= MAX_DIMENSIONS or rows * dimensions > MAX_CELLS:
        raise ValueError("Invalid map matrix dimensions")
    if isinstance(vectors, np.ndarray):
        if not np.isfinite(vectors).all() or not vectors.any(axis=1).all():
            raise ValueError("Expected finite, nonzero map vectors")
        matrix = vectors
    else:
        matrix = np.empty((rows, dimensions), dtype=np.float32)
        for i, vector in enumerate(vectors):
            matrix[i] = validate_vector(vector, dimensions)

    xy = _project(matrix)
    if not isinstance(xy, np.ndarray) or xy.shape != (rows, 2) or xy.dtype.kind != "f":
        raise ValueError("Unexpected UMAP output shape or type")
    # map_points.x and .y use PostgreSQL NUMERIC(20, 10).
    if not np.isfinite(xy).all() or (np.abs(xy) >= 10**10).any():
        raise ValueError("Invalid UMAP coordinate")
    return [(float(x), float(y)) for x, y in xy]

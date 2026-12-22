"""Fixed part of the demo task. The loop must not edit this file.

Data: the handwritten-digits set that ships with scikit-learn (1,797 images of 8x8 pixels).
It is split once, with a fixed seed, into 1,000 training images, 400 validation images and
397 final-test images. The loop sees only the validation loss. The final-test images are held
back for a later check and are not read by train.py.
"""

import numpy as np
from sklearn.datasets import load_digits
from sklearn.metrics import log_loss

EPOCHS = 30  # the fixed training budget
SPLIT_SEED = 0
_SLICES = {"train": slice(0, 1000), "val": slice(1000, 1400), "final": slice(1400, None)}


def load_split(name: str):
    digits = load_digits()
    order = np.random.RandomState(SPLIT_SEED).permutation(len(digits.target))[_SLICES[name]]
    return digits.data[order] / 16.0, digits.target[order]


def evaluate(model) -> float:
    """Validation loss (cross-entropy, lower is better). DO NOT CHANGE: this is the fixed metric."""
    x, y = load_split("val")
    return float(log_loss(y, model.predict_proba(x), labels=list(range(10))))

"""Train a variant exactly as its own train.py does, then score it on the held-back final split.

This file is not part of the loop's repository and the loop never ran it. `didithold final` runs
it inside a temporary checkout of the baseline and of the winner:

    python /path/to/final_eval.py        (current folder: the checkout)

It prints the validation loss (from train.py itself) and then the final-test loss.
"""

import os
import runpy
import sys

sys.path.insert(0, os.getcwd())  # so that train.py finds the checkout's own prepare.py
trained = runpy.run_path("train.py", run_name="__main__")  # trains, prints "val_loss: ..."

from prepare import load_split  # noqa: E402  (the checkout's frozen prepare.py)
from sklearn.metrics import log_loss  # noqa: E402

x, y = load_split("final")
print(f"final_loss: {log_loss(y, trained['model'].predict_proba(x), labels=list(range(10))):.6f}")

"""The one file the loop may edit: a small neural network on handwritten digits."""

import warnings

from sklearn.neural_network import MLPClassifier

from prepare import EPOCHS, evaluate, load_split

HIDDEN = 64
LAYERS = 1
LEARNING_RATE = 0.001
L2 = 0.0001
BATCH = 32
ACTIVATION = "relu"
BETA1 = 0.9
SEED = 42

warnings.filterwarnings("ignore")
x, y = load_split("train")
model = MLPClassifier(
    hidden_layer_sizes=(HIDDEN,) * LAYERS,
    learning_rate_init=LEARNING_RATE,
    alpha=L2,
    batch_size=BATCH,
    activation=ACTIVATION,
    beta_1=BETA1,
    max_iter=EPOCHS,
    tol=0.0,
    n_iter_no_change=EPOCHS + 1,  # no early stopping: every variant gets the same budget
    random_state=SEED,
)
model.fit(x, y)
print(f"val_loss: {evaluate(model):.6f}")

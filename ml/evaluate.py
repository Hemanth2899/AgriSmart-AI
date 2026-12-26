"""Evaluates models/disease_model.keras on the held-out TEST split (and on datasets/local_field_test/<crop>__<disease>/*.jpg if present)."""
import os, json, glob
import numpy as np, pandas as pd, tensorflow as tf
from tensorflow import keras
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..")); M = f"{ROOT}/models"
model = keras.models.load_model(f"{M}/disease_model.keras"); labels = json.load(open(f"{M}/class_labels.json", encoding="utf-8")); idx = {l: i for i, l in enumerate(labels)}
def run(paths, y):
    P = []
    for i in range(0, len(paths), 64):
        batch = [tf.image.resize(tf.image.decode_image(tf.io.read_file(p), channels=3, expand_animations=False), (224, 224)).numpy() for p in paths[i:i + 64]]
        P.append(model.predict(np.array(batch), verbose=0))
    P = np.vstack(P); return P, P.argmax(1)
def report(name, paths, y):
    P, pred = run(paths, y); rep = classification_report(y, pred, labels=range(len(labels)), target_names=labels, output_dict=True, zero_division=0)
    cm = confusion_matrix(y, pred, labels=range(len(labels))); conf = P.max(1)
    cov = {str(t): dict(coverage=float((conf >= t).mean()), accuracy_on_covered=float((pred[conf >= t] == np.array(y)[conf >= t]).mean()) if (conf >= t).any() else None) for t in (.5, .7, .9)}
    fig, ax = plt.subplots(figsize=(max(8, len(labels) * .5),) * 2); ax.imshow(cm, cmap="Greens"); ax.set_xticks(range(len(labels))); ax.set_yticks(range(len(labels))); ax.set_xticklabels(labels, rotation=90, fontsize=6); ax.set_yticklabels(labels, fontsize=6)
    plt.tight_layout(); plt.savefig(f"{M}/confusion_matrix_{name}.png", dpi=150); plt.close()
    return dict(accuracy=float(accuracy_score(y, pred)), macro_precision=rep["macro avg"]["precision"], macro_recall=rep["macro avg"]["recall"], macro_f1=rep["macro avg"]["f1-score"], per_class=rep, confidence_coverage=cov, n=len(y))
out = {}; df = pd.read_csv(f"{ROOT}/datasets/manifest.csv"); t = df[(df.split == "test") & df.label.isin(labels)]
out["test_split"] = report("test", list(t.path), list(t.label.map(idx)))
loc = [(p, os.path.basename(os.path.dirname(p))) for p in glob.glob(f"{ROOT}/datasets/local_field_test/*/*.jp*g") if os.path.basename(os.path.dirname(p)) in idx]
if loc: out["local_field_test"] = report("local", [p for p, _ in loc], [idx[l] for _, l in loc])
else: out["local_field_test"] = "NOT AVAILABLE - add expert-labelled farmer photos to datasets/local_field_test/<crop>__<disease>/ for realistic accuracy"
json.dump(out, open(f"{M}/evaluation_metrics.json", "w"), indent=1); print(json.dumps({k: (v if isinstance(v, str) else {kk: v[kk] for kk in ("accuracy", "macro_f1", "n")}) for k, v in out.items()}, indent=1))

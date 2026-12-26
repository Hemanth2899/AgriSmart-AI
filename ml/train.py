"""python ml/train.py --model mobilenet|baseline --epochs 12   (needs TensorFlow; run on GPU/Colab for speed)"""
import os, sys, json, argparse, datetime
import numpy as np, pandas as pd, tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
from sklearn.utils.class_weight import compute_class_weight
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..")); IMG = 224
def make_ds(df, idx, training, bs):
    ds = tf.data.Dataset.from_tensor_slices((df.path.values, df.label.map(idx).values))
    def load(p, y):
        x = tf.image.decode_image(tf.io.read_file(p), channels=3, expand_animations=False); x = tf.image.resize(x, (IMG, IMG)); x.set_shape((IMG, IMG, 3)); return x, y
    if training: ds = ds.shuffle(4096, seed=1)
    return ds.map(load, num_parallel_calls=tf.data.AUTOTUNE).batch(bs).prefetch(tf.data.AUTOTUNE)
def augment():
    return keras.Sequential([layers.RandomFlip("horizontal_and_vertical"), layers.RandomRotation(0.15), layers.RandomZoom(0.15), layers.RandomContrast(0.2), layers.RandomBrightness(0.2)], name="augment")
def baseline(n):
    i = keras.Input((IMG, IMG, 3)); x = augment()(i); x = layers.Rescaling(1 / 255.)(x)
    for f in (32, 64, 128): x = layers.Conv2D(f, 3, activation="relu", padding="same")(x); x = layers.BatchNormalization()(x); x = layers.MaxPool2D()(x)
    x = layers.GlobalAveragePooling2D()(x); x = layers.Dropout(.4)(x); return keras.Model(i, layers.Dense(n, activation="softmax")(x)), None
def mobilenet(n):
    base = keras.applications.MobileNetV2(input_shape=(IMG, IMG, 3), include_top=False, weights="imagenet"); base.trainable = False
    i = keras.Input((IMG, IMG, 3)); x = augment()(i); x = layers.Rescaling(1 / 127.5, offset=-1)(x); x = base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x); x = layers.Dropout(.3)(x); return keras.Model(i, layers.Dense(n, activation="softmax")(x)), base
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--model", default="mobilenet"); ap.add_argument("--epochs", type=int, default=12); ap.add_argument("--finetune_epochs", type=int, default=8); ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args(); df = pd.read_csv(f"{ROOT}/datasets/manifest.csv"); labels = sorted(df.label.unique()); idx = {l: i for i, l in enumerate(labels)}
    tr, va = df[df.split == "train"], df[df.split == "val"]
    cw = dict(enumerate(compute_class_weight("balanced", classes=np.arange(len(labels)), y=tr.label.map(idx).values)))
    model, base = (mobilenet if a.model == "mobilenet" else baseline)(len(labels))
    out = f"{ROOT}/models"; os.makedirs(out, exist_ok=True); ck = keras.callbacks.ModelCheckpoint(f"{out}/disease_model.keras", save_best_only=True, monitor="val_accuracy")
    cbs = [ck, keras.callbacks.EarlyStopping(patience=4, restore_best_weights=True, monitor="val_accuracy")]
    model.compile(keras.optimizers.Adam(1e-3), "sparse_categorical_crossentropy", ["accuracy"])
    hist = model.fit(make_ds(tr, idx, True, a.batch), validation_data=make_ds(va, idx, False, a.batch), epochs=a.epochs, class_weight=cw, callbacks=cbs).history
    if base is not None and a.finetune_epochs:
        base.trainable = True
        for l in base.layers[:-40]: l.trainable = False
        model.compile(keras.optimizers.Adam(1e-5), "sparse_categorical_crossentropy", ["accuracy"])
        h2 = model.fit(make_ds(tr, idx, True, a.batch), validation_data=make_ds(va, idx, False, a.batch), epochs=a.finetune_epochs, class_weight=cw, callbacks=cbs).history
        for k, v in h2.items(): hist[k] = hist.get(k, []) + v
    json.dump(labels, open(f"{out}/class_labels.json", "w"), indent=1, ensure_ascii=False)
    json.dump({k: [float(x) for x in v] for k, v in hist.items()}, open(f"{out}/training_history.json", "w"))
    json.dump(dict(img_size=IMG, model=a.model, trained_at=datetime.datetime.utcnow().isoformat() + "Z", n_train=len(tr), n_val=len(va), classes=labels,
                   thresholds={"likely": 0.70, "uncertain": 0.40, "min_margin": 0.15, "max_entropy_ratio": 0.6}, note="Thresholds are defaults - tune them on validation + local field data with evaluate.py"), open(f"{out}/model_config.json", "w"), indent=1)
    print("Saved models/disease_model.keras. Now run: python ml/evaluate.py")

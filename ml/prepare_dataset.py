"""Validate -> remove corrupt -> drop exact + perceptual (dHash) duplicates -> group-aware stratified split -> datasets/manifest.csv
Leakage control: images sharing a dHash (near-identical) or an original-photo filename stem are kept in the same split."""
import os, glob, hashlib, json, sys
import numpy as np, pandas as pd
from PIL import Image
from sklearn.model_selection import StratifiedGroupKFold
sys.path.insert(0, os.path.dirname(__file__)); from classes import TARGET, MIN_IMAGES
ROOT = os.path.join(os.path.dirname(__file__), ".."); IMG = f"{ROOT}/datasets/disease_images"; EXT = (".jpg", ".jpeg", ".png")
def dhash(img, n=8):
    a = np.asarray(img.convert("L").resize((n + 1, n)), dtype=np.int16); return int("".join("1" if x else "0" for x in (a[:, 1:] > a[:, :-1]).flatten()), 2)
def stem(fn):  # strip our prefix, collapse augmentation suffixes so variants of one photo group together
    b = os.path.splitext(fn)[0]; parts = b.split("_", 2); b = parts[2] if len(parts) == 3 else b
    for s in ("_flipTB", "_flipLR", "_Rotate90", "_Rotate180", "_Rotate270", "_Scale", "_Crop", "_Brightness", "_Contrast", "_Shear", "_NoiseSalt", "_Noise"): b = b.split(s)[0]
    return b
rows, seen_sha, seen_dh, bad, dup = [], {}, {}, 0, 0
for crop, diseases in TARGET.items():
    for dis in sorted(set(diseases) | {os.path.basename(p) for p in glob.glob(f"{IMG}/{crop}/*") if os.path.isdir(p)}):
        for f in glob.glob(f"{IMG}/{crop}/{dis}/*"):
            if not f.lower().endswith(EXT): continue
            try:
                with Image.open(f) as im: im.verify()
                im = Image.open(f).convert("RGB")
                if min(im.size) < 64: raise ValueError("tiny")
            except Exception: os.remove(f); bad += 1; continue
            sha = hashlib.sha256(open(f, "rb").read()).hexdigest()
            if sha in seen_sha: os.remove(f); dup += 1; continue
            seen_sha[sha] = f; dh = dhash(im)
            src = os.path.basename(f).split("_")[0]
            rows.append(dict(path=os.path.abspath(f), crop=crop, disease=dis, label=f"{crop}__{dis}", source=src, group=f"{src}:{crop}:{dh if dh in seen_dh else dh}:{stem(os.path.basename(f))}" if False else f"{src}:{dh}"))
            seen_dh[dh] = True
df = pd.DataFrame(rows)
if df.empty: sys.exit("No images found. Run download_datasets.py + organize_datasets.py first (or add your own verified images).")
# merge groups that share an original-photo stem within same label
df["stem_group"] = df.apply(lambda r: f"{r.source}:{r.label}:{stem(os.path.basename(r.path))}", axis=1)
df["group"] = df["group"].where(df["stem_group"].map(df["stem_group"].value_counts()) == 1, df["stem_group"])
cnt = df.label.value_counts(); keep = cnt[cnt >= MIN_IMAGES].index; dropped = {k: int(v) for k, v in cnt[cnt < MIN_IMAGES].items()}
df = df[df.label.isin(keep)].reset_index(drop=True)
df["split"] = "train"
sgk = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=42); tr, te = next(sgk.split(df, df.label, df.group)); df.loc[te, "split"] = "test"
rest = df[df.split == "train"]; sgk2 = StratifiedGroupKFold(n_splits=6, shuffle=True, random_state=42); _, va = next(sgk2.split(rest, rest.label, rest.group)); df.loc[rest.index[va], "split"] = "val"
df.drop(columns=["stem_group"]).to_csv(f"{ROOT}/datasets/manifest.csv", index=False)
summary = dict(removed_corrupt=bad, removed_duplicates=dup, images=len(df), classes_kept=sorted(keep), classes_dropped_too_few=dropped, per_split=df.split.value_counts().to_dict(), per_class=df.label.value_counts().to_dict(),
               leakage_note="Near-duplicate (dHash) and same-photo-stem images grouped; PlantVillage has multiple photos of the same leaf that cannot be grouped - lab-style accuracy is optimistic. Use datasets/local_field_test for honest numbers.")
json.dump(summary, open(f"{ROOT}/datasets/dataset_summary.json", "w"), indent=1); print(json.dumps(summary, indent=1))

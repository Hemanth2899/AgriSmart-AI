"""Maps raw dataset class names -> datasets/disease_images/<crop>/<disease>/ (copy, prefixed by source so splits can be grouped by source).
Only explicit, reviewed mappings are used. Unmapped classes are listed, never guessed. Also writes datasets/organize_report.json."""
import os, shutil, json, glob
ROOT = os.path.join(os.path.dirname(__file__), ".."); RAW = f"{ROOT}/datasets/raw"; OUT = f"{ROOT}/datasets/disease_images"
EXT = (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG")
PV = {"Tomato___Early_blight": ("tomato", "early_blight"), "Tomato___Late_blight": ("tomato", "late_blight"), "Tomato___Leaf_Mold": ("tomato", "leaf_mold"), "Tomato___healthy": ("tomato", "healthy"),
      "Corn_(maize)___Northern_Leaf_Blight": ("maize", "turcicum_leaf_blight"), "Corn_(maize)___Common_rust_": ("maize", "rust"), "Corn_(maize)___healthy": ("maize", "healthy")}
PADDY = {"blast": "blast", "brown_spot": "brown_spot", "bacterial_leaf_blight": "bacterial_leaf_blight", "normal": "healthy",  # extra Paddy Doctor classes kept under their own names:
         "bacterial_leaf_streak": "bacterial_leaf_streak", "bacterial_panicle_blight": "bacterial_panicle_blight", "dead_heart": "dead_heart", "downy_mildew": "downy_mildew", "hispa": "hispa", "tungro": "tungro"}
PDOC = {"Tomato Early blight leaf": ("tomato", "early_blight"), "Tomato leaf late blight": ("tomato", "late_blight"), "Tomato mold leaf": ("tomato", "leaf_mold"), "Corn rust leaf": ("maize", "rust")}
report = {"copied": {}, "unmapped": {}}
def copy_all(files, crop, dis, tag):
    d = f"{OUT}/{crop}/{dis}"; os.makedirs(d, exist_ok=True); n = 0
    for f in files:
        if f.endswith(EXT): shutil.copy2(f, f"{d}/{tag}_{n:06d}_{os.path.basename(f)}"); n += 1
    report["copied"][f"{tag}:{crop}/{dis}"] = report["copied"].get(f"{tag}:{crop}/{dis}", 0) + n
def class_dirs(base): return [(os.path.basename(p), p) for p in sorted(glob.glob(base + "/*")) if os.path.isdir(p)]
pv = glob.glob(f"{RAW}/PlantVillage-Dataset/raw/color")
for name, p in (class_dirs(pv[0]) if pv else []):
    if name in PV: copy_all(glob.glob(p + "/*"), *PV[name], "pv")
    else: report["unmapped"].setdefault("PlantVillage", []).append(name)
for split in ("train", "test"):
    for name, p in class_dirs(f"{RAW}/PlantDoc-Dataset/{split}"):
        if name in PDOC: copy_all(glob.glob(p + "/*"), *PDOC[name], "pdoc")
        else: report["unmapped"].setdefault("PlantDoc", []).append(name)
for base in glob.glob(f"{RAW}/paddy_*/train_images") + glob.glob(f"{RAW}/paddy_doctor_full"):
    for name, p in class_dirs(base):
        if name in PADDY: copy_all(glob.glob(p + "/*"), "paddy", PADDY[name], "paddy")
        else: report["unmapped"].setdefault("Paddy", []).append(name)
for k in report["unmapped"]: report["unmapped"][k] = sorted(set(report["unmapped"][k]))
json.dump(report, open(f"{ROOT}/datasets/organize_report.json", "w"), indent=1)
print(json.dumps(report["copied"], indent=1)); print("Unmapped (review manually):", json.dumps(report["unmapped"])[:1500])
print("NOTE: PlantDoc 'Corn leaf blight' is ambiguous (northern vs southern) and is intentionally NOT mapped.")

"""Downloads the public datasets into datasets/raw/. Needs internet + git (+ kaggle CLI for Paddy). Run:  python ml/download_datasets.py
LICENCES: check each before use/redistribution. PlantVillage: CC0 per the repo; PlantDoc: CC BY 4.0 per the repo; Kaggle datasets: see their pages.
This script does NOT guess licences or URLs it cannot verify - items marked MANUAL need you to download and place files yourself."""
import os, subprocess, sys
RAW = os.path.join(os.path.dirname(__file__), "..", "datasets", "raw"); os.makedirs(RAW, exist_ok=True)
def run(cmd): print(">", " ".join(cmd)); return subprocess.call(cmd) == 0
ok = {}
ok["PlantVillage"] = os.path.isdir(f"{RAW}/PlantVillage-Dataset") or run(["git", "clone", "--depth", "1", "https://github.com/spMohanty/PlantVillage-Dataset", f"{RAW}/PlantVillage-Dataset"])
ok["PlantDoc"] = os.path.isdir(f"{RAW}/PlantDoc-Dataset") or run(["git", "clone", "--depth", "1", "https://github.com/pratikkayal/PlantDoc-Dataset", f"{RAW}/PlantDoc-Dataset"])
pd_dir = f"{RAW}/paddy_kaggle"; os.makedirs(pd_dir, exist_ok=True)
ok["Paddy (Kaggle 'Paddy Doctor' competition: 10 classes, ~10.4k train images)"] = run(["kaggle", "competitions", "download", "-c", "paddy-disease-classification", "-p", pd_dir]) and run(["unzip", "-oq", f"{pd_dir}/paddy-disease-classification.zip", "-d", pd_dir])
print("\n=== SUMMARY ===")
for k, v in ok.items(): print(("OK     " if v else "FAILED ") + k)
print("""
MANUAL / TO VERIFY (not auto-downloaded because no verified direct link was available when this project was generated):
 1. Full Paddy Doctor dataset (paper: Petchiammal et al., 'Paddy Doctor', ~16,225 images) -> find the official release linked from the paper/authors, check licence, unzip into datasets/raw/paddy_doctor_full/<class>/*.jpg
 2. ICAR / Indian rice & maize disease datasets -> search ICAR institute repositories, Krishi Portal, Kaggle, Mendeley Data, Roboflow Universe; confirm licence + labels; place in datasets/raw/icar_<name>/<class>/*.jpg
 3. Rice leaf disease datasets (blast / brown spot / BLB / healthy; sheath blight needs a source that actually has it) -> datasets/raw/rice_extra_<name>/<class>/*.jpg
 4. COTTON, CHILLI, GROUNDNUT, TURMERIC: PlantVillage/PlantDoc contain NONE of these. Source expert-labelled sets (Kaggle/Mendeley/Roboflow/ANGRAU/PJTSAU/KVK) or collect local photos (see docs/LOCAL_DATA_COLLECTION.md).
Then run:  python ml/organize_datasets.py
""")

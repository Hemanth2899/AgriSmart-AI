import os
from classes import TARGET
root = os.path.join(os.path.dirname(__file__), "..", "datasets", "disease_images")
for crop, ds in TARGET.items():
    for d in ds: os.makedirs(os.path.join(root, crop, d), exist_ok=True)
print("Folder structure created at", os.path.abspath(root), "(folders are EMPTY until you run download/organize)")

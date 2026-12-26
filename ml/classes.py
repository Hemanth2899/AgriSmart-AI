"""Target crop/disease classes (folder names under datasets/disease_images/<crop>/<disease>). A class is only TRAINED if it has enough
verified images - train.py drops classes below MIN_IMAGES and records that in model_config.json (unsupported = not claimed)."""
TARGET = {
 "paddy": ["healthy", "blast", "bacterial_leaf_blight", "brown_spot", "sheath_blight"],
 "cotton": ["healthy", "bacterial_blight", "leaf_curl", "wilt"],
 "chilli": ["healthy", "anthracnose", "leaf_curl", "powdery_mildew"],
 "groundnut": ["healthy", "early_leaf_spot", "late_leaf_spot", "rust"],
 "maize": ["healthy", "turcicum_leaf_blight", "maydis_leaf_blight", "rust"],
 "tomato": ["healthy", "early_blight", "late_blight", "leaf_mold"],
 "turmeric": ["healthy", "leaf_blotch", "leaf_spot", "rhizome_rot"],
}
MIN_IMAGES = 150

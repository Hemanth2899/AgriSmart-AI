# Collecting local Telangana / Andhra Pradesh field photos
1. Visit paddy, cotton, chilli, groundnut, maize, tomato, turmeric fields in several mandals and seasons.
2. Photograph one leaf (close) + one whole plant, daylight, varied backgrounds, phone cameras farmers actually use.
3. Have an Agriculture Extension Officer / KVK scientist (or university pathologist) assign the label. Record the label source.
4. Put a SEPARATE test set in `datasets/local_field_test/<crop>__<disease>/*.jpg` (never mix into training). Run `python ml/evaluate.py`.
5. Once you have 150+ images per class from several farms, copy them to `datasets/disease_images/<crop>/<disease>/` with prefix `local_` and re-run prepare/train. Get farmer consent; photos can reveal location.

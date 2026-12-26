# AgriSmart AI – Smart Farming, Better Future.
Flask + SQLAlchemy (MySQL) + TensorFlow/Keras decision-support web app for farmers of Telangana & Andhra Pradesh, fully bilingual (తెలుగు / English).

## READ THIS FIRST – what is and is not in this zip
| Item | Status |
|---|---|
| Frontend (20 pages, Telugu/English switcher, voice in/out, camera upload) | Written |
| Backend: auth (Phone-OTP, Email-OTP, Google), profile, fields, crops, tasks, fertilizer, irrigation, weather, market, chat, notifications, reports/PDF | Written |
| 19 MySQL tables (SQLAlchemy models) | Written |
| ML pipeline: download → organize → validate/dedupe/split → train (baseline CNN + MobileNetV2) → evaluate → predict | Written |
| **Dataset images** | **NOT included.** The zip was built without internet access, and the datasets are many GB with their own licences. `ml/download_datasets.py` fetches PlantVillage, PlantDoc and the Kaggle Paddy Doctor competition set on your machine. |
| **Trained model** (`models/disease_model.keras`) | **NOT included** – it must be trained by you (`ml/train.py`). Until then `/api/disease/predict` returns HTTP 503 "model not trained" instead of guessing. |
| Real SMS / email / Google credentials, data.gov.in key | You must supply (see `.env.example`). Without them OTP only works in clearly-labelled DEV mode. |
| Testing | The code was syntax-checked and the knowledge base/vision helpers unit-run, but **the Flask app itself was not executed end-to-end** in the build environment (no package installs possible). Expect to fix small bugs on first run – run it, click through every page, and read the console. |

## Quick start (development, SQLite – no MySQL needed)
```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt                    # TensorFlow is large; for UI-only work you may skip it
cp .env.example .env                               # keep ALLOW_DEV_OTP=true, APP_ENV=development
python app.py                                      # http://localhost:5000  (tables + fertilizer products auto-created on SQLite)
```
Login → choose Phone → "Send code": a yellow **DEVELOPMENT ONLY** box shows the demo code (no SMS was sent).

## MySQL
```sql
CREATE DATABASE agrismart CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'agri_user'@'localhost' IDENTIFIED BY 'agri_pass'; GRANT ALL ON agrismart.* TO 'agri_user'@'localhost';
```
Set `DATABASE_URL=mysql+pymysql://agri_user:agri_pass@localhost:3306/agrismart?charset=utf8mb4`, then
`flask --app app init-db` (or `flask --app app db init && flask --app app db migrate && flask --app app db upgrade`, then `flask --app app init-db` to seed products).

## Real OTP / Google login
* **SMS**: set `SMS_PROVIDER=msg91` (+`MSG91_AUTHKEY`, `MSG91_TEMPLATE_ID` – India needs a DLT-approved template) or `twilio`. Set `ALLOW_DEV_OTP=false`.
* **Email**: SMTP_* variables (Gmail needs an App Password).
* **Google**: create an OAuth Web client, add `http://localhost:5000` as an authorised JS origin, set `GOOGLE_CLIENT_ID`. The ID token is verified server-side (`google-auth`).
* OTPs are stored only as HMAC hashes, expire in 5 min, max 5 attempts, 30 s resend cooldown, 5 sends/hour/target. Sessions are HttpOnly, SameSite=Lax cookies (Secure in production); all `/api` writes require an `X-Requested-With` header (CSRF defence). Every record query is filtered by `user_id`; foreign IDs return 404.

## Disease AI – step by step
```bash
python ml/make_folders.py          # creates datasets/disease_images/<crop>/<disease>/ (empty)
python ml/download_datasets.py     # PlantVillage + PlantDoc (git) + Paddy Doctor Kaggle set (needs kaggle CLI + API token)
python ml/organize_datasets.py     # explicit, reviewed class mappings only; prints unmapped classes
python ml/prepare_dataset.py       # validate, delete corrupt, dedupe (SHA-256 + dHash), group-aware 70/15/15 split -> datasets/manifest.csv
python ml/train.py --model mobilenet --epochs 12      # use a GPU / Google Colab
python ml/evaluate.py              # accuracy, precision, recall, F1, confusion matrix, per-class, confidence coverage
```
Outputs: `models/disease_model.keras`, `class_labels.json`, `model_config.json`, `training_history.json`, `evaluation_metrics.json`, confusion-matrix PNGs.

### Realistic dataset coverage (verify before claiming support)
| Crop | Public data you can start with | Gap |
|---|---|---|
| Paddy | Kaggle Paddy Doctor (blast, brown spot, bacterial leaf blight, + tungro, hispa, etc.) | **No sheath blight** in that set – find another source. Full 16k-image Paddy Doctor release: get from the paper authors. |
| Tomato | PlantVillage, PlantDoc (early/late blight, leaf mold) | – |
| Maize | PlantVillage (northern leaf blight = Turcicum, common rust) | Maydis (southern) blight needs another source |
| Cotton, Chilli, Groundnut, Turmeric | **None in PlantVillage/PlantDoc** | Source expert-labelled sets (Kaggle/Mendeley/Roboflow, ICAR/ANGRAU/PJTSAU/KVK) or collect local photos (`docs/LOCAL_DATA_COLLECTION.md`) |
`prepare_dataset.py` automatically **drops any class with < 150 images**, so the app never claims a disease it has no data for. ICAR datasets and extra rice sets must be located and licence-checked manually (script prints instructions); I could not verify direct links.

**Honest accuracy warning:** PlantVillage is laboratory-style (plain background, same leaf photographed repeatedly); 99% there does not mean 99% in a farmer's field. Always report results on `datasets/local_field_test/`.

### Unknown / low-confidence handling
Vegetation pre-check (rejects non-plant photos), max-probability, top-2 margin and normalised-entropy thresholds (`models/model_config.json`, tune with your validation data). Status is `likely` / `uncertain` / `unknown`; uncertain results are worded as possibilities, never diagnoses. YOLO localisation is **not implemented** (optional future work). Severity grading is intentionally `null` (no validated severity data).

## Scientific honesty built in
* Soil photo → colour/texture **visual guess only** (flagged low confidence); never outputs N, P, K, pH. Those appear only from OCR/manual entry of a lab/sensor report and are labelled with their source.
* Fertilizer module gives **timing + nutrient focus**, no kg/acre doses (must come from soil test + PJTSAU/ANGRAU/ICAR). Typical durations/stages in `services/knowledge.py` are generic – have an agronomist review them before real use.
* Crop recommendation is a transparent rule-based scorer (season, water, soil, district tradition) – not a trained model.
* Weather: Open-Meteo model forecast (no key), shown with source/time, as probabilities. For official warnings use IMD.
* Market: AGMARKNET via data.gov.in (free key). Without a key, a banner-labelled SAMPLE table is shown and **not** stored or used for prediction. Next-day prediction = Ridge model on stored real history (needs 20+ days), shown as a range. Verify API field names on the data.gov.in console if the response format changes.
* Chatbot: with `ANTHROPIC_API_KEY` it uses an LLM with a strict agronomy system prompt; otherwise a rule-based Telugu/English fallback answers from the app's own data.

## Other notes
* Telugu voice: browser Web Speech API (`te-IN`) – works best in Chrome/Android; TTS needs a Telugu voice installed on the device.
* Telugu in server PDFs: ReportLab cannot shape Telugu conjuncts, so PDFs are English; use **Print / Save as PDF** on the Reports page for a correct Telugu copy.
* Hero photo: add your own licensed `static/img/hero.jpg` (a green gradient shows until you do).
* Tesseract OCR must be installed for soil-report reading (`apt install tesseract-ocr poppler-utils`; Windows: UB-Mannheim build).
* Production: `APP_ENV=production`, strong `SECRET_KEY`, HTTPS, `gunicorn app:app`, move uploads to private object storage.
* Notifications are in-app; SMS/email/push senders plug into `generate_notifications()`.
* Not implemented: YOLO, IMD official feed, farmer-to-expert escalation, admin panel, automated tests, rate limiting beyond OTP.

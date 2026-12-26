# AgriSmart AI – Smart Farming, Better Future

**Live App:** https://agrismart-ai-7ore.onrender.com

A bilingual (**తెలుగు / English**) smart-farming decision-support web application built for farmers of Telangana and Andhra Pradesh using **Flask**, **SQLAlchemy**, **Bootstrap 5**, and **AI Vision / ML**.

---

## Live Deployment & Features

The application is live on Render at **https://agrismart-ai-7ore.onrender.com** *(free-tier instances may take ~30–50 seconds to wake up on the first visit)*.

* **Bilingual & Mobile-Responsive UI:** 20 pages with instant **తెలుగు / English** switching, browser voice input/output (`te-IN`), and mobile-friendly navigation.
* **Farmer Accounts & Farm Management:** Email/Password and Phone-OTP authentication, farmer profiles, field management, crop calendars, tasks, and downloadable reports.
* **Disease Detection:** Supports both a local TensorFlow/Keras model (`models/disease_model.keras`) and an automatic **Gemini / Anthropic Vision API fallback** on lightweight cloud servers, paired with a vegetation pre-check and structured English/Telugu remedies.
* **Live Weather & Farming Alerts:** 5-day forecasts and spray/rain/heat/wind advisories powered by **Open-Meteo** with an automatic **wttr.in** fallback.
* **Soil Health, Fertilizer & Irrigation:** Visual soil hints (clearly separated from lab-tested NPK/pH values), stage-based fertilizer nutrient timing, and irrigation guidance.
* **Crop Recommendation & Market Prices:** Rule-based crop suitability scoring (season, water, soil, district) and AGMARKNET market prices via `data.gov.in` (with clearly labelled sample fallback when no key is configured).
* **AI Agronomy Assistant:** Bilingual Q&A assistant backed by an LLM (`ANTHROPIC_API_KEY` / `GEMINI_API_KEY`) with a built-in rule-based fallback.

---

## Tech Stack
* **Backend:** Python, Flask, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Gunicorn
* **Database:** SQLite (auto-initialized on startup for quick/free deployments) or MySQL (`mysql+pymysql`)
* **Frontend:** HTML5, Bootstrap 5, Custom Responsive CSS, Vanilla JS (`i18n.js`, Web Speech API)
* **AI / ML:** Gemini / Anthropic Vision API, optional TensorFlow/Keras CNN / MobileNetV2 pipeline (`ml/`)

---

## Quick Start (Local Development)

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open **http://localhost:5000** in your browser. Database tables and fertilizer seed data are created automatically on startup.

### Using MySQL (Optional)

```sql
CREATE DATABASE agrismart CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'agri_user'@'localhost' IDENTIFIED BY 'agri_pass';
GRANT ALL ON agrismart.* TO 'agri_user'@'localhost';
```

Set `DATABASE_URL=mysql+pymysql://agri_user:agri_pass@localhost:3306/agrismart?charset=utf8mb4` in `.env`, then run:

```bash
flask --app app init-db
```

---

## Environment Variables (Production / Render)

Configure these in your `.env` file or **Render → Environment**:

| Variable | Purpose |
|---|---|
| `APP_ENV` | Set to `production` on Render |
| `SECRET_KEY` | Strong random secret string (required in production) |
| `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` | Enables AI Vision disease detection & AI Assistant |
| `DATABASE_URL` | Optional MySQL/PostgreSQL connection URL (defaults to SQLite) |
| `DATA_GOV_API_KEY` | Optional `data.gov.in` key for live AGMARKNET mandi prices |
| `SMS_PROVIDER` / `SMTP_*` | Optional MSG91/Twilio SMS or SMTP email for real OTP delivery |

---

## Optional: Training the Local Disease ML Model

If you want to run a local TensorFlow/Keras model instead of the Vision API fallback:

```bash
python ml/make_folders.py
python ml/download_datasets.py
python ml/organize_datasets.py
python ml/prepare_dataset.py
python ml/train.py --model mobilenet --epochs 12
python ml/evaluate.py
```

Outputs are saved to `models/` (`disease_model.keras`, `class_labels.json`, `model_config.json`, and evaluation metrics).

---

## Scientific Honesty & Safety Notes
* **Disease Detection:** Rejects non-plant photos via a vegetation pre-check and labels uncertain results as possibilities rather than confirmed diagnoses.
* **Soil Health:** Photo analysis provides colour/texture hints only; N, P, K, and pH values are only displayed when entered from a lab/sensor report.
* **Fertilizer & Crop Advice:** Provides stage-based nutrient focus and timing rather than blind kg/acre doses—always confirm with local soil tests and PJTSAU/ANGRAU/ICAR guidelines.
* **Weather:** Forecasts are model probabilities; check **IMD (`mausam.imd.gov.in`)** for official severe-weather warnings.
* **PDF Reports:** Server-generated PDFs are in English; use **Print → Save as PDF** on the Reports page for properly shaped Telugu text.

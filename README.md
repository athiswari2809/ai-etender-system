# AI-Based E-Tender Management System

A full-stack web app that digitizes government procurement with **AI bid recommendation** and **automatic fraud detection**.

**Stack:** Python Flask · SQLite (SQLAlchemy) · Scikit-learn · ReportLab · HTML / CSS / JavaScript (no Jinja templates) · Plotly.js

## Features
- Admin and Vendor roles with session-based login
- Vendor registration with GST / PAN / License upload and admin document verification
- Admin creates, approves and closes tenders; expired tenders auto-close
- Live countdown timer for every tender
- AI bid suggestion (Linear Regression + StandardScaler) with confidence range
- Fraud detection: duplicate bids and vendor collusion (bids within 0.5%)
- Fraud Alerts dashboard with manual add / delete
- Analytics chart and downloadable PDF report

## Run locally
```bash
git clone <your-repo-url>
cd <repo-folder>
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

Optional demo data (vendors, tenders, bids, fraud cases):
```bash
python add_demo_data.py
```

## Login
| Role | Username | Password |
|---|---|---|
| Admin | admin | admin123 |
| Vendor | register first, then admin approves | |

Demo vendors (after `add_demo_data.py`): `abc_vendor`, `xyz_vendor`, `pqr_vendor` / `vendor123`

## Structure
```
app.py                  Flask REST API + page routes
ml/bid_model.py         recommend_bid() and detect_fraud()
add_demo_data.py        optional demo data loader
static/pages/           home, login, register, admin, vendor (pure HTML/JS)
static/css/style.css    shared theme
static/uploads/         uploaded documents (git-ignored)
```

## How fraud detection works
After every bid, `run_fraud_check()` calls `detect_fraud()`:
1. **Duplicate bid** – same vendor and same tender appears twice
2. **Collusion** – two different vendors on one tender with `|a-b| / max(a,b) < 0.005`

Flagged bids get `is_fraud = True` and a row in `fraud_alerts`, shown on the admin dashboard.

## Note
Passwords are stored in plain text for demo purposes. Use hashing (bcrypt / werkzeug.security) for production.

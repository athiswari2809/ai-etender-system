"""
app.py - AI-Based E-Tender Management System
Pure REST API — No Jinja Templates — Frontend: Plain HTML/CSS/JS
"""

import os, sys, io, json, time, datetime
from functools import wraps
from flask import Flask, request, send_file, jsonify, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "ml"))
from bid_model import recommend_bid, detect_fraud, train_model

# ── App Config ────────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="static")
app.secret_key = "etender_secret_key_2024"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///etender.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "static", "uploads")
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "png", "jpg", "jpeg"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db = SQLAlchemy(app)

# ── CORS ──────────────────────────────────────────────────────────────────────
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]      = "*"
    response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Access-Control-Allow-Headers"]     = "Content-Type"
    response.headers["Access-Control-Allow-Methods"]     = "GET,POST,OPTIONS"
    return response

# ── Models ────────────────────────────────────────────────────────────────────
class Admin(db.Model):
    __tablename__ = "admins"
    id       = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(255))

class Vendor(db.Model):
    __tablename__ = "vendors"
    id           = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(150))
    email        = db.Column(db.String(150), unique=True)
    phone        = db.Column(db.String(20))
    username     = db.Column(db.String(100), unique=True)
    password     = db.Column(db.String(255))
    gst_doc      = db.Column(db.String(255))
    pan_doc      = db.Column(db.String(255))
    license_doc  = db.Column(db.String(255))
    doc_status   = db.Column(db.String(50), default="Pending")
    status       = db.Column(db.String(50), default="Pending")
    created_at   = db.Column(db.DateTime, default=datetime.datetime.utcnow)

class Tender(db.Model):
    __tablename__ = "tenders"
    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(200))
    description = db.Column(db.Text)
    budget      = db.Column(db.Float)
    deadline    = db.Column(db.DateTime)
    status      = db.Column(db.String(50), default="Open")
    created_at  = db.Column(db.DateTime, default=datetime.datetime.utcnow)

class Bid(db.Model):
    __tablename__ = "bids"
    id          = db.Column(db.Integer, primary_key=True)
    vendor_id   = db.Column(db.Integer, db.ForeignKey("vendors.id"))
    vendor_name = db.Column(db.String(150))
    tender_id   = db.Column(db.Integer, db.ForeignKey("tenders.id"))
    tender_name = db.Column(db.String(200))
    bid_amount  = db.Column(db.Float)
    document    = db.Column(db.String(255))
    is_fraud    = db.Column(db.Boolean, default=False)
    created_at  = db.Column(db.DateTime, default=datetime.datetime.utcnow)

class FraudAlert(db.Model):
    __tablename__ = "fraud_alerts"
    id          = db.Column(db.Integer, primary_key=True)
    vendor_id   = db.Column(db.Integer)
    tender_id   = db.Column(db.Integer)
    reason      = db.Column(db.Text)
    detected_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

# ── DB Init ───────────────────────────────────────────────────────────────────
with app.app_context():
    db.create_all()
    if not Admin.query.filter_by(username="admin").first():
        db.session.add(Admin(username="admin", password="admin123"))
        db.session.commit()
    try: train_model()
    except: pass

# ── Helpers ───────────────────────────────────────────────────────────────────
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def save_upload(file_obj):
    if file_obj and file_obj.filename and allowed_file(file_obj.filename):
        fname = str(int(time.time())) + "_" + secure_filename(file_obj.filename)
        file_obj.save(os.path.join(app.config["UPLOAD_FOLDER"], fname))
        return fname
    return None

def admin_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if session.get("role") != "admin":
            return jsonify({"error": "Admin login required"}), 401
        return f(*a, **kw)
    return dec

def vendor_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if session.get("role") != "vendor":
            return jsonify({"error": "Vendor login required"}), 401
        return f(*a, **kw)
    return dec

def run_fraud_check():
    bids = Bid.query.all()
    bid_data = [{"vendor_id": b.vendor_id, "tender_id": b.tender_id,
                 "bid_amount": b.bid_amount, "vendor_name": b.vendor_name} for b in bids]
    alerts = detect_fraud(bid_data)
    for alert in alerts:
        bid = Bid.query.filter_by(vendor_id=alert["vendor_id"], tender_id=alert["tender_id"]).first()
        if bid: bid.is_fraud = True
        if not FraudAlert.query.filter_by(vendor_id=alert["vendor_id"], tender_id=alert["tender_id"]).first():
            db.session.add(FraudAlert(vendor_id=alert["vendor_id"],
                                      tender_id=alert["tender_id"],
                                      reason=alert["reason"]))
    db.session.commit()

@app.before_request
def auto_close_tenders():
    now = datetime.datetime.utcnow()
    expired = Tender.query.filter(Tender.deadline < now, Tender.status == "Open").all()
    for t in expired:
        t.status = "Closed"
    if expired:
        db.session.commit()

# ── Serve HTML Pages ──────────────────────────────────────────────────────────
@app.route("/")
def home():
    return send_from_directory("static/pages", "home.html")

@app.route("/login")
def login_page():
    return send_from_directory("static/pages", "index.html")

@app.route("/register")
def register_page():
    return send_from_directory("static/pages", "register.html")

@app.route("/admin-dashboard")
def admin_page():
    return send_from_directory("static/pages", "admin.html")

@app.route("/vendor-dashboard")
def vendor_page():
    return send_from_directory("static/pages", "vendor.html")

# ── Auth APIs ─────────────────────────────────────────────────────────────────
@app.route("/api/login", methods=["POST"])
def api_login():
    data     = request.get_json()
    username = data.get("username", "")
    password = data.get("password", "")
    role     = data.get("role", "")

    if role == "admin":
        admin = Admin.query.filter_by(username=username, password=password).first()
        if admin:
            session["role"]     = "admin"
            session["user_id"]  = admin.id
            session["username"] = admin.username
            return jsonify({"success": True, "redirect": "/admin-dashboard"})
        return jsonify({"success": False, "message": "Invalid admin credentials"}), 401

    elif role == "vendor":
        vendor = Vendor.query.filter_by(username=username, password=password).first()
        if not vendor:
            return jsonify({"success": False, "message": "Invalid credentials"}), 401
        if vendor.status != "Approved":
            return jsonify({"success": False, "message": "Account pending admin approval"}), 403
        session["role"]     = "vendor"
        session["user_id"]  = vendor.id
        session["username"] = vendor.username
        session["company"]  = vendor.company_name
        return jsonify({"success": True, "redirect": "/vendor-dashboard"})

    return jsonify({"success": False, "message": "Invalid role"}), 400

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True})

@app.route("/api/register", methods=["POST"])
def api_register():
    company_name = request.form.get("company_name", "")
    email        = request.form.get("email", "")
    phone        = request.form.get("phone", "")
    username     = request.form.get("username", "")
    password     = request.form.get("password", "")

    if not all([company_name, email, username, password]):
        return jsonify({"success": False, "message": "All fields are required"}), 400

    if Vendor.query.filter_by(username=username).first():
        return jsonify({"success": False, "message": "Username already exists"}), 400

    if Vendor.query.filter_by(email=email).first():
        return jsonify({"success": False, "message": "Email already registered"}), 400

    gst = save_upload(request.files.get("gst_doc"))
    pan = save_upload(request.files.get("pan_doc"))
    lic = save_upload(request.files.get("license_doc"))

    vendor = Vendor(company_name=company_name, email=email, phone=phone,
                    username=username, password=password,
                    gst_doc=gst, pan_doc=pan, license_doc=lic,
                    doc_status="Pending", status="Pending")
    db.session.add(vendor)
    db.session.commit()
    return jsonify({"success": True, "message": "Registration successful! Awaiting admin approval."})

@app.route("/api/session")
def get_session():
    return jsonify({
        "role":     session.get("role"),
        "user_id":  session.get("user_id"),
        "username": session.get("username"),
        "company":  session.get("company"),
    })

# ── Admin APIs ────────────────────────────────────────────────────────────────
@app.route("/api/admin/stats")
@admin_required
def admin_stats():
    return jsonify({
        "total_vendors":   Vendor.query.count(),
        "pending_vendors": Vendor.query.filter_by(status="Pending").count(),
        "total_tenders":   Tender.query.count(),
        "open_tenders":    Tender.query.filter_by(status="Open").count(),
        "total_bids":      Bid.query.count(),
        "fraud_count":     FraudAlert.query.count(),
    })

@app.route("/api/admin/vendors")
@admin_required
def admin_vendors():
    vendors = Vendor.query.order_by(Vendor.created_at.desc()).all()
    return jsonify([{
        "id": v.id, "company_name": v.company_name, "email": v.email,
        "phone": v.phone, "username": v.username,
        "gst_doc": v.gst_doc, "pan_doc": v.pan_doc, "license_doc": v.license_doc,
        "doc_status": v.doc_status, "status": v.status,
        "created_at": v.created_at.strftime("%d %b %Y")
    } for v in vendors])

@app.route("/api/admin/approve_vendor/<int:vid>", methods=["POST"])
@admin_required
def approve_vendor(vid):
    v = Vendor.query.get_or_404(vid)
    v.status = "Approved"
    db.session.commit()
    return jsonify({"success": True, "message": f"Vendor '{v.company_name}' approved."})

@app.route("/api/admin/reject_vendor/<int:vid>", methods=["POST"])
@admin_required
def reject_vendor(vid):
    v = Vendor.query.get_or_404(vid)
    v.status = "Rejected"
    db.session.commit()
    return jsonify({"success": True, "message": f"Vendor '{v.company_name}' rejected."})

@app.route("/api/admin/approve_docs/<int:vid>", methods=["POST"])
@admin_required
def approve_docs(vid):
    v = Vendor.query.get_or_404(vid)
    v.doc_status = "Approved"
    db.session.commit()
    return jsonify({"success": True, "message": "Documents approved."})

@app.route("/api/admin/tenders")
@admin_required
def admin_tenders():
    tenders = Tender.query.order_by(Tender.created_at.desc()).all()
    return jsonify([{
        "id": t.id, "name": t.name, "description": t.description,
        "budget": t.budget, "status": t.status,
        "deadline":    t.deadline.strftime("%d %b %Y %H:%M"),
        "deadline_ts": int(t.deadline.timestamp() * 1000),
        "bid_count":   Bid.query.filter_by(tender_id=t.id).count()
    } for t in tenders])

@app.route("/api/admin/create_tender", methods=["POST"])
@admin_required
def create_tender():
    data     = request.get_json()
    deadline = datetime.datetime.strptime(data["deadline"], "%Y-%m-%dT%H:%M")
    tender   = Tender(name=data["name"], description=data.get("description", ""),
                      budget=float(data["budget"]), deadline=deadline, status="Open")
    db.session.add(tender)
    db.session.commit()
    return jsonify({"success": True, "message": "Tender created successfully."})

@app.route("/api/admin/update_tender/<int:tid>/<status>", methods=["POST"])
@admin_required
def update_tender(tid, status):
    t = Tender.query.get_or_404(tid)
    t.status = status
    db.session.commit()
    return jsonify({"success": True, "message": f"Tender status updated to {status}."})

@app.route("/api/admin/bids")
@admin_required
def admin_bids():
    bids = Bid.query.order_by(Bid.created_at.desc()).all()
    return jsonify([{
        "id": b.id, "vendor_name": b.vendor_name, "tender_name": b.tender_name,
        "bid_amount": b.bid_amount, "document": b.document,
        "is_fraud": b.is_fraud, "created_at": b.created_at.strftime("%d %b %Y")
    } for b in bids])

@app.route("/api/admin/fraud_alerts")
@admin_required
def fraud_alerts():
    alerts = FraudAlert.query.order_by(FraudAlert.detected_at.desc()).all()
    return jsonify([{
        "id": a.id, "vendor_id": a.vendor_id, "tender_id": a.tender_id,
        "reason": a.reason, "detected_at": a.detected_at.strftime("%d %b %Y %H:%M")
    } for a in alerts])

@app.route("/api/admin/ai_recommend/<int:tid>")
@admin_required
def ai_recommend(tid):
    tender      = Tender.query.get_or_404(tid)
    num_bidders = Bid.query.filter_by(tender_id=tid).count()
    result      = recommend_bid(tender.budget or 1000000, max(num_bidders, 1))
    run_fraud_check()
    bids = Bid.query.filter_by(tender_id=tid).order_by(Bid.bid_amount).all()
    return jsonify({
        "tender": {"id": tender.id, "name": tender.name,
                   "budget": tender.budget, "status": tender.status,
                   "deadline": tender.deadline.strftime("%d %b %Y")},
        "result": result,
        "bids": [{"vendor_name": b.vendor_name, "bid_amount": b.bid_amount,
                  "is_fraud": b.is_fraud} for b in bids]
    })

@app.route("/api/admin/download_report")
@admin_required
def download_report():
    buf  = io.BytesIO()
    c    = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18)
    c.drawString(160, h - 60, "AI E-Tender Management System")
    c.setFont("Helvetica", 11)
    c.drawString(220, h - 82, "Official Tender Report")
    y = h - 120
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "TENDERS"); y -= 18
    c.setFont("Helvetica", 10)
    for t in Tender.query.all():
        if y < 80: c.showPage(); y = h - 60
        c.drawString(50, y, f"[{t.id}] {t.name} | Rs.{t.budget:,.0f} | {t.status} | {t.deadline.strftime('%d %b %Y')}"); y -= 16
    y -= 16
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "BIDS"); y -= 18
    c.setFont("Helvetica", 10)
    for b in Bid.query.all():
        if y < 80: c.showPage(); y = h - 60
        fraud = " [FRAUD]" if b.is_fraud else ""
        c.drawString(50, y, f"{b.vendor_name} -> {b.tender_name}  Rs.{b.bid_amount:,.0f}{fraud}"); y -= 16
    c.save()
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="tender_report.pdf",
                     mimetype="application/pdf")

@app.route("/api/admin/add_fraud_alert", methods=["POST"])
@admin_required
def add_fraud_alert():
    data        = request.get_json()
    vendor_name = data.get("vendor_name", "").strip()
    tender_name = data.get("tender_name", "").strip()
    reason      = data.get("reason", "").strip()
    fraud_type  = data.get("fraud_type", "Manual Entry")
    if not vendor_name or not tender_name or not reason:
        return jsonify({"success": False, "message": "All fields are required"}), 400
    alert = FraudAlert(vendor_id=0, tender_id=0,
                       reason=f"[{fraud_type}] Vendor: {vendor_name} | Tender: {tender_name} | {reason}")
    db.session.add(alert)
    db.session.commit()
    return jsonify({"success": True, "message": "Fraud alert added successfully!"})

@app.route("/api/admin/delete_fraud_alert/<int:aid>", methods=["POST"])
@admin_required
def delete_fraud_alert(aid):
    alert = FraudAlert.query.get_or_404(aid)
    db.session.delete(alert)
    db.session.commit()
    return jsonify({"success": True, "message": "Alert deleted."})

# ── Vendor APIs ───────────────────────────────────────────────────────────────
@app.route("/api/vendor/profile")
@vendor_required
def vendor_profile():
    v = Vendor.query.get(session["user_id"])
    return jsonify({
        "id": v.id, "company_name": v.company_name, "email": v.email,
        "phone": v.phone, "username": v.username,
        "doc_status": v.doc_status, "status": v.status
    })

@app.route("/api/vendor/tenders")
@vendor_required
def vendor_tenders():
    tenders = Tender.query.filter_by(status="Open").order_by(Tender.deadline).all()
    my_bid_ids = [b.tender_id for b in Bid.query.filter_by(vendor_id=session["user_id"]).all()]
    return jsonify([{
        "id": t.id, "name": t.name, "description": t.description,
        "budget": t.budget, "status": t.status,
        "deadline":    t.deadline.strftime("%d %b %Y %H:%M"),
        "deadline_ts": int(t.deadline.timestamp() * 1000),
        "already_bid": t.id in my_bid_ids
    } for t in tenders])

@app.route("/api/vendor/submit_bid", methods=["POST"])
@vendor_required
def submit_bid():
    vendor_id  = session["user_id"]
    tender_id  = int(request.form.get("tender_id", 0))
    bid_amount = float(request.form.get("bid_amount", 0))

    if bid_amount <= 0:
        return jsonify({"success": False, "message": "Invalid bid amount"}), 400

    tender = Tender.query.get_or_404(tender_id)
    vendor = Vendor.query.get(vendor_id)

    if Bid.query.filter_by(vendor_id=vendor_id, tender_id=tender_id).first():
        return jsonify({"success": False, "message": "You already submitted a bid for this tender."}), 400

    doc_file = save_upload(request.files.get("document"))
    bid = Bid(vendor_id=vendor_id, vendor_name=vendor.company_name,
              tender_id=tender_id, tender_name=tender.name,
              bid_amount=bid_amount, document=doc_file)
    db.session.add(bid)
    db.session.commit()
    run_fraud_check()
    return jsonify({"success": True, "message": "Bid submitted successfully!"})

@app.route("/api/vendor/my_bids")
@vendor_required
def my_bids():
    bids = Bid.query.filter_by(vendor_id=session["user_id"]).order_by(Bid.created_at.desc()).all()
    return jsonify([{
        "id": b.id, "tender_name": b.tender_name, "bid_amount": b.bid_amount,
        "document": b.document, "is_fraud": b.is_fraud,
        "created_at": b.created_at.strftime("%d %b %Y")
    } for b in bids])

@app.route("/api/vendor/ai_suggest/<int:tid>")
@vendor_required
def vendor_ai_suggest(tid):
    tender      = Tender.query.get_or_404(tid)
    num_bidders = Bid.query.filter_by(tender_id=tid).count()
    return jsonify(recommend_bid(tender.budget or 1000000, max(num_bidders, 1)))

# ── Run ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)

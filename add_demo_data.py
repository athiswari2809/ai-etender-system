"""
add_demo_data.py
Run this once to populate fraud demo data:
  python add_demo_data.py
"""
import sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ml'))

from app import app, db, Vendor, Tender, Bid, FraudAlert
from bid_model import detect_fraud

with app.app_context():

    # ── Clear old demo data ──────────────────────────────
    print("Clearing old data...")
    FraudAlert.query.delete()
    Bid.query.delete()
    Tender.query.delete()
    Vendor.query.filter(Vendor.username != 'admin').delete()
    db.session.commit()

    # ── Create Demo Vendors ──────────────────────────────
    print("Creating vendors...")
    vendors = [
        Vendor(company_name="ABC Constructions Pvt Ltd",
               email="abc@gmail.com", phone="9876543210",
               username="abc_vendor", password="vendor123",
               doc_status="Approved", status="Approved"),

        Vendor(company_name="XYZ Infrastructure Ltd",
               email="xyz@gmail.com", phone="9876543211",
               username="xyz_vendor", password="vendor123",
               doc_status="Approved", status="Approved"),

        Vendor(company_name="PQR Solar Solutions",
               email="pqr@gmail.com", phone="9876543212",
               username="pqr_vendor", password="vendor123",
               doc_status="Approved", status="Approved"),

        Vendor(company_name="LMN Roads & Bridges",
               email="lmn@gmail.com", phone="9876543213",
               username="lmn_vendor", password="vendor123",
               doc_status="Pending", status="Pending"),
    ]
    for v in vendors:
        db.session.add(v)
    db.session.commit()
    print(f"  ✅ {len(vendors)} vendors created")

    # ── Create Demo Tenders ──────────────────────────────
    print("Creating tenders...")
    tenders = [
        Tender(name="Road Construction Phase 1",
               description="National Highway extension 50km",
               budget=5000000,
               deadline=datetime.datetime.utcnow() + datetime.timedelta(days=10),
               status="Open"),

        Tender(name="Solar Panel Installation",
               description="500 panels on government buildings",
               budget=2000000,
               deadline=datetime.datetime.utcnow() + datetime.timedelta(days=7),
               status="Open"),

        Tender(name="Smart City Water Pipeline",
               description="Underground pipeline 20km urban area",
               budget=3000000,
               deadline=datetime.datetime.utcnow() + datetime.timedelta(days=5),
               status="Open"),

        Tender(name="School Building Renovation",
               description="Renovation of 10 government schools",
               budget=1500000,
               deadline=datetime.datetime.utcnow() + datetime.timedelta(days=3),
               status="Open"),
    ]
    for t in tenders:
        db.session.add(t)
    db.session.commit()
    print(f"  ✅ {len(tenders)} tenders created")

    # Reload with IDs
    v1, v2, v3, v4 = Vendor.query.filter(Vendor.username != 'admin').order_by(Vendor.id).all()
    t1, t2, t3, t4 = Tender.query.order_by(Tender.id).all()

    # ── Create Demo Bids ─────────────────────────────────
    print("Creating bids...")
    bids = [
        # ── Tender 1: Road Construction ──────────────────
        # Normal bid
        Bid(vendor_id=v1.id, vendor_name=v1.company_name,
            tender_id=t1.id, tender_name=t1.name,
            bid_amount=4200000),

        # FRAUD TYPE 1: Duplicate bid — same vendor (v1) bids again
        Bid(vendor_id=v1.id, vendor_name=v1.company_name,
            tender_id=t1.id, tender_name=t1.name,
            bid_amount=3900000),

        # Normal bid from v2
        Bid(vendor_id=v2.id, vendor_name=v2.company_name,
            tender_id=t1.id, tender_name=t1.name,
            bid_amount=4500000),

        # ── Tender 2: Solar Panel ────────────────────────
        # FRAUD TYPE 2: Collusion — v2 and v3 submit nearly same amount
        Bid(vendor_id=v2.id, vendor_name=v2.company_name,
            tender_id=t2.id, tender_name=t2.name,
            bid_amount=1500000),

        Bid(vendor_id=v3.id, vendor_name=v3.company_name,
            tender_id=t2.id, tender_name=t2.name,
            bid_amount=1500750),   # Only 0.05% difference → COLLUSION!

        # ── Tender 3: Water Pipeline ─────────────────────
        # Normal bids
        Bid(vendor_id=v1.id, vendor_name=v1.company_name,
            tender_id=t3.id, tender_name=t3.name,
            bid_amount=2700000),

        Bid(vendor_id=v3.id, vendor_name=v3.company_name,
            tender_id=t3.id, tender_name=t3.name,
            bid_amount=2850000),

        # FRAUD TYPE 2: Another collusion on t3
        Bid(vendor_id=v2.id, vendor_name=v2.company_name,
            tender_id=t3.id, tender_name=t3.name,
            bid_amount=2700800),   # 0.03% from v1 → COLLUSION!

        # ── Tender 4: School Renovation ──────────────────
        Bid(vendor_id=v4.id, vendor_name=v4.company_name,
            tender_id=t4.id, tender_name=t4.name,
            bid_amount=1300000),

        Bid(vendor_id=v2.id, vendor_name=v2.company_name,
            tender_id=t4.id, tender_name=t4.name,
            bid_amount=1250000),
    ]
    for b in bids:
        db.session.add(b)
    db.session.commit()
    print(f"  ✅ {len(bids)} bids created")

    # ── Run Fraud Detection ───────────────────────────────
    print("Running fraud detection...")
    all_bids = Bid.query.all()
    bid_data = [{"vendor_id": b.vendor_id, "tender_id": b.tender_id,
                 "bid_amount": b.bid_amount, "vendor_name": b.vendor_name}
                for b in all_bids]

    alerts = detect_fraud(bid_data)

    for alert in alerts:
        # Mark bid as fraud
        bid = Bid.query.filter_by(
            vendor_id=alert["vendor_id"],
            tender_id=alert["tender_id"]
        ).first()
        if bid:
            bid.is_fraud = True

        # Save alert if not exists
        if not FraudAlert.query.filter_by(
            vendor_id=alert["vendor_id"],
            tender_id=alert["tender_id"]
        ).first():
            db.session.add(FraudAlert(
                vendor_id=alert["vendor_id"],
                tender_id=alert["tender_id"],
                reason=alert["reason"]
            ))

    db.session.commit()

    # ── Print Summary ─────────────────────────────────────
    print("\n" + "="*55)
    print("✅  DEMO DATA LOADED SUCCESSFULLY!")
    print("="*55)
    print(f"  Vendors  : {Vendor.query.count()}")
    print(f"  Tenders  : {Tender.query.count()}")
    print(f"  Bids     : {Bid.query.count()}")
    print(f"  Frauds   : {FraudAlert.query.count()}")
    print("="*55)
    print("\n📋 FRAUD ALERTS DETECTED:")
    for a in FraudAlert.query.all():
        print(f"\n  🚨 Alert #{a.id}")
        print(f"     Vendor ID : {a.vendor_id}")
        print(f"     Tender ID : {a.tender_id}")
        print(f"     Reason    : {a.reason}")
    print("\n" + "="*55)
    print("🔑 LOGIN CREDENTIALS:")
    print("   Admin  → admin / admin123")
    print("   Vendor → abc_vendor / vendor123")
    print("   Vendor → xyz_vendor / vendor123")
    print("   Vendor → pqr_vendor / vendor123")
    print("="*55)
    print("\n▶  Run: python app.py")
    print("   Open: http://localhost:5000\n")

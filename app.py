"""Internet Service Provider Automation System
Flask + SQLite app: plans, customers, billing, support tickets,
speed test and network diagnostics.
"""
import os
import socket
import time
from datetime import date, timedelta

from flask import Flask, Response, flash, jsonify, redirect, render_template, request, url_for
from flask_sqlalchemy import SQLAlchemy

from trains import get_live_status

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-me-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///isp.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


# ----------------------------- Models -----------------------------
class Plan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    speed_mbps = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    data_limit_gb = db.Column(db.Integer, nullable=True)  # None = unlimited


class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.String(200))
    created = db.Column(db.Date, default=date.today)
    subscriptions = db.relationship("Subscription", backref="customer", lazy=True)
    tickets = db.relationship("Ticket", backref="customer", lazy=True)


class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"), nullable=False)
    plan_id = db.Column(db.Integer, db.ForeignKey("plan.id"), nullable=False)
    status = db.Column(db.String(20), default="active")  # active / cancelled
    start_date = db.Column(db.Date, default=date.today)
    plan = db.relationship("Plan")
    invoices = db.relationship("Invoice", backref="subscription", lazy=True)


class Invoice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subscription_id = db.Column(db.Integer, db.ForeignKey("subscription.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    issue_date = db.Column(db.Date, default=date.today)
    due_date = db.Column(db.Date)
    status = db.Column(db.String(20), default="unpaid")  # unpaid / paid


class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(20), default="open")  # open / resolved
    created = db.Column(db.Date, default=date.today)


class SpeedResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    download_mbps = db.Column(db.Float)
    latency_ms = db.Column(db.Float)
    created = db.Column(db.DateTime, server_default=db.func.now())


def seed():
    if Plan.query.count() == 0:
        db.session.add_all([
            Plan(name="Basic", speed_mbps=50, price=299, data_limit_gb=300),
            Plan(name="Standard", speed_mbps=100, price=499, data_limit_gb=800),
            Plan(name="Premium", speed_mbps=300, price=799, data_limit_gb=None),
            Plan(name="Ultra", speed_mbps=1000, price=1499, data_limit_gb=None),
        ])
        db.session.commit()


# ----------------------------- Dashboard -----------------------------
@app.route("/")
def dashboard():
    stats = {
        "customers": Customer.query.count(),
        "active_subs": Subscription.query.filter_by(status="active").count(),
        "open_tickets": Ticket.query.filter_by(status="open").count(),
        "unpaid": db.session.query(db.func.coalesce(db.func.sum(Invoice.amount), 0))
        .filter_by(status="unpaid").scalar(),
        "revenue": db.session.query(db.func.coalesce(db.func.sum(Invoice.amount), 0))
        .filter_by(status="paid").scalar(),
    }
    last_speed = SpeedResult.query.order_by(SpeedResult.id.desc()).first()
    return render_template("dashboard.html", stats=stats, last_speed=last_speed)


# ----------------------------- Plans & Customers -----------------------------
@app.route("/plans")
def plans():
    return render_template("plans.html", plans=Plan.query.order_by(Plan.price).all())


@app.route("/customers")
def customers():
    return render_template("customers.html", customers=Customer.query.order_by(Customer.id.desc()).all())


@app.route("/subscribe", methods=["GET", "POST"])
def subscribe():
    plans_ = Plan.query.order_by(Plan.price).all()
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        customer = Customer.query.filter_by(email=email).first()
        if not customer:
            customer = Customer(
                name=request.form["name"].strip(),
                email=email,
                phone=request.form.get("phone", "").strip(),
                address=request.form.get("address", "").strip(),
            )
            db.session.add(customer)
            db.session.flush()
        plan = db.get_or_404(Plan, int(request.form["plan_id"]))
        sub = Subscription(customer_id=customer.id, plan_id=plan.id)
        db.session.add(sub)
        db.session.flush()
        db.session.add(Invoice(
            subscription_id=sub.id, amount=plan.price,
            due_date=date.today() + timedelta(days=15),
        ))
        db.session.commit()
        flash(f"{customer.name} subscribed to {plan.name}. First invoice generated.", "ok")
        return redirect(url_for("customers"))
    return render_template("subscribe.html", plans=plans_)


@app.route("/subscription/<int:sid>/cancel", methods=["POST"])
def cancel_subscription(sid):
    sub = db.get_or_404(Subscription, sid)
    sub.status = "cancelled"
    db.session.commit()
    flash("Subscription cancelled.", "ok")
    return redirect(url_for("customers"))


# ----------------------------- Billing -----------------------------
@app.route("/billing")
def billing():
    invoices = Invoice.query.order_by(Invoice.id.desc()).all()
    return render_template("billing.html", invoices=invoices)


@app.route("/billing/generate", methods=["POST"])
def generate_invoices():
    """Automation: create this month's invoice for every active subscription."""
    today = date.today()
    created = 0
    for sub in Subscription.query.filter_by(status="active").all():
        already = any(
            i.issue_date.year == today.year and i.issue_date.month == today.month
            for i in sub.invoices
        )
        if not already:
            db.session.add(Invoice(
                subscription_id=sub.id, amount=sub.plan.price,
                due_date=today + timedelta(days=15),
            ))
            created += 1
    db.session.commit()
    flash(f"{created} invoice(s) generated.", "ok")
    return redirect(url_for("billing"))


@app.route("/billing/<int:iid>/pay", methods=["POST"])
def pay_invoice(iid):
    inv = db.get_or_404(Invoice, iid)
    inv.status = "paid"
    db.session.commit()
    flash(f"Invoice #{inv.id} marked as paid.", "ok")
    return redirect(url_for("billing"))


# ----------------------------- Technical Support -----------------------------
@app.route("/support", methods=["GET", "POST"])
def support():
    if request.method == "POST":
        db.session.add(Ticket(
            customer_id=int(request.form["customer_id"]),
            subject=request.form["subject"].strip(),
            description=request.form.get("description", "").strip(),
        ))
        db.session.commit()
        flash("Support ticket created.", "ok")
        return redirect(url_for("support"))
    return render_template(
        "support.html",
        tickets=Ticket.query.order_by(Ticket.id.desc()).all(),
        customers=Customer.query.order_by(Customer.name).all(),
    )


@app.route("/support/<int:tid>/resolve", methods=["POST"])
def resolve_ticket(tid):
    t = db.get_or_404(Ticket, tid)
    t.status = "resolved"
    db.session.commit()
    flash(f"Ticket #{t.id} resolved.", "ok")
    return redirect(url_for("support"))


# ----------------------------- Speed Test -----------------------------
@app.route("/speedtest")
def speedtest():
    history = SpeedResult.query.order_by(SpeedResult.id.desc()).limit(10).all()
    return render_template("speedtest.html", history=history)


@app.route("/speedtest/payload")
def speedtest_payload():
    size_mb = min(int(request.args.get("mb", 5)), 20)
    return Response(os.urandom(size_mb * 1024 * 1024), mimetype="application/octet-stream",
                    headers={"Cache-Control": "no-store"})


@app.route("/speedtest/ping")
def speedtest_ping():
    return jsonify(ok=True)


@app.route("/speedtest/save", methods=["POST"])
def speedtest_save():
    data = request.get_json(force=True)
    db.session.add(SpeedResult(
        download_mbps=round(float(data["download"]), 2),
        latency_ms=round(float(data["latency"]), 1),
    ))
    db.session.commit()
    return jsonify(saved=True)


# ----------------------------- Network Test -----------------------------
TARGETS = [("Google DNS", "8.8.8.8", 53), ("Cloudflare DNS", "1.1.1.1", 53),
           ("Google Web", "google.com", 443), ("GitHub", "github.com", 443)]


@app.route("/network", methods=["GET", "POST"])
def network():
    results = None
    if request.method == "POST":
        results = []
        for label, host, port in TARGETS:
            start = time.perf_counter()
            try:
                with socket.create_connection((host, port), timeout=3):
                    ms = round((time.perf_counter() - start) * 1000, 1)
                    results.append({"label": label, "host": host, "ok": True, "ms": ms})
            except OSError:
                results.append({"label": label, "host": host, "ok": False, "ms": None})
    return render_template("network.html", results=results)


# ----------------------------- Train Live Status -----------------------------
@app.route("/train")
def train():
    train_no = request.args.get("train_no", "").strip()
    status = error = None
    if train_no:
        try:
            status = get_live_status(train_no)
            if not status["stations"]:
                status, error = None, "No data returned for that train."
        except Exception as exc:  # network / API / parsing problems
            error = f"Could not fetch live status: {exc}"
    return render_template("train.html", train_no=train_no, status=status, error=error)


with app.app_context():
    db.create_all()
    seed()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")

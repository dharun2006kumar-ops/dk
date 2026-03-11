from __future__ import annotations

import base64
import io
import os
from datetime import date, datetime

import qrcode
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "hotel.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Simple QR “payment” payload configuration
app.config["PAYEE_NAME"] = os.environ.get("PAYEE_NAME", "Hotel & Restaurant")
app.config["PAYEE_UPI_ID"] = os.environ.get("PAYEE_UPI_ID", "hotel@upi")

db = SQLAlchemy(app)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_type = db.Column(db.String(80), nullable=False)
    price_per_night = db.Column(db.Integer, nullable=False)
    facilities = db.Column(db.String(255), nullable=False, default="WiFi, TV")
    image_url = db.Column(db.String(500), nullable=True)
    description = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    check_in = db.Column(db.Date, nullable=False)
    check_out = db.Column(db.Date, nullable=False)
    guests = db.Column(db.Integer, nullable=False, default=1)
    room_id = db.Column(db.Integer, db.ForeignKey("room.id"), nullable=False)
    total_amount = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    room = db.relationship("Room", backref=db.backref("bookings", lazy=True))


class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    price = db.Column(db.Integer, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(120), nullable=True)
    phone = db.Column(db.String(30), nullable=True)
    total_amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(40), nullable=False, default="UNPAID")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_item.id"), nullable=False)
    qty = db.Column(db.Integer, nullable=False, default=1)
    price_each = db.Column(db.Integer, nullable=False)

    order = db.relationship("Order", backref=db.backref("items", lazy=True, cascade="all, delete-orphan"))
    menu_item = db.relationship("MenuItem")


def _qr_data_uri(payload: str) -> str:
    img = qrcode.make(payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{encoded}"


def _nights(check_in: date, check_out: date) -> int:
    n = (check_out - check_in).days
    return max(n, 1)


def _cart() -> dict[str, int]:
    return session.setdefault("cart", {})


def cart_count() -> int:
    c = _cart()
    return int(sum(int(v) for v in c.values()))


def cart_totals() -> tuple[list[dict], int]:
    c = _cart()
    items: list[dict] = []
    total = 0
    if not c:
        return items, total

    ids = [int(k) for k in c.keys()]
    menu_items = MenuItem.query.filter(MenuItem.id.in_(ids), MenuItem.is_active.is_(True)).all()
    mi_by_id = {m.id: m for m in menu_items}
    for key, qty in c.items():
        mid = int(key)
        m = mi_by_id.get(mid)
        if not m:
            continue
        q = max(int(qty), 1)
        line = q * int(m.price)
        total += line
        items.append(
            {
                "id": m.id,
                "name": m.name,
                "price": int(m.price),
                "qty": q,
                "line_total": line,
                "image_url": m.image_url,
            }
        )
    return items, total


@app.context_processor
def inject_globals():
    return {"cart_count": cart_count(), "datetime": datetime}


def seed_if_empty() -> None:
    if Room.query.count() == 0:
        rooms = [
            Room(
                room_type="Single Room",
                price_per_night=1200,
                facilities="WiFi, TV, Hot Water",
                image_url="https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?auto=format&fit=crop&w=1200&q=80",
                description="Perfect for solo travelers.",
            ),
            Room(
                room_type="Double Room",
                price_per_night=1800,
                facilities="WiFi, AC, TV, Hot Water",
                image_url="https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?auto=format&fit=crop&w=1200&q=80",
                description="Comfortable for two guests.",
            ),
            Room(
                room_type="Deluxe Room",
                price_per_night=2500,
                facilities="WiFi, AC, TV, Mini Fridge",
                image_url="https://images.unsplash.com/photo-1501117716987-c8e1ecb210f1?auto=format&fit=crop&w=1200&q=80",
                description="Premium stay with extra comfort.",
            ),
            Room(
                room_type="AC Room",
                price_per_night=2200,
                facilities="WiFi, AC, TV",
                image_url="https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1200&q=80",
                description="Cool and relaxing with full AC.",
            ),
            Room(
                room_type="Family Room",
                price_per_night=3200,
                facilities="WiFi, AC, TV, Extra Bed",
                image_url="https://images.unsplash.com/photo-1493809842364-78817add7ffb?auto=format&fit=crop&w=1200&q=80",
                description="Spacious room for families.",
            ),
        ]
        db.session.add_all(rooms)

    if MenuItem.query.count() == 0:
        menu = [
            ("Idly", 40, "https://images.unsplash.com/photo-1626074353765-517a681e40d5?auto=format&fit=crop&w=1200&q=80"),
            ("Dosa", 70, "https://images.unsplash.com/photo-1604908811799-6e2a92d927f1?auto=format&fit=crop&w=1200&q=80"),
            ("Poori", 60, "https://images.unsplash.com/photo-1633945274309-2c16a6b1f96b?auto=format&fit=crop&w=1200&q=80"),
            ("Vadai", 30, "https://images.unsplash.com/photo-1642686161972-c767f5c08f9e?auto=format&fit=crop&w=1200&q=80"),
            ("Tea", 20, "https://images.unsplash.com/photo-1541167760496-1628856ab772?auto=format&fit=crop&w=1200&q=80"),
            ("Coffee", 30, "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=1200&q=80"),
            ("Juice", 50, "https://images.unsplash.com/photo-1546173159-315724a31696?auto=format&fit=crop&w=1200&q=80"),
        ]
        db.session.add_all([MenuItem(name=n, price=p, image_url=u) for (n, p, u) in menu])

    db.session.commit()


@app.before_request
def ensure_db():
    # Ensure DB exists before handling requests (safe for dev)
    db.create_all()
    if not getattr(app, "_seeded", False):
        seed_if_empty()
        app._seeded = True


@app.get("/")
def home():
    rooms = Room.query.filter_by(is_active=True).limit(3).all()
    foods = MenuItem.query.filter_by(is_active=True).limit(4).all()
    return render_template("home.html", rooms=rooms, foods=foods)


@app.get("/rooms")
def rooms():
    rooms = Room.query.filter_by(is_active=True).all()
    return render_template("rooms.html", rooms=rooms)


@app.route("/book-room/<int:room_id>", methods=["GET", "POST"])
def book_room(room_id: int):
    room = Room.query.get_or_404(room_id)
    if request.method == "POST":
        name = (request.form.get("customer_name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        check_in_s = request.form.get("check_in") or ""
        check_out_s = request.form.get("check_out") or ""
        guests = int(request.form.get("guests") or 1)
        if not name or not phone or not check_in_s or not check_out_s:
            flash("Please fill all required fields.", "danger")
            return render_template("book_room.html", room=room)

        check_in = date.fromisoformat(check_in_s)
        check_out = date.fromisoformat(check_out_s)
        if check_out < check_in:
            flash("Check-out date must be after check-in date.", "danger")
            return render_template("book_room.html", room=room)

        nights = _nights(check_in, check_out)
        total = nights * int(room.price_per_night)
        b = Booking(
            customer_name=name,
            phone=phone,
            check_in=check_in,
            check_out=check_out,
            guests=max(guests, 1),
            room_id=room.id,
            total_amount=total,
        )
        db.session.add(b)
        db.session.commit()
        return redirect(url_for("booking_confirmation", booking_id=b.id))

    return render_template("book_room.html", room=room)


@app.get("/booking/<int:booking_id>")
def booking_confirmation(booking_id: int):
    b = Booking.query.get_or_404(booking_id)
    payload = (
        f"upi://pay?pa={app.config['PAYEE_UPI_ID']}&pn={app.config['PAYEE_NAME']}"
        f"&am={b.total_amount}&tn=RoomBooking#{b.id}"
    )
    qr = _qr_data_uri(payload)
    nights = _nights(b.check_in, b.check_out)
    return render_template("booking_confirmation.html", booking=b, nights=nights, qr=qr)


@app.get("/restaurant")
def restaurant():
    foods = MenuItem.query.filter_by(is_active=True).all()
    return render_template("restaurant.html", foods=foods)


@app.post("/cart/add/<int:item_id>")
def cart_add(item_id: int):
    item = MenuItem.query.get_or_404(item_id)
    if not item.is_active:
        flash("Item not available.", "warning")
        return redirect(url_for("restaurant"))
    c = _cart()
    c[str(item_id)] = int(c.get(str(item_id), 0)) + 1
    session["cart"] = c
    flash(f"Added {item.name} to cart.", "success")
    return redirect(request.referrer or url_for("restaurant"))


@app.get("/cart")
def cart_view():
    items, total = cart_totals()
    return render_template("cart.html", items=items, total=total)


@app.post("/cart/update")
def cart_update():
    c = _cart()
    for key, value in request.form.items():
        if not key.startswith("qty_"):
            continue
        item_id = key.removeprefix("qty_")
        try:
            qty = int(value)
        except ValueError:
            qty = 1
        if qty <= 0:
            c.pop(item_id, None)
        else:
            c[item_id] = min(qty, 99)
    session["cart"] = c
    flash("Cart updated.", "success")
    return redirect(url_for("cart_view"))


@app.post("/cart/remove/<int:item_id>")
def cart_remove(item_id: int):
    c = _cart()
    c.pop(str(item_id), None)
    session["cart"] = c
    flash("Item removed.", "success")
    return redirect(url_for("cart_view"))


@app.post("/cart/clear")
def cart_clear():
    session["cart"] = {}
    flash("Cart cleared.", "success")
    return redirect(url_for("cart_view"))


@app.route("/billing", methods=["GET", "POST"])
def billing():
    items, total = cart_totals()
    if request.method == "POST":
        if not items:
            flash("Your cart is empty.", "warning")
            return redirect(url_for("restaurant"))
        name = (request.form.get("customer_name") or "").strip() or None
        phone = (request.form.get("phone") or "").strip() or None

        order = Order(customer_name=name, phone=phone, total_amount=total)
        db.session.add(order)
        db.session.flush()
        for it in items:
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=it["id"],
                    qty=it["qty"],
                    price_each=it["price"],
                )
            )
        db.session.commit()
        session["cart"] = {}
        return redirect(url_for("bill", order_id=order.id))

    return render_template("billing.html", items=items, total=total)


@app.get("/bill/<int:order_id>")
def bill(order_id: int):
    order = Order.query.get_or_404(order_id)
    payload = (
        f"upi://pay?pa={app.config['PAYEE_UPI_ID']}&pn={app.config['PAYEE_NAME']}"
        f"&am={order.total_amount}&tn=FoodOrder#{order.id}"
    )
    qr = _qr_data_uri(payload)
    return render_template("bill.html", order=order, qr=qr)


@app.get("/contact")
def contact():
    return render_template("contact.html")


@app.get("/admin")
def admin_home():
    return render_template("admin/home.html")


@app.route("/admin/rooms", methods=["GET", "POST"])
def admin_rooms():
    if request.method == "POST":
        room_type = (request.form.get("room_type") or "").strip()
        price = int(request.form.get("price_per_night") or 0)
        facilities = (request.form.get("facilities") or "").strip() or "WiFi, TV"
        image_url = (request.form.get("image_url") or "").strip() or None
        description = (request.form.get("description") or "").strip() or None
        if not room_type or price <= 0:
            flash("Room type and valid price are required.", "danger")
        else:
            db.session.add(
                Room(
                    room_type=room_type,
                    price_per_night=price,
                    facilities=facilities,
                    image_url=image_url,
                    description=description,
                    is_active=True,
                )
            )
            db.session.commit()
            flash("Room added.", "success")
        return redirect(url_for("admin_rooms"))

    rooms = Room.query.order_by(Room.id.desc()).all()
    return render_template("admin/rooms.html", rooms=rooms)


@app.route("/admin/rooms/<int:room_id>/edit", methods=["GET", "POST"])
def admin_room_edit(room_id: int):
    room = Room.query.get_or_404(room_id)
    if request.method == "POST":
        room.room_type = (request.form.get("room_type") or "").strip() or room.room_type
        room.price_per_night = int(request.form.get("price_per_night") or room.price_per_night)
        room.facilities = (request.form.get("facilities") or "").strip() or room.facilities
        room.image_url = (request.form.get("image_url") or "").strip() or None
        room.description = (request.form.get("description") or "").strip() or None
        room.is_active = bool(request.form.get("is_active"))
        db.session.commit()
        flash("Room updated.", "success")
        return redirect(url_for("admin_rooms"))
    return render_template("admin/room_edit.html", room=room)


@app.post("/admin/rooms/<int:room_id>/delete")
def admin_room_delete(room_id: int):
    room = Room.query.get_or_404(room_id)
    db.session.delete(room)
    db.session.commit()
    flash("Room deleted.", "success")
    return redirect(url_for("admin_rooms"))


@app.route("/admin/menu", methods=["GET", "POST"])
def admin_menu():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        price = int(request.form.get("price") or 0)
        image_url = (request.form.get("image_url") or "").strip() or None
        if not name or price <= 0:
            flash("Name and valid price are required.", "danger")
        else:
            try:
                db.session.add(MenuItem(name=name, price=price, image_url=image_url, is_active=True))
                db.session.commit()
                flash("Menu item added.", "success")
            except IntegrityError:
                db.session.rollback()
                flash("That item name already exists. Please choose a different name.", "warning")
        return redirect(url_for("admin_menu"))

    foods = MenuItem.query.order_by(MenuItem.id.desc()).all()
    return render_template("admin/menu.html", foods=foods)


@app.route("/admin/menu/<int:item_id>/edit", methods=["GET", "POST"])
def admin_menu_edit(item_id: int):
    item = MenuItem.query.get_or_404(item_id)
    if request.method == "POST":
        item.name = (request.form.get("name") or "").strip() or item.name
        item.price = int(request.form.get("price") or item.price)
        item.image_url = (request.form.get("image_url") or "").strip() or None
        item.is_active = bool(request.form.get("is_active"))
        db.session.commit()
        flash("Menu item updated.", "success")
        return redirect(url_for("admin_menu"))
    return render_template("admin/menu_edit.html", item=item)


@app.post("/admin/menu/<int:item_id>/delete")
def admin_menu_delete(item_id: int):
    item = MenuItem.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash("Menu item deleted.", "success")
    return redirect(url_for("admin_menu"))


@app.get("/admin/bookings")
def admin_bookings():
    bookings = Booking.query.order_by(Booking.created_at.desc()).all()
    return render_template("admin/bookings.html", bookings=bookings)


@app.get("/admin/orders")
def admin_orders():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template("admin/orders.html", orders=orders)


@app.get("/admin/reports")
def admin_reports():
    today = date.today()

    daily_bookings = (
        db.session.query(func.date(Booking.created_at), func.count(Booking.id), func.sum(Booking.total_amount))
        .group_by(func.date(Booking.created_at))
        .order_by(func.date(Booking.created_at).desc())
        .limit(14)
        .all()
    )

    monthly_bookings = (
        db.session.query(func.strftime("%Y-%m", Booking.created_at), func.count(Booking.id), func.sum(Booking.total_amount))
        .group_by(func.strftime("%Y-%m", Booking.created_at))
        .order_by(func.strftime("%Y-%m", Booking.created_at).desc())
        .limit(12)
        .all()
    )

    food_sales = (
        db.session.query(MenuItem.name, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price_each))
        .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)
        .group_by(MenuItem.name)
        .order_by(func.sum(OrderItem.qty * OrderItem.price_each).desc())
        .all()
    )

    total_revenue = (
        (db.session.query(func.coalesce(func.sum(Booking.total_amount), 0)).scalar() or 0)
        + (db.session.query(func.coalesce(func.sum(Order.total_amount), 0)).scalar() or 0)
    )

    return render_template(
        "admin/reports.html",
        today=today,
        daily_bookings=daily_bookings,
        monthly_bookings=monthly_bookings,
        food_sales=food_sales,
        total_revenue=int(total_revenue),
    )


if __name__ == "__main__":
    app.run(debug=True)


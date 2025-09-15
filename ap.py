# ------------------------Query based temporary sol---------------------

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import pandas as pd
import os

# -------------------- Flask Setup --------------------
app = Flask(__name__)
app.secret_key = "supersecret"   # change in production!
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"


# -------------------- DB Models --------------------
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    sender = db.Column(db.String(10))   # "user" or "bot"
    text = db.Column(db.Text)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.String(50), unique=True, nullable=False)
    status = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    customer_name = db.Column(db.String(150), nullable=False)
    order_date = db.Column(db.String(50))     # store as string (YYYY-MM-DD)
    sku_name = db.Column(db.String(150))      # product name



# -------------------- Create DB and Default User --------------------
with app.app_context():
    db.create_all()
    
    # Insert default user
    if not User.query.filter_by(username="invi").first():
        hashed_pw = bcrypt.generate_password_hash("invi@invoiso").decode("utf-8")
        default_user = User(username="invi", password=hashed_pw)
        db.session.add(default_user)
        db.session.commit()

    # Load orders from CSV safely (skip duplicates)
    df = pd.read_csv("data/Ord1.csv")

    for _, row in df.iterrows():
        existing_order = Order.query.filter_by(order_id=str(row["Order_ID"])).first()
        if not existing_order:   # only add if not already present
            order = Order(
                order_id=str(row["Order_ID"]),
                status=row["Status"],
                amount=float(row["Total"]),
                customer_name=row["Client_Name"],
                order_date=row["Order_Date"],
                sku_name=row["SKU_Name"]
            )
            db.session.add(order)

    db.session.commit()


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# -------------------- FAQs --------------------
qa_pairs = {
    "hello": "Hi 👋, I'm Invi, your AI assistant! How can I help you today?",
    "who are you": "I am Invi 🤖, your enterprise AI assistant!",
    "help": "You can ask me about order status, pending orders, delivered orders, or customer-specific queries.",
    "bye": "Goodbye! 👋 Stay tuned for more updates."
}


# -------------------- Routes --------------------
@app.route("/")
def home():
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for("chat"))
        else:                                                                                                                                                                                
            flash("Invalid username or password")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/chat")
@login_required
def chat():
    history = Message.query.filter_by(user_id=current_user.id).all()
    return render_template("chat.html", username=current_user.username, history=history)


# -------------------- Chat API --------------------
@app.route("/chat_api", methods=["POST"])
@login_required
def chat_api():
    user_message = request.json.get("message").lower().strip()

    # Save user message
    db.session.add(Message(user_id=current_user.id, sender="user", text=user_message))
    db.session.commit()

    bot_reply = None

    # ---------------- Order Queries ----------------
        # ---------------- Order Status ----------------
    if "order status" in user_message or "track order" in user_message:
        words = user_message.split()
        order_id = next((w for w in words if w.upper().startswith("TSI")), None)

        if order_id:
            order = Order.query.filter_by(order_id=order_id.upper()).first()
            if order:
                bot_reply = (
                    f"📦 Order {order.order_id} for {order.customer_name} "
                    f"is currently **{order.status}**. Amount: ₹{order.amount}."
                )
            else:
                bot_reply = f"❌ Sorry, no details found for order ID {order_id}."
        else:
            bot_reply = "Please provide your order ID (e.g., 'order status ORD123')."

    # ---------------- Pending Orders ----------------
    elif "pending orders" in user_message:
        pending = Order.query.filter_by(status="Pending").all()
        if pending:
            bot_reply = "📋 Pending Orders:\n" + "\n".join(
                [f"{o.order_id} - {o.customer_name} (₹{o.amount})" for o in pending]
            )
        else:
            bot_reply = "✅ No pending orders right now."

    # ---------------- Unpaid Orders ----------------
    elif "unpaid orders" in user_message:
        unpaid = Order.query.filter_by(status="Unpaid").all()
        if unpaid:
            bot_reply = "📋 Unpaid Orders:\n" + "\n".join(
                [f"{o.order_id} - {o.customer_name} (₹{o.amount})" for o in unpaid]
            )
        else:
            bot_reply = "✅ No unpaid orders right now."

    # ---------------- New Orders ----------------
    elif "new orders" in user_message:
        new_orders = Order.query.filter_by(status="New").all()
        if new_orders:
            bot_reply = "🆕 New Orders:\n" + "\n".join(
                [f"{o.order_id} - {o.customer_name} (₹{o.amount})" for o in new_orders]
            )
        else:
            bot_reply = "❌ No new orders found."

    # ---------------- Orders by Customer ----------------
    elif "orders for" in user_message:
        words = user_message.split()
        name = words[-1].capitalize()
        orders = Order.query.filter_by(customer_name=name).all()
        if orders:
            bot_reply = f"🧾 Orders for {name}:\n" + "\n".join(
                [f"{o.order_id} - {o.status} (₹{o.amount})" for o in orders]
            )
        else:
            bot_reply = f"❌ No orders found for {name}."

    # ---------------- Sales Queries ----------------
    elif "sales" in user_message:
        # Case 1: Total sales
        if user_message.strip() == "sales":
            total_sales = db.session.query(db.func.sum(Order.amount)).scalar()
            bot_reply = f"💰 Total sales so far is: ₹{total_sales:.2f}"

        # Case 2: Sales for a specific date
        elif "sales for" in user_message and "-" in user_message:
            words = user_message.split()
            date_str = next((w for w in words if "-" in w), None)
            if date_str:
                total_sales = (
                    db.session.query(db.func.sum(Order.amount))
                    .filter(Order.order_date == date_str)
                    .scalar()
                )
                if total_sales:
                    bot_reply = f"📅 Sales for {date_str}: ₹{total_sales:.2f}"
                else:
                    bot_reply = f"❌ No sales found for {date_str}."

        # Case 3: Sales for a customer
        elif "sales for" in user_message:
            words = user_message.split()
            name = words[-1].capitalize()
            total_sales = (
                db.session.query(db.func.sum(Order.amount))
                .filter(Order.customer_name == name)
                .scalar()
            )
            if total_sales:
                bot_reply = f"👤 Sales for {name}: ₹{total_sales:.2f}"
            else:
                bot_reply = f"❌ No sales found for customer {name}."

        # Case 4: Sales of a product
        elif "sales of" in user_message:
            words = user_message.split()
            product = words[-1].capitalize()
            total_sales = (
                db.session.query(db.func.sum(Order.amount))
                .filter(Order.sku_name == product)
                .scalar()
            )
            if total_sales:
                bot_reply = f"📦 Sales of {product}: ₹{total_sales:.2f}"
            else:
                bot_reply = f"❌ No sales found for product {product}."
            # ---------------- Flexible Order Date Query ----------------
           # ---------------- Flexible Order Date Queries ----------------
    elif "date" in user_message:
        words = user_message.split()

        # Try to detect customer name
        possible_name = words[-1].capitalize()
        order_by_name = Order.query.filter_by(customer_name=possible_name).first()

        if order_by_name:
            bot_reply = f"🗓️ The latest order for {possible_name} was placed on {order_by_name.order_date}."
        
        else:
            # Try to detect product (SKU_Name) instead
            possible_product = words[-1].capitalize()
            order_by_product = Order.query.filter_by(sku_name=possible_product).first()
            
            if order_by_product:
                bot_reply = f"🗓️ The latest order of {possible_product} was placed on {order_by_product.order_date}."
            else:
                bot_reply = "❌ Sorry, I couldn’t figure out which order’s date you’re asking for. Please mention a client name or product."


    # ---------------- FAQs ----------------
    if not bot_reply:
        for key, answer in qa_pairs.items():
            if key in user_message:
                bot_reply = answer
                break

    # ---------------- Fallback ----------------
    if not bot_reply:
        bot_reply = "🤖 I am unable to answer this right now because we are under development. Stay tuned 🚀"

    # Save bot reply
    db.session.add(Message(user_id=current_user.id, sender="bot", text=bot_reply))
    db.session.commit()

    return jsonify({"reply": bot_reply})



# -------------------- Run --------------------
if __name__ == "__main__":
    app.run(debug=True, port=5000)

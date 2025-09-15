from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import pandas as pd
import os
import re

# -------------------- Flask Setup --------------------
app = Flask(__name__)
app.secret_key = "supersecret"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# -------------------- DB Models --------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    sender = db.Column(db.String(10))   # "user" or "bot"
    text = db.Column(db.Text)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.String(50), unique=True, nullable=False)
    status = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, default=1)
    customer_name = db.Column(db.String(150), nullable=False)
    order_date = db.Column(db.String(50))     
    sku_name = db.Column(db.String(150))      

# -------------------- Create DB & Default User --------------------
with app.app_context():
    db.create_all()
    # Default user
    if not User.query.filter_by(username="invi").first():
        hashed_pw = bcrypt.generate_password_hash("invi@invoiso").decode("utf-8")
        db.session.add(User(username="invi", password=hashed_pw))
        db.session.commit()
    
    # Load orders from CSV safely
    if os.path.exists("data/Ord1.csv"):
        df = pd.read_csv("data/Ord1.csv")
        for _, row in df.iterrows():
            if not Order.query.filter_by(order_id=str(row["Order_ID"])).first():
                db.session.add(Order(
                    order_id=str(row["Order_ID"]),
                    status=row["Status"],
                    amount=float(row["Total"]),
                    quantity=int(row.get("QTY", 1)),
                    customer_name=row["Client_Name"].capitalize(),
                    order_date=row["Order_Date"],
                    sku_name=row["SKU_Name"].capitalize()
                ))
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

# -------------------- Helper Functions --------------------
def extract_order_id(message):
    match = re.search(r"(TSI\d+)", message.upper())
    return match.group(0) if match else None

def extract_client_name(message):
    match = re.search(r"(?:by|for)\s+([\w_]+)", message, re.IGNORECASE)
    return match.group(1).capitalize() if match else None

def extract_sku_name(message):
    match = re.search(r"(?:of|for)\s+([\w_]+)", message, re.IGNORECASE)
    return match.group(1).capitalize() if match else None

def extract_status(message):
    statuses = ["Pending", "Paid", "Unpaid", "Settled", "New"]
    for s in statuses:
        if s.lower() in message.lower():
            return s
    return None

def extract_date(message):
    match = re.search(r"\d{1,2}/\d{1,2}/\d{4}", message)
    return match.group(0) if match else None

# -------------------- Query Functions --------------------
def get_order_by_id(order_id):
    order = Order.query.filter_by(order_id=order_id.upper()).first()
    if order:
        return f"Order {order.order_id} by {order.customer_name}: Status={order.status}, SKU={order.sku_name}, Amount=₹{order.amount}, Date={order.order_date}"
    return f"No order found with ID {order_id}."

def get_orders_by_client(client_name):
    orders = Order.query.filter_by(customer_name=client_name.capitalize()).all()
    if orders:
        return "\n".join([f"{o.order_id}: {o.status} - {o.sku_name} (₹{o.amount})" for o in orders])
    return f"No orders found for {client_name}."

def get_orders_by_sku(sku_name):
    orders = Order.query.filter_by(sku_name=sku_name.capitalize()).all()
    if orders:
        return "\n".join([f"{o.order_id}: {o.customer_name} - {o.status} (₹{o.amount})" for o in orders])
    return f"No orders found for SKU {sku_name}."

def get_orders_by_status(status):
    orders = Order.query.filter_by(status=status.capitalize()).all()
    if orders:
        return "\n".join([f"{o.order_id}: {o.customer_name} - {o.sku_name} (₹{o.amount})" for o in orders])
    return f"No orders found with status {status}."

def get_orders_by_date(date):
    orders = Order.query.filter_by(order_date=date).all()
    if orders:
        return "\n".join([f"{o.order_id}: {o.customer_name} - {o.sku_name} ({o.status}) ₹{o.amount}" for o in orders])
    return f"No orders found on {date}."

# Analytics / Aggregations
def get_total_sales(client=None, sku=None, status=None):
    query = db.session.query(db.func.sum(Order.amount))
    if client: query = query.filter(Order.customer_name==client)
    if sku: query = query.filter(Order.sku_name==sku)
    if status: query = query.filter(Order.status==status)
    total = query.scalar() or 0
    return f"💰 Total sales: ₹{total:.2f}"

def get_top_orders(limit=3):
    orders = Order.query.order_by(Order.amount.desc()).limit(limit).all()
    if orders:
        return "\n".join([f"{o.order_id}: {o.customer_name} - {o.sku_name} ₹{o.amount}" for o in orders])
    return "No orders available."

def get_average_order_value(client=None):
    query = db.session.query(db.func.avg(Order.amount))
    if client: query = query.filter(Order.customer_name==client)
    avg = query.scalar() or 0
    return f"Average order value: ₹{avg:.2f}"

# -------------------- Bot Logic --------------------
def generate_bot_reply(message):
    message_lower = message.lower()

    order_id = extract_order_id(message)
    client_name = extract_client_name(message)
    sku_name = extract_sku_name(message)
    status = extract_status(message)
    date = extract_date(message)

    # ----- Priority 1: Order ID -----
    if order_id:
        return get_order_by_id(order_id)

    # ----- Priority 2: Client -----
    if client_name:
        if "total" in message_lower or "sum" in message_lower or "amount" in message_lower:
            return get_total_sales(client=client_name)
        elif "average" in message_lower:
            return get_average_order_value(client=client_name)
        else:
            return get_orders_by_client(client_name)

    # ----- Priority 3: SKU / Product -----
    if sku_name:
        if "total" in message_lower or "sum" in message_lower or "revenue" in message_lower:
            return get_total_sales(sku=sku_name)
        else:
            return get_orders_by_sku(sku_name)

    # ----- Priority 4: Status -----
    if status:
        if "total" in message_lower or "sum" in message_lower:
            return get_total_sales(status=status)
        else:
            return get_orders_by_status(status)

    # ----- Priority 5: Date -----
    if date:
        return get_orders_by_date(date)

    # ----- Aggregation queries -----
    if "grand total" in message_lower or "total revenue" in message_lower:
        return get_total_sales()
    if "top orders" in message_lower:
        return get_top_orders()
    if "average order" in message_lower:
        return get_average_order_value()

    # ----- FAQs -----
    for key, answer in qa_pairs.items():
        if key in message_lower:
            return answer

    # ----- Fallback -----
    return "🤖 Sorry, I couldn't understand. Please specify order ID, client, SKU, status, or date."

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

@app.route("/chat_api", methods=["POST"])
@login_required
def chat_api():
    user_message = request.json.get("message").strip()
    db.session.add(Message(user_id=current_user.id, sender="user", text=user_message))
    db.session.commit()

    bot_reply = generate_bot_reply(user_message)

    db.session.add(Message(user_id=current_user.id, sender="bot", text=bot_reply))
    db.session.commit()

    return jsonify({"reply": bot_reply})

# -------------------- Run --------------------
if __name__ == "__main__":
    app.run(debug=True, port=5000)

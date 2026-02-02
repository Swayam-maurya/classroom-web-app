# app/auth/routes.py

from flask import Blueprint, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import User

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

# ------------------------------
# Register route
# ------------------------------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")  # student / teacher / parent

        # Basic validation
        if not username or not email or not password or not role:
            return render_template("auth/register.html", error="All fields are required.")

        # Check if email already exists
        if User.query.filter_by(email=email).first():
            return render_template("auth/register.html", error="Email already registered.")

        # Hash password
        hashed_password = generate_password_hash(password, method="pbkdf2:sha256")

        # Create new user
        user = User(
            username=username,
            email=email,
            password=hashed_password,
            role=role
        )

        # Add to DB
        db.session.add(user)
        db.session.commit()

        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")

# ------------------------------
# Login route
# ------------------------------
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        # Validate input
        if not email or not password:
            return render_template("auth/login.html", error="Email and password are required.")

        # Get user from DB
        user = User.query.filter_by(email=email).first()

        # Check password
        if user and check_password_hash(user.password, password):
            # Store user info in session
            session["user_id"] = user.id
            session["username"] = user.username
            session["role"] = user.role

            # Optional: redirect based on role
            if user.role == "teacher":
                return redirect(url_for("teacher.dashboard"))
            elif user.role == "parent":
                return redirect(url_for("parent.dashboard"))
            else:
                return redirect(url_for("student.dashboard"))
        else:
            return render_template("auth/login.html", error="Invalid credentials.")

    return render_template("auth/login.html")

# ------------------------------
# Logout route
# ------------------------------
@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.index"))

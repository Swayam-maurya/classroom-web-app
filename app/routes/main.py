# cd "/mnt/c/Users/Abhishek Maurya/OneDrive/Desktop/flask - Shareit"
from flask import Blueprint, render_template

main_bp = Blueprint('main', __name__)
# auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

@main_bp.route("/")
def index():
    return render_template("index.html")

# @main_bp.route("/register")
# def auth():
#     return render_template("register.html")

# @main_bp.route("/base")
# def auth():
#     return render_template("base.html")

# @main_bp.route("/login")
# def auth():
#     return render_template("login.html")
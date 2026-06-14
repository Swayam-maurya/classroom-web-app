# cd "/mnt/c/Users/Abhishek Maurya/OneDrive/Desktop/flask - Shareit"
"""
Main Routes
Home page and general app routes
"""

from flask import Blueprint, render_template, session

main_bp = Blueprint('main', __name__)

@main_bp.route('/')
def index():
    """Home page"""
    if session.get('user_id'):
        # User is logged in
        return render_template('dashboard.html', username=session.get('username'), role=session.get('role'))
    else:
        # User is not logged in
        return render_template('base.html')

@main_bp.route('/about')
def about():
    """About page"""
    return render_template('about.html')

@main_bp.route('/contact')
def contact():
    """Contact page"""
    return render_template('contact.html')

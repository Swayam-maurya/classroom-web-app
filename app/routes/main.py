# cd "/mnt/c/Users/Abhishek Maurya/OneDrive/Desktop/flask - Shareit"
"""
Main Routes - UPDATED to redirect parents to their dedicated dashboard
"""

from flask import Blueprint, render_template, redirect, url_for, session

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    """Home page - role-aware landing."""

    if session.get('user_id'):
        # Parents go to their own dashboard (student lookup view)
        if session.get('role') == 'parent':
            return redirect(url_for('parent.dashboard'))

        return render_template('dashboard.html')

    return render_template('index.html')


@main_bp.route('/about')
def about():
    return render_template('about.html')


@main_bp.route('/contact')
def contact():
    return "<h1>Contact Us</h1><p>Reach out at support@share-it.com</p>"

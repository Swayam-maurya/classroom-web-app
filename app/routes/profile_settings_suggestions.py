
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import User, Suggestion
from datetime import datetime

profile_bp = Blueprint('profile', __name__, url_prefix='/profile')
settings_bp = Blueprint('settings', __name__, url_prefix='/settings')
suggestions_bp = Blueprint('suggestions', __name__, url_prefix='/suggestions')


def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            flash('Please log in first.', 'error')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


# ══════════════════════════════════════════════════════
# PROFILE
# ══════════════════════════════════════════════════════

@profile_bp.route('/')
@login_required
def view_profile():
    user = User.query.get(session['user_id'])
    return render_template('profile/profile.html', user=user)


@profile_bp.route('/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    user = User.query.get(session['user_id'])

    if request.method == 'POST':
        # Fields all roles can update
        user.bio = request.form.get('bio', '').strip()

        # Student-specific extra fields
        if user.role in ['student', 'student_admin']:
            user.erp_id = request.form.get('erp_id', '').strip() or None
            user.college_email = request.form.get('college_email', '').strip() or None
            user.seat_no = request.form.get('seat_no', '').strip() or None
            user.semester = request.form.get('semester', '').strip() or None

        db.session.commit()

        # Refresh session full_name in case it was changed
        session['full_name'] = user.full_name

        flash('✅ Profile updated!', 'success')
        return redirect(url_for('profile.view_profile'))

    return render_template('profile/edit_profile.html', user=user)


# ══════════════════════════════════════════════════════
# SETTINGS
# ══════════════════════════════════════════════════════

@settings_bp.route('/', methods=['GET', 'POST'])
@login_required
def view_settings():
    user = User.query.get(session['user_id'])
    return render_template('settings/settings.html', user=user)


@settings_bp.route('/theme', methods=['POST'])
@login_required
def toggle_theme():
    """Toggle dark/light mode, persist to DB."""
    user = User.query.get(session['user_id'])
    data = request.get_json()
    new_theme = data.get('theme', 'light')
    if new_theme in ['light', 'dark']:
        user.theme = new_theme
        db.session.commit()
        return jsonify({'success': True, 'theme': new_theme})
    return jsonify({'success': False}), 400


@settings_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    user = User.query.get(session['user_id'])
    current = request.form.get('current_password', '')
    new_pwd = request.form.get('new_password', '')
    confirm = request.form.get('confirm_password', '')

    if not check_password_hash(user.password, current):
        flash('Current password is incorrect.', 'error')
        return redirect(url_for('settings.view_settings'))

    if new_pwd != confirm:
        flash('New passwords do not match.', 'error')
        return redirect(url_for('settings.view_settings'))

    if len(new_pwd) < 8:
        flash('Password must be at least 8 characters.', 'error')
        return redirect(url_for('settings.view_settings'))

    user.password = generate_password_hash(new_pwd)
    db.session.commit()
    flash('✅ Password changed successfully!', 'success')
    return redirect(url_for('settings.view_settings'))


# ══════════════════════════════════════════════════════
# SUGGESTIONS / BUG REPORTS
# ══════════════════════════════════════════════════════

@suggestions_bp.route('/', methods=['GET', 'POST'])
@login_required
def submit_suggestion():
    user = User.query.get(session['user_id'])

    if request.method == 'POST':
        stype = request.form.get('type', 'suggestion')
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()

        if not title or not description:
            flash('Title and description are required.', 'error')
            return redirect(url_for('suggestions.submit_suggestion'))

        s = Suggestion(
            type=stype, title=title, description=description,
            user_id=user.id
        )
        db.session.add(s)
        db.session.commit()

        flash('✅ Submitted! The admin will review your feedback.', 'success')
        return redirect(url_for('main.index'))

    # Show user's own past submissions
    past = Suggestion.query.filter_by(user_id=user.id).order_by(
        Suggestion.created_at.desc()).all()

    return render_template('suggestions/submit.html', user=user, past=past)


# Admin: view all suggestions
@suggestions_bp.route('/admin', methods=['GET'])
@login_required
def admin_suggestions():
    if session.get('role') != 'admin':
        flash('Admin only.', 'error')
        return redirect(url_for('main.index'))

    filter_type = request.args.get('type', '')
    filter_status = request.args.get('status', '')
    q = Suggestion.query
    if filter_type:
        q = q.filter_by(type=filter_type)
    if filter_status:
        q = q.filter_by(status=filter_status)
    suggestions = q.order_by(Suggestion.created_at.desc()).all()
    return render_template('suggestions/admin_list.html', suggestions=suggestions,
                           filter_type=filter_type, filter_status=filter_status)


@suggestions_bp.route('/admin/<int:suggestion_id>/reply', methods=['POST'])
@login_required
def reply_suggestion(suggestion_id):
    if session.get('role') != 'admin':
        return jsonify({'success': False}), 403

    s = Suggestion.query.get_or_404(suggestion_id)
    s.admin_reply = request.form.get('reply', '').strip()
    s.status = request.form.get('status', 'acknowledged')
    db.session.commit()
    return jsonify({'success': True})
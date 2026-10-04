"""
Authentication Routes - UPDATED for role-based registration
Register, Email Verification, Login, Password Reset
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import User
from datetime import datetime, timedelta
from threading import Thread
import re
import os
import requests

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

# Branches available in the system
BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']
YEARS = [1, 2, 3, 4]


# ── REGISTER ───────────────────────────────────────────────────────────────
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """Register a new user with role-based fields."""
    
    if request.method == 'POST':
        # Get form data
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        role = request.form.get('role', 'student')
        branch = request.form.get('branch', '')
        roll_no = request.form.get('roll_no', '').strip()
        year_raw = request.form.get('year', '').strip()
        
        # Smartly map the fields based on the chosen role to avoid HTML shadowing
        if role in ['student', 'student_admin']:
            branch = request.form.get('branch', '').strip()
            raw_roll = request.form.get('roll_no', '').strip()
            roll_no = raw_roll.replace(" ", "").upper() if raw_roll else ""
        elif role == 'teacher':
            branch = request.form.get('teacher_branch', '').strip()
            year_raw = request.form.get('teacher_year', '').strip()
            roll_no = None
        elif role == 'parent':
            branch = request.form.get('parent_branch', '').strip()
            raw_roll = request.form.get('child_roll_no', '').strip()
            roll_no = raw_roll.replace(" ", "").upper() if raw_roll else ""
        else:
            branch = ''
            roll_no = None
        
        # Basic validation
        if not full_name or len(full_name) < 3 or not re.match(r"^[A-Za-z\s\.]+$", full_name):
            flash('Please enter a valid full name (at least 3 letters, no numbers).', 'error')
            return redirect(url_for('auth.register'))
        
        if not email:
            flash('Email required.', 'error')
            return redirect(url_for('auth.register'))
        
        if role not in ['student', 'student_admin', 'teacher', 'parent']:
            flash('Invalid role selected.', 'error')
            return redirect(url_for('auth.register'))
        
        # Native robust Email Validation using regex
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email):
            flash('Invalid email format.', 'error')
            return redirect(url_for('auth.register'))

        year = None
        
        # Check if email already exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return redirect(url_for('auth.register'))
        
        # Validate password match
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.register'))
        
        # Native robust Password Validation
        # Enforces: At least 8 characters, 1 uppercase, 1 lowercase, 1 number
        if (len(password) < 8 or 
            not re.search(r"[a-z]", password) or 
            not re.search(r"[A-Z]", password) or 
            not re.search(r"[0-9]", password)):
            flash('Password too weak. Must be at least 8 characters long and contain uppercase, lowercase, and numeric characters.', 'error')
            return redirect(url_for('auth.register'))
        
        # Role-specific validation
        if role in ['student', 'student_admin']:
            # Regex expects 2-5 letters, optional space, optional parenthesis, space, 1-3 digits. (e.g., EXTC 29, CS(A) 02)
            if not roll_no or not re.match(r"^[a-zA-Z]{2,5}\s*(?:\([a-zA-Z0-9]+\))?\s*\d{1,3}$", roll_no):
                flash('Invalid roll number format. Example: EXTC 29, CS(A)02', 'error')
                return redirect(url_for('auth.register'))
            if not branch or branch not in BRANCHES:
                flash('Valid branch required.', 'error')
                return redirect(url_for('auth.register'))
            if not year_raw or not year_raw.isdigit() or int(year_raw) not in YEARS:
                flash('Valid year (1-4) required.', 'error')
                return redirect(url_for('auth.register'))
            year = int(year_raw)
        
        elif role == 'teacher':
            if not branch or branch not in BRANCHES:
                flash('Valid department required.', 'error')
                return redirect(url_for('auth.register'))
            if not year_raw or not year_raw.isdigit() or int(year_raw) not in YEARS:
                flash('Valid year required — which classroom do you teach?', 'error')
                return redirect(url_for('auth.register'))
            year = int(year_raw)
            roll_no = None
        
        elif role == 'parent':
            if not roll_no:
                flash("Child's roll number required.", 'error')
                return redirect(url_for('auth.register'))
            if not branch or branch not in BRANCHES:
                flash('Valid branch required.', 'error')
                return redirect(url_for('auth.register'))

        # ── KEY LOGIC: "Student (Content Manager)" requires admin approval ──
        # The account is created as a normal 'student' immediately (so they
        # can log in and use the platform right away), but a flag is set so
        # the admin can review and promote them to 'student_admin' later.
        if role == 'student_admin':
            final_role = 'student'
            requested_admin = True
        else:
            final_role = role
            requested_admin = False

        username = email.split('@')[0]
        existing = User.query.filter_by(username=username).first()
        if existing:
            counter = 1
            while User.query.filter_by(username=f"{username}{counter}").first():
                counter += 1
            username = f"{username}{counter}"

        try:
            new_user = User(
                username=username,
                email=email,
                password=generate_password_hash(password),
                full_name=full_name,
                role=final_role,
                branch=branch,
                roll_no=roll_no,
                year=year,
                requested_student_admin=requested_admin,
                is_verified=True,  # 1. Instantly verify the user
                first_login=False,
            )

            db.session.add(new_user)
            db.session.commit()

            # 2. Instantly log the user in by setting the session variables
            session['user_id'] = new_user.id
            session['username'] = new_user.username
            session['email'] = new_user.email
            session['role'] = new_user.role
            session['branch'] = new_user.branch
            session['year'] = new_user.year
            session['full_name'] = new_user.full_name
            session['theme'] = 'light'
            session.permanent = True
            
            new_user.last_login = datetime.utcnow()
            db.session.commit()

            # 3. Flash custom success messages and route directly to the dashboard
            if requested_admin:
                flash('✓ Account created! You are logged in as a normal student while the admin reviews your Content Manager request.', 'success')
            else:
                flash('✓ Registration successful! Welcome to Share-it.', 'success')

            return redirect(url_for('main.index'))

        except Exception as e:
            db.session.rollback()
            flash(f'Registration failed: {str(e)}', 'error')
            return redirect(url_for('auth.register'))

    return render_template('auth/register.html', branches=BRANCHES ,years=YEARS)
        
# ── PENDING VERIFICATION ───────────────────────────────────────────────────
@auth_bp.route('/pending-verification')
def pending_verification():
    """Show pending verification page."""
    email = request.args.get('email', '')
    return render_template('auth/pending_verification.html', email=email)


# ── VERIFY EMAIL TOKEN ─────────────────────────────────────────────────────
@auth_bp.route('/verify-email/<token>')
def verify_email(token):
    """Verify email with token."""
    
    user = User.query.filter_by(verification_token=token).first()
    
    if not user:
        flash('Invalid or expired token.', 'error')
        return redirect(url_for('auth.login'))
    
    if not user.verify_email_token(token):
        flash('Token has expired. Please request a new one.', 'error')
        return redirect(url_for('auth.resend_verification'))
    
    # Mark as verified
    user.is_verified = True
    user.verification_token = None
    db.session.commit()
    
    flash('✓ Email verified! You can now log in.', 'success')
    return redirect(url_for('auth.login'))


# ── RESEND VERIFICATION ────────────────────────────────────────────────────
@auth_bp.route('/resend-verification', methods=['GET', 'POST'])
def resend_verification():
    """Resend verification email."""
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('Email not found.', 'error')
            return redirect(url_for('auth.resend_verification'))
        
        if user.is_verified:
            flash('Email already verified. Please log in.', 'info')
            return redirect(url_for('auth.login'))
        
        # Generate new token
        verification_token = user.generate_verification_token()
        user.verification_token = verification_token
        user.verification_sent_at = datetime.utcnow()
        db.session.commit()
        
        # Send email
        send_verification_email(user)
        
        flash('✓ Verification email sent! Check your inbox.', 'success')
        return redirect(url_for('auth.pending_verification', email=email))
    
    return render_template('auth/resend_verification.html')


# ── LOGIN ──────────────────────────────────────────────────────────────────
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """User login."""
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        remember_me = request.form.get('remember_me')
        
        if not email or not password:
            flash('Email and password required.', 'error')
            return redirect(url_for('auth.login'))
        
        # Find user by email
        user = User.query.filter_by(email=email).first()
        
        if not user or not check_password_hash(user.password, password):
            flash('Invalid email or password.', 'error')
            return redirect(url_for('auth.login'))
        
        if not user.is_verified:
            flash('Please verify your email first.', 'warning')
            return redirect(url_for('auth.pending_verification', email=email))
        
        if not user.is_active:
            flash('Account has been deactivated.', 'error')
            return redirect(url_for('auth.login'))
        
        # Set session
        session['user_id'] = user.id
        session['username'] = user.username
        session['email'] = user.email
        session['role'] = user.role
        session['branch'] = user.branch
        session['year'] = user.year
        session['full_name'] = user.full_name
        session['theme'] = user.theme or 'light'
        session.permanent = True
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # ── Force password change for bulk-imported users ────────────────────
        if getattr(user, 'first_login', False):
            flash('Welcome! You were added by an admin. Please set your own password.', 'warning')
            return redirect(url_for('auth.force_change_password'))

        flash(f'✓ Welcome back, {user.full_name}!', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('auth/login.html')


# ── FORCE PASSWORD CHANGE (bulk-import users) ─────────────────────────────────
@auth_bp.route('/set-password', methods=['GET', 'POST'])
def force_change_password():
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    user = User.query.get(session['user_id'])

    if request.method == 'POST':
        new_pwd = request.form.get('new_password', '')
        confirm = request.form.get('confirm_password', '')

        if new_pwd != confirm:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.force_change_password'))

        pwd_v = PasswordValidator(new_pwd)
        if not pwd_v.is_valid():
            flash(f'Password too weak. {pwd_v.get_errors()}', 'error')
            return redirect(url_for('auth.force_change_password'))

        user.password    = generate_password_hash(new_pwd)
        user.first_login = False
        db.session.commit()
        flash('✅ Password set! You can now use Share-it.', 'success')
        return redirect(url_for('main.index'))

    return render_template('auth/force_change_password.html', user=user)


# ── FORGOT PASSWORD ────────────────────────────────────────────────────────
@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Request password reset."""
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('If email exists, reset link will be sent.', 'info')
            return redirect(url_for('auth.login'))
        
        # Generate reset token
        reset_token = user.generate_password_reset_token()
        user.reset_token = reset_token
        user.reset_token_expires = datetime.utcnow() + timedelta(hours=1)
        db.session.commit()
        
        # Send reset email
        send_password_reset_email(user)
        
        flash('✓ Password reset link sent to your email.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/forgot_password.html')


# ── RESET PASSWORD ─────────────────────────────────────────────────────────
@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Reset password with token."""
    
    user = User.query.filter_by(reset_token=token).first()
    
    if not user or not user.verify_password_reset_token(token):
        flash('Invalid or expired reset token.', 'error')
        return redirect(url_for('auth.forgot_password'))
    
    if request.method == 'POST':
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.reset_password', token=token))
        
        # Native robust Password Validation on Reset
        if (len(password) < 8 or 
            not re.search(r"[a-z]", password) or 
            not re.search(r"[A-Z]", password) or 
            not re.search(r"[0-9]", password)):
            flash('Password too weak. Must be at least 8 characters long and contain uppercase, lowercase, and numeric characters.', 'error')
            return redirect(url_for('auth.reset_password', token=token))
        
        # Update password
        user.password = generate_password_hash(password)
        user.reset_token = None
        user.reset_token_expires = None
        db.session.commit()
        
        flash('✓ Password reset successfully. Please log in.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/reset_password.html', token=token)


# ── LOGOUT ─────────────────────────────────────────────────────────────────
@auth_bp.route('/logout')
def logout():
    """User logout."""
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.index'))

# ── EMAIL HELPERS (HTTP API) ───────────────────────────────────────────────

def send_async_email(subject, recipient_email, html_content):
    """Background task to send email via Brevo HTTPS API"""
    api_key = os.getenv('BREVO_API_KEY')
    sender_email = os.getenv('MAIL_DEFAULT_SENDER', 'swayammaurya1908@gmail.com')
    
    if not api_key:
        print("ERROR: BREVO_API_KEY is missing from environment variables.")
        return

    url = "https://api.brevo.com/v3/smtp/email"
    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json"
    }
    payload = {
        "sender": {"email": sender_email, "name": "Share-it"},
        "to": [{"email": recipient_email}],
        "subject": subject,
        "htmlContent": html_content
    }

    try:
        # Send the POST request to Brevo over Port 443 (HTTPS)
        response = requests.post(url, json=payload, headers=headers)
        response.raise_for_status() # Raises an error if the API rejects it
        print(f"Successfully sent API email to {recipient_email}")
    except requests.exceptions.RequestException as e:
        print(f"==== BREVO API ERROR: {e} ====")
        if e.response is not None:
            print(f"Details: {e.response.text}")


def send_verification_email(user):
    """Send email verification link asynchronously."""
    verify_url = url_for('auth.verify_email', token=user.verification_token, _external=True)
    
    html = f"""
    <h2>Welcome to Share-it!</h2>
    <p>Hi {user.full_name},</p>
    <p>Thank you for registering. Please verify your email to activate your account.</p>
    <p><a href="{verify_url}" style="background-color: #0d6efd; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Verify Email</a></p>
    <p>Or copy this link: <code>{verify_url}</code></p>
    <p>This link expires in 24 hours.</p>
    <hr>
    <p><small>If you didn't register, please ignore this email.</small></p>
    """
    
    Thread(target=send_async_email, args=("Share-it: Verify Your Email", user.email, html)).start()


def send_password_reset_email(user):
    """Send password reset link asynchronously."""
    reset_url = url_for('auth.reset_password', token=user.reset_token, _external=True)
    
    html = f"""
    <h2>Password Reset Request</h2>
    <p>Hi {user.full_name},</p>
    <p>You requested a password reset. Click the link below to create a new password.</p>
    <p><a href="{reset_url}" style="background-color: #0d6efd; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Reset Password</a></p>
    <p>Or copy this link: <code>{reset_url}</code></p>
    <p>This link expires in 1 hour.</p>
    <p>If you didn't request this, you can safely ignore this email.</p>
    """
    
    Thread(target=send_async_email, args=("Share-it: Password Reset Request", user.email, html)).start()
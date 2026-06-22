"""
Authentication Routes - UPDATED for role-based registration
Register, Email Verification, Login, Password Reset
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, mail
from app.models import User
from app.utils.auth import (
    PasswordValidator, EmailValidator_Custom, validate_username, validate_registration
)
from flask_mail import Message
from datetime import datetime

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

# Branches available in the system
BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']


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
        roll_no = request.form.get('roll_no', '').strip() if role in ['student', 'student_admin'] else None
        
        # Basic validation
        if not full_name:
            flash('Full name required.', 'error')
            return redirect(url_for('auth.register'))
        
        if not email:
            flash('Email required.', 'error')
            return redirect(url_for('auth.register'))
        
        if role not in ['student', 'student_admin', 'teacher', 'parent']:
            flash('Invalid role selected.', 'error')
            return redirect(url_for('auth.register'))
        
        # Validate email
        if not EmailValidator.is_valid(email):
            flash('Invalid email format.', 'error')
            return redirect(url_for('auth.register'))
        
        # Check if email already exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return redirect(url_for('auth.register'))
        
        # Validate password match
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.register'))
        
        # Validate password strength
        pwd_validator = PasswordValidator(password)
        if not pwd_validator.is_valid():
            flash(f'Password too weak. {pwd_validator.get_errors()}', 'error')
            return redirect(url_for('auth.register'))
        
        # Role-specific validation
        if role in ['student', 'student_admin']:
            if not roll_no:
                flash('Roll number required for students.', 'error')
                return redirect(url_for('auth.register'))
            if not branch or branch not in BRANCHES:
                flash('Valid branch required.', 'error')
                return redirect(url_for('auth.register'))
        
        elif role == 'teacher':
            if not branch or branch not in BRANCHES:
                flash('Valid department required.', 'error')
                return redirect(url_for('auth.register'))
        
        elif role == 'parent':
            if not roll_no:
                flash('Child\'s roll number required.', 'error')
                return redirect(url_for('auth.register'))
            if not branch or branch not in BRANCHES:
                flash('Valid branch required.', 'error')
                return redirect(url_for('auth.register'))
        
        # Generate username from email
        username = email.split('@')[0]
        
        # Make username unique if needed
        existing = User.query.filter_by(username=username).first()
        if existing:
            counter = 1
            while User.query.filter_by(username=f"{username}{counter}").first():
                counter += 1
            username = f"{username}{counter}"
        
        try:
            # Create new user
            new_user = User(
                username=username,
                email=email,
                password=generate_password_hash(password),
                full_name=full_name,
                role=role,
                branch=branch,
                roll_no=roll_no if role in ['student', 'student_admin', 'parent'] else None,
                is_verified=False
            )
            
            db.session.add(new_user)
            db.session.commit()
            
            # Generate and send verification email
            verification_token = new_user.generate_verification_token()
            new_user.verification_token = verification_token
            new_user.verification_sent_at = datetime.utcnow()
            db.session.commit()
            
            # Send verification email
            send_verification_email(new_user)
            
            flash(f'✓ Account created! Check your email ({email}) to verify.', 'success')
            return redirect(url_for('auth.pending_verification', email=email))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Registration failed: {str(e)}', 'error')
            return redirect(url_for('auth.register'))
    
    return render_template('auth/register.html', branches=BRANCHES)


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
        session['full_name'] = user.full_name
        session.permanent = bool(remember_me)
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        flash(f'✓ Welcome back, {user.full_name}!', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('auth/login.html')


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
        
        pwd_validator = PasswordValidator(password)
        if not pwd_validator.is_valid():
            flash(f'Password too weak. {pwd_validator.get_errors()}', 'error')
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


# ── EMAIL HELPERS ──────────────────────────────────────────────────────────
def send_verification_email(user):
    """Send email verification link."""
    
    verify_url = url_for('auth.verify_email', token=user.verification_token, _external=True)
    
    msg = Message(
        subject='Share-it: Verify Your Email',
        recipients=[user.email],
        html=f"""
        <h2>Welcome to Share-it!</h2>
        <p>Hi {user.full_name},</p>
        <p>Thank you for registering. Please verify your email to activate your account.</p>
        <p><a href="{verify_url}" style="background-color: #0d6efd; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Verify Email</a></p>
        <p>Or copy this link: <code>{verify_url}</code></p>
        <p>This link expires in 24 hours.</p>
        <hr>
        <p><small>If you didn't register, please ignore this email.</small></p>
        """
    )
    mail.send(msg)


def send_password_reset_email(user):
    """Send password reset link."""
    
    reset_url = url_for('auth.reset_password', token=user.reset_token, _external=True)
    
    msg = Message(
        subject='Share-it: Password Reset Request',
        recipients=[user.email],
        html=f"""
        <h2>Password Reset Request</h2>
        <p>Hi {user.full_name},</p>
        <p>You requested a password reset. Click the link below to create a new password.</p>
        <p><a href="{reset_url}" style="background-color: #0d6efd; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Reset Password</a></p>
        <p>Or copy this link: <code>{reset_url}</code></p>
        <p>This link expires in 1 hour.</p>
        <p>If you didn't request this, you can safely ignore this email.</p>
        """
    )
    mail.send(msg)

# """
# Authentication Routes
# Register, Login, Email Verification, Password Reset
# """

# from flask import Blueprint, render_template, request, redirect, url_for, session, flash
# from werkzeug.security import generate_password_hash, check_password_hash
# from flask_mail import Message
# from app import db, mail
# from app.models import User
# from app.utils.auth import validate_registration, EmailValidator_Custom, PasswordValidator
# from datetime import datetime, timedelta

# auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

# # ==================== REGISTER ====================

# @auth_bp.route("/register", methods=["GET", "POST"])
# def register():
#     """User registration route"""
#     if request.method == "POST":
#         username = request.form.get("username", "").strip()
#         email = request.form.get("email", "").strip()
#         password = request.form.get("password", "")
#         password_confirm = request.form.get("password_confirm", "")
#         role = request.form.get("role", "student")
#         full_name = request.form.get("full_name", "").strip()
        
#         # Validate all inputs
#         is_valid, error_msg = validate_registration(username, email, password, password_confirm)
#         if not is_valid:
#             return render_template("auth/register.html", error=error_msg), 400
        
#         # Check if email already exists
#         if User.query.filter_by(email=email).first():
#             return render_template("auth/register.html", 
#                                  error="Email already registered. Try logging in."), 400
        
#         # Check if username already exists
#         if User.query.filter_by(username=username).first():
#             return render_template("auth/register.html", 
#                                  error="Username already taken. Choose another."), 400
        
#         try:
#             # Hash password
#             hashed_password = generate_password_hash(password, method="pbkdf2:sha256")
            
#             # Create new user
#             user = User(
#                 username=username,
#                 email=email,
#                 password=hashed_password,
#                 role=role,
#                 full_name=full_name,
#                 is_verified=False
#             )
            
#             # Generate verification token
#             user.verification_token = user.generate_verification_token()
#             user.verification_sent_at = datetime.utcnow()
            
#             db.session.add(user)
#             db.session.commit()
            
#             # Send verification email
#             send_verification_email(user)
            
#             flash(f"Registration successful! Check your email ({email}) to verify your account.", "success")
#             return redirect(url_for("auth.pending_verification", email=email))
        
#         except Exception as e:
#             db.session.rollback()
#             return render_template("auth/register.html", 
#                                  error=f"Registration failed: {str(e)}"), 500
    
#     return render_template("auth/register.html")


# # ==================== EMAIL VERIFICATION ====================

# @auth_bp.route("/pending-verification")
# def pending_verification():
#     """Show page asking user to verify email"""
#     email = request.args.get("email", "")
#     return render_template("auth/pending_verification.html", email=email)


# @auth_bp.route("/verify-email/<token>")
# def verify_email(token):
#     """Verify email using token from email link"""
#     try:
#         # Find user by verification token
#         user = User.query.filter_by(verification_token=token).first()
        
#         if not user:
#             flash("Invalid verification link. Please request a new one.", "error")
#             return redirect(url_for("auth.login"))
        
#         # Verify the token
#         if user.verify_email_token(token):
#             user.is_verified = True
#             user.verification_token = None
#             db.session.commit()
            
#             flash("Email verified successfully! You can now log in.", "success")
#             return redirect(url_for("auth.login"))
#         else:
#             flash("Verification link has expired. Please request a new one.", "error")
#             return redirect(url_for("auth.resend_verification", email=user.email))
    
#     except Exception as e:
#         flash(f"Verification failed: {str(e)}", "error")
#         return redirect(url_for("auth.login"))


# @auth_bp.route("/resend-verification", methods=["GET", "POST"])
# def resend_verification():
#     """Resend verification email"""
#     if request.method == "POST":
#         email = request.form.get("email", "").strip()
#         user = User.query.filter_by(email=email).first()
        
#         if not user:
#             flash("No account found with that email.", "error")
#             return render_template("auth/resend_verification.html")
        
#         if user.is_verified:
#             flash("Your email is already verified! You can log in.", "info")
#             return redirect(url_for("auth.login"))
        
#         try:
#             # Generate new token
#             user.verification_token = user.generate_verification_token()
#             user.verification_sent_at = datetime.utcnow()
#             db.session.commit()
            
#             # Send email
#             send_verification_email(user)
            
#             flash("Verification email sent! Check your inbox.", "success")
#             return redirect(url_for("auth.pending_verification", email=email))
        
#         except Exception as e:
#             flash(f"Failed to resend email: {str(e)}", "error")
    
#     email = request.args.get("email", "")
#     return render_template("auth/resend_verification.html", email=email)


# # ==================== LOGIN ====================

# @auth_bp.route("/login", methods=["GET", "POST"])
# def login():
#     """User login route"""
#     if request.method == "POST":
#         email = request.form.get("email", "").strip()
#         password = request.form.get("password", "")
#         remember_me = request.form.get("remember_me")
        
#         # Validate input
#         if not email or not password:
#             return render_template("auth/login.html", error="Email and password required."), 400
        
#         try:
#             # Get user
#             user = User.query.filter_by(email=email).first()
            
#             # Check if user exists and password is correct
#             if not user or not check_password_hash(user.password, password):
#                 return render_template("auth/login.html", 
#                                      error="Invalid email or password."), 401
            
#             # Check if email is verified
#             if not user.is_verified:
#                 flash("Please verify your email first. Resending verification link...", "warning")
#                 return redirect(url_for("auth.resend_verification", email=email))
            
#             # Check if account is active
#             if not user.is_active:
#                 return render_template("auth/login.html", 
#                                      error="Your account has been deactivated."), 403
            
#             # Update last login
#             user.last_login = datetime.utcnow()
#             db.session.commit()
            
#             # Create session
#             session.permanent = bool(remember_me)
#             session["user_id"] = user.id
#             session["username"] = user.username
#             session["email"] = user.email
#             session["role"] = user.role
#             session["full_name"] = user.full_name
            
#             flash(f"Welcome back, {user.username}!", "success")
            
#             # Redirect based on role
#             if user.role == "teacher":
#                 return redirect(url_for("main.index"))  # Change to teacher.dashboard when created
#             elif user.role == "parent":
#                 return redirect(url_for("main.index"))  # Change to parent.dashboard when created
#             else:
#                 return redirect(url_for("main.index"))  # Change to student.dashboard when created
        
#         except Exception as e:
#             return render_template("auth/login.html", 
#                                  error=f"Login failed: {str(e)}"), 500
    
#     return render_template("auth/login.html")


# # ==================== PASSWORD RESET ====================

# @auth_bp.route("/forgot-password", methods=["GET", "POST"])
# def forgot_password():
#     """Request password reset link"""
#     if request.method == "POST":
#         email = request.form.get("email", "").strip()
        
#         user = User.query.filter_by(email=email).first()
        
#         # Always show success message (security: don't reveal if email exists)
#         flash("If an account exists with that email, a reset link has been sent.", "info")
        
#         if user:
#             try:
#                 # Generate reset token
#                 user.reset_token = user.generate_password_reset_token()
#                 user.reset_token_expires = datetime.utcnow() + timedelta(hours=1)
#                 db.session.commit()
                
#                 # Send reset email
#                 send_password_reset_email(user)
            
#             except Exception as e:
#                 print(f"Error sending reset email: {str(e)}")
        
#         return redirect(url_for("auth.login"))
    
#     return render_template("auth/forgot_password.html")


# @auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
# def reset_password(token):
#     """Reset password using token"""
#     # Find user by reset token
#     user = User.query.filter_by(reset_token=token).first()
    
#     if not user or not user.reset_token_expires or user.reset_token_expires < datetime.utcnow():
#         flash("Password reset link has expired. Please request a new one.", "error")
#         return redirect(url_for("auth.forgot_password"))
    
#     if request.method == "POST":
#         password = request.form.get("password", "")
#         password_confirm = request.form.get("password_confirm", "")
        
#         # Validate password
#         is_valid, msg = PasswordValidator.validate(password)
#         if not is_valid:
#             return render_template("auth/reset_password.html", token=token, error=msg), 400
        
#         # Check passwords match
#         if password != password_confirm:
#             return render_template("auth/reset_password.html", token=token, 
#                                  error="Passwords do not match."), 400
        
#         try:
#             # Update password
#             user.password = generate_password_hash(password, method="pbkdf2:sha256")
#             user.reset_token = None
#             user.reset_token_expires = None
#             db.session.commit()
            
#             flash("Password reset successful! You can now log in with your new password.", "success")
#             return redirect(url_for("auth.login"))
        
#         except Exception as e:
#             flash(f"Password reset failed: {str(e)}", "error")
    
#     return render_template("auth/reset_password.html", token=token)


# # ==================== LOGOUT ====================

# @auth_bp.route("/logout")
# def logout():
#     """Log out user"""
#     username = session.get("username", "User")
#     session.clear()
#     flash(f"Goodbye, {username}! You have been logged out.", "info")
#     return redirect(url_for("main.index"))


# # ==================== EMAIL SENDING FUNCTIONS ====================

# def send_verification_email(user):
#     """Send email verification link"""
#     verify_url = url_for('auth.verify_email', token=user.verification_token, _external=True)
    
#     msg = Message(
#         subject='Verify Your Email - Share-it',
#         recipients=[user.email],
#         html=f"""
#         <html>
#             <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
#                 <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
#                     <h2 style="color: #1976d2; margin-bottom: 20px;">Welcome to Share-it, {user.username}!</h2>
#                     <p style="color: #333; font-size: 16px; line-height: 1.6;">
#                         Thank you for signing up. Please verify your email address by clicking the button below:
#                     </p>
#                     <div style="text-align: center; margin: 30px 0;">
#                         <a href="{verify_url}" style="display: inline-block; padding: 12px 30px; background-color: #1976d2; color: white; text-decoration: none; border-radius: 4px; font-weight: bold;">
#                             Verify Email
#                         </a>
#                     </div>
#                     <p style="color: #666; font-size: 14px; margin-top: 20px;">
#                         Or copy this link: <a href="{verify_url}" style="color: #1976d2;">{verify_url}</a>
#                     </p>
#                     <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
#                     <p style="color: #999; font-size: 12px;">
#                         This link will expire in 24 hours.<br>
#                         If you didn't create this account, please ignore this email.
#                     </p>
#                 </div>
#             </body>
#         </html>
#         """
#     )
    
#     try:
#         mail.send(msg)
#     except Exception as e:
#         print(f"Error sending email: {e}")
#         raise


# def send_password_reset_email(user):
#     """Send password reset email"""
#     reset_url = url_for('auth.reset_password', token=user.reset_token, _external=True)
    
#     msg = Message(
#         subject='Reset Your Password - Share-it',
#         recipients=[user.email],
#         html=f"""
#         <html>
#             <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
#                 <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
#                     <h2 style="color: #d32f2f; margin-bottom: 20px;">Password Reset Request</h2>
#                     <p style="color: #333; font-size: 16px; line-height: 1.6;">
#                         You requested to reset your password. Click the button below to proceed:
#                     </p>
#                     <div style="text-align: center; margin: 30px 0;">
#                         <a href="{reset_url}" style="display: inline-block; padding: 12px 30px; background-color: #d32f2f; color: white; text-decoration: none; border-radius: 4px; font-weight: bold;">
#                             Reset Password
#                         </a>
#                     </div>
#                     <p style="color: #666; font-size: 14px; margin-top: 20px;">
#                         Or copy this link: <a href="{reset_url}" style="color: #1976d2;">{reset_url}</a>
#                     </p>
#                     <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
#                     <p style="color: #999; font-size: 12px;">
#                         This link will expire in 1 hour.<br>
#                         If you didn't request this, please ignore this email and your password will remain unchanged.
#                     </p>
#                 </div>
#             </body>
#         </html>
#         """
#     )
    
#     try:
#         mail.send(msg)
#     except Exception as e:
#         print(f"Error sending email: {e}")
#         raise

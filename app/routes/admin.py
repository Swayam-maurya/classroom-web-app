"""
Admin Routes - v2
Adds: Pending Content Manager (student_admin) approval workflow
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import User ,Group

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']
YEARS = [1, 2, 3, 4]

def require_admin():
    if not session.get('user_id') or session.get('role') != 'admin':
        flash('Admin access required.', 'error')
        return False
    return True

# ── ADMIN DASHBOARD ────────────────────────────────────────────────────────
@admin_bp.route('/')
def dashboard():
    if not require_admin():
        return redirect(url_for('main.index'))
 
    total_users = User.query.count()
    students = User.query.filter_by(role='student').count()
    student_admins = User.query.filter_by(role='student_admin').count()
    teachers = User.query.filter_by(role='teacher').count()
    parents = User.query.filter_by(role='parent').count()
    admins = User.query.filter_by(role='admin').count()
    pending_requests = User.query.filter_by(requested_student_admin=True).count()
 
    # Branch x Year matrix (student counts)
    matrix = {}
    for b in BRANCHES:
        matrix[b] = {}
        for y in YEARS:
            matrix[b][y] = User.query.filter_by(branch=b, year=y, role='student').count() + \
                            User.query.filter_by(branch=b, year=y, role='student_admin').count()
 
    stats = {
        'total_users': total_users, 'students': students, 'student_admins': student_admins,
        'teachers': teachers, 'parents': parents, 'admins': admins,
        'pending_requests': pending_requests, 'matrix': matrix,
    }
 
    return render_template('admin/dashboard.html', stats=stats, branches=BRANCHES, years=YEARS)
 
 
# ── CLASSROOM CHAT BROWSER ──────────────────────────────────────────────────
@admin_bp.route('/classrooms')
def classroom_chats():
    """Browse all classroom chat groups for oversight (admin doesn't auto-join them)."""
 
    if not require_admin():
        return redirect(url_for('main.index'))
 
    groups = Group.query.order_by(Group.branch, Group.year, Group.group_type).all()
 
    # Organize by (branch, year)
    classrooms = {}
    for g in groups:
        key = (g.branch, g.year)
        classrooms.setdefault(key, []).append(g)
 
    return render_template('admin/classroom_chats.html', classrooms=classrooms)
 
 
# ── PENDING CONTENT MANAGER REQUESTS ───────────────────────────────────────
@admin_bp.route('/pending-requests')
def pending_requests():
    if not require_admin():
        return redirect(url_for('main.index'))
    requests = User.query.filter_by(requested_student_admin=True).order_by(User.created_at.desc()).all()
    return render_template('admin/pending_requests.html', requests=requests)
 
 
@admin_bp.route('/approve-student-admin/<int:user_id>', methods=['POST'])
def approve_student_admin(user_id):
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
 
    user = User.query.get(user_id)
    if not user or not user.requested_student_admin:
        return jsonify({'success': False, 'error': 'No pending request for this user'}), 400
 
    try:
        user.role = 'student_admin'
        user.requested_student_admin = False
        db.session.commit()
        return jsonify({'success': True, 'message': f'{user.full_name} approved as Content Manager'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
@admin_bp.route('/reject-student-admin/<int:user_id>', methods=['POST'])
def reject_student_admin(user_id):
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
 
    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'error': 'User not found'}), 404
 
    try:
        user.requested_student_admin = False
        db.session.commit()
        return jsonify({'success': True, 'message': f'Request from {user.full_name} declined'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
@admin_bp.route('/revoke-student-admin/<int:user_id>', methods=['POST'])
def revoke_student_admin(user_id):
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
 
    user = User.query.get(user_id)
    if not user or user.role != 'student_admin':
        return jsonify({'success': False, 'error': 'User is not a Content Manager'}), 400
 
    try:
        user.role = 'student'
        db.session.commit()
        return jsonify({'success': True, 'message': f'{user.full_name} demoted to Student'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
# ── MANAGE USERS ───────────────────────────────────────────────────────────
@admin_bp.route('/users')
def manage_users():
    if not require_admin():
        return redirect(url_for('main.index'))
 
    branch_filter = request.args.get('branch', '').strip()
    year_filter = request.args.get('year', '').strip()
    role_filter = request.args.get('role', '').strip()
 
    query = User.query
    if branch_filter:
        query = query.filter_by(branch=branch_filter)
    if year_filter:
        query = query.filter_by(year=int(year_filter))
    if role_filter:
        query = query.filter_by(role=role_filter)
 
    users = query.order_by(User.created_at.desc()).all()
 
    return render_template('admin/manage_users.html', users=users, branches=BRANCHES, years=YEARS,
                            selected_branch=branch_filter, selected_year=year_filter, selected_role=role_filter)
 
 
@admin_bp.route('/user/<int:user_id>/delete', methods=['POST'])
def delete_user(user_id):
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    if user_id == session.get('user_id'):
        return jsonify({'success': False, 'error': 'Cannot delete your own account'}), 400
 
    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'error': 'User not found'}), 404
 
    try:
        # --- FIX: Clean up related database records before deleting the user ---
        from app.models import GroupMemberStatus, MessageReaction
        
        # 1. Delete their chat read statuses
        GroupMemberStatus.query.filter_by(user_id=user.id).delete()
        
        # 2. Delete any emoji reactions they left on messages
        MessageReaction.query.filter_by(user_id=user.id).delete()
        
        # 3. Remove them from all chat groups (Many-to-Many relationship)
        user.groups = []
        
        # Now it is safe to delete the user!
        db.session.delete(user)
        db.session.commit()
        return jsonify({'success': True, 'message': 'User deleted'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
@admin_bp.route('/user/<int:user_id>/role', methods=['POST'])
def update_user_role(user_id):
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    if user_id == session.get('user_id'):
        return jsonify({'success': False, 'error': 'Cannot change your own role'}), 400
 
    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'error': 'User not found'}), 404
 
    new_role = request.form.get('role')
    if new_role not in ['student', 'student_admin', 'teacher', 'parent', 'admin']:
        return jsonify({'success': False, 'error': 'Invalid role'}), 400
 
    try:
        user.role = new_role
        if new_role != 'student':
            user.requested_student_admin = False
        db.session.commit()
        return jsonify({'success': True, 'message': f'Role updated to {new_role}'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 

import csv
import io
import secrets
import string
from flask import request, render_template, flash, redirect, url_for, session, jsonify
from werkzeug.security import generate_password_hash
 
BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']
YEARS = [1, 2, 3, 4]
 
 
def generate_temp_password(length=10):
    """Generates a secure temporary password that satisfies all our validators."""
    chars = string.ascii_letters + string.digits + '!@#$'
    while True:
        pwd = ''.join(secrets.choice(chars) for _ in range(length))
        # Validate: upper, lower, digit, special
        if (any(c.isupper() for c in pwd) and
            any(c.islower() for c in pwd) and
            any(c.isdigit() for c in pwd) and
            any(c in '!@#$' for c in pwd)):
            return pwd
 
 
@admin_bp.route('/bulk-import', methods=['GET', 'POST'])
def bulk_import():
    """Bulk import students, teachers, or parents from a CSV file."""
 
    if not require_admin():
        return redirect(url_for('main.index'))
 
    if request.method == 'POST':
        if 'csv_file' not in request.files or request.files['csv_file'].filename == '':
            flash('Please select a CSV file.', 'error')
            return redirect(url_for('admin.bulk_import'))
 
        csv_file = request.files['csv_file']
        default_role = request.form.get('default_role', 'student')
        send_emails = request.form.get('send_emails') == 'on'
        auto_verify = request.form.get('auto_verify') == 'on'
 
        content = csv_file.read().decode('utf-8-sig')  # utf-8-sig handles Excel BOM
        reader = csv.DictReader(io.StringIO(content))
 
        # Validate headers
        required_cols = {'full_name', 'email'}
        if not required_cols.issubset(set(reader.fieldnames or [])):
            flash(f'CSV must have at least these columns: {", ".join(required_cols)}. Got: {", ".join(reader.fieldnames or [])}', 'error')
            return redirect(url_for('admin.bulk_import'))
 
        results = {'created': [], 'skipped': [], 'errors': []}
 
        for i, row in enumerate(reader, start=2):  # start=2 because row 1 = header
            full_name = row.get('full_name', '').strip()
            email = row.get('email', '').strip()
            role = row.get('role', default_role).strip()
            branch = row.get('branch', '').strip()
            year_raw = row.get('year', '').strip()
            roll_no = row.get('roll_no', '').strip()
 
            # Basic validation
            if not full_name or not email:
                results['errors'].append(f'Row {i}: Missing full_name or email')
                continue
 
            if role not in ['student', 'student_admin', 'teacher', 'parent']:
                role = default_role
 
            year = None
            if year_raw and year_raw.isdigit() and int(year_raw) in YEARS:
                year = int(year_raw)
 
            if branch not in BRANCHES:
                branch = None
 
            # Skip if email already exists
            from app.models import User
            if User.query.filter_by(email=email).first():
                results['skipped'].append(f'{full_name} ({email}) — already exists')
                continue
 
            # Generate username
            username = email.split('@')[0]
            from app.models import User as U
            existing = U.query.filter_by(username=username).first()
            if existing:
                counter = 1
                while U.query.filter_by(username=f"{username}{counter}").first():
                    counter += 1
                username = f"{username}{counter}"
 
            temp_password = generate_temp_password()
 
            try:
                new_user = User(
                    username=username,
                    email=email,
                    password=generate_password_hash(temp_password),
                    full_name=full_name,
                    role=role,
                    branch=branch,
                    year=year,
                    roll_no=roll_no or None,
                    is_verified=auto_verify,
                    requested_student_admin=False
                )
                db.session.add(new_user)
                db.session.flush()  # get id without committing
 
                results['created'].append({
                    'name': full_name,
                    'email': email,
                    'role': role,
                    'branch': branch,
                    'year': year,
                    'temp_password': temp_password
                })
 
            except Exception as e:
                db.session.rollback()
                results['errors'].append(f'Row {i} ({email}): {str(e)}')
                continue
 
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            flash(f'Database error during commit: {str(e)}', 'error')
            return redirect(url_for('admin.bulk_import'))
 
        return render_template(
            'admin/import_results.html',
            results=results,
            send_emails=send_emails
        )
 
    return render_template('admin/bulk_import.html', branches=BRANCHES, years=YEARS)
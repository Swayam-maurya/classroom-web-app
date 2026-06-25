"""
Admin Routes - v2
Adds: Pending Content Manager (student_admin) approval workflow
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import User

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']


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
    pending_requests = User.query.filter_by(requested_student_admin=True).count()

    branch_counts = {}
    for b in BRANCHES:
        branch_counts[b] = User.query.filter_by(branch=b).count()

    stats = {
        'total_users': total_users,
        'students': students,
        'student_admins': student_admins,
        'teachers': teachers,
        'parents': parents,
        'admins': admins,
        'pending_requests': pending_requests,
        'branch_counts': branch_counts,
    }

    return render_template('admin/dashboard.html', stats=stats)


# ── PENDING CONTENT MANAGER REQUESTS ───────────────────────────────────────
# @admin_bp.route('/permissions')
# def pending_requests():
#     """List students who requested Content Manager (student_admin) access."""

#     if not require_admin():
#         return redirect(url_for('main.index'))

#     requests = User.query.filter_by(requested_student_admin=True).order_by(User.created_at.desc()).all()

#     return render_template('admin/permissions.html', requests=requests)

 
# ── PENDING CONTENT MANAGER REQUESTS ───────────────────────────────────────
@admin_bp.route('/pending-requests')
def pending_requests():
    """List students who requested Content Manager (student_admin) access."""
 
    if not require_admin():
        return redirect(url_for('main.index'))
 
    requests = User.query.filter_by(requested_student_admin=True).order_by(User.created_at.desc()).all()
 
    return render_template('admin/pending_requests.html', requests=requests)


@admin_bp.route('/approve-student-admin/<int:user_id>', methods=['POST'])
def approve_student_admin(user_id):
    """Approve a student's request to become a Content Manager."""

    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403

    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'error': 'User not found'}), 404

    if not user.requested_student_admin:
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
    """Reject a student's request — they remain a regular student."""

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


# ── REVOKE CONTENT MANAGER STATUS ──────────────────────────────────────────
@admin_bp.route('/revoke-student-admin/<int:user_id>', methods=['POST'])
def revoke_student_admin(user_id):
    """Demote a student_admin back to regular student."""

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
    role_filter = request.args.get('role', '').strip()

    query = User.query
    if branch_filter:
        query = query.filter_by(branch=branch_filter)
    if role_filter:
        query = query.filter_by(role=role_filter)

    users = query.order_by(User.created_at.desc()).all()

    return render_template('admin/users.html', users=users, branches=BRANCHES,
                            selected_branch=branch_filter, selected_role=role_filter)


# ── DELETE USER ────────────────────────────────────────────────────────────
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
        db.session.delete(user)
        db.session.commit()
        return jsonify({'success': True, 'message': 'User deleted'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── UPDATE USER ROLE ───────────────────────────────────────────────────────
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


# ── VIEW TEACHER-PARENT CHAT (oversight) ───────────────────────────────────
@admin_bp.route('/teacher-chat')
def teacher_chat():
    if not require_admin():
        return redirect(url_for('main.index'))

    from app.models import Group
    tp_group = Group.query.filter_by(group_type='teacher_parent').first()

    if tp_group:
        return redirect(url_for('chat.view_group', group_id=tp_group.id))
    else:
        flash('Teacher-Parent Connect group not yet created. Visit /chat as any user first.', 'warning')
        return redirect(url_for('admin.dashboard'))
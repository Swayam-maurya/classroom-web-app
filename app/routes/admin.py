"""
Admin Routes
Manage permissions, user roles, etc.
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import User

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def require_admin():
    """Middleware to check if user is admin."""
    if not session.get('user_id') or session.get('role') != 'admin':
        flash('Admin access required.', 'error')
        return False
    return True


# ── ADMIN DASHBOARD ────────────────────────────────────────────────────────
@admin_bp.route('/')
def dashboard():
    """Admin dashboard."""
    
    if not require_admin():
        return redirect(url_for('main.index'))
    
    total_users = User.query.count()
    students = User.query.filter_by(role='student').count()
    teachers = User.query.filter_by(role='teacher').count()
    admins = User.query.filter_by(role='admin').count()
    
    # Count students with permissions
    students_with_upload = User.query.filter_by(role='student', can_upload_notes=True).count()
    students_with_events = User.query.filter_by(role='student', can_create_events=True).count()
    
    stats = {
        'total_users': total_users,
        'students': students,
        'teachers': teachers,
        'admins': admins,
        'students_with_upload': students_with_upload,
        'students_with_events': students_with_events,
    }
    
    return render_template('admin/dashboard.html', stats=stats)


# ── MANAGE STUDENT PERMISSIONS ─────────────────────────────────────────────
@admin_bp.route('/permissions')
def manage_permissions():
    """Manage which students can upload notes and create events."""
    
    if not require_admin():
        return redirect(url_for('main.index'))
    
    # Get all students
    students = User.query.filter_by(role='student').order_by(User.full_name).all()
    
    return render_template('admin/permissions.html', students=students)


# ── TOGGLE STUDENT PERMISSION ──────────────────────────────────────────────
@admin_bp.route('/student/<int:user_id>/toggle-upload', methods=['POST'])
def toggle_upload(user_id):
    """Toggle upload permission for a student."""
    
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    
    user = User.query.get(user_id)
    if not user or user.role != 'student':
        return jsonify({'success': False, 'error': 'User not found'}), 404
    
    try:
        user.can_upload_notes = not user.can_upload_notes
        db.session.commit()
        
        return jsonify({
            'success': True,
            'can_upload': user.can_upload_notes,
            'message': f"Upload permission {'granted' if user.can_upload_notes else 'revoked'}"
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@admin_bp.route('/student/<int:user_id>/toggle-events', methods=['POST'])
def toggle_events(user_id):
    """Toggle event creation permission for a student."""
    
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    
    user = User.query.get(user_id)
    if not user or user.role != 'student':
        return jsonify({'success': False, 'error': 'User not found'}), 404
    
    try:
        user.can_create_events = not user.can_create_events
        db.session.commit()
        
        return jsonify({
            'success': True,
            'can_events': user.can_create_events,
            'message': f"Event permission {'granted' if user.can_create_events else 'revoked'}"
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── MANAGE USERS ───────────────────────────────────────────────────────────
@admin_bp.route('/users')
def manage_users():
    """View and manage all users."""
    
    if not require_admin():
        return redirect(url_for('main.index'))
    
    users = User.query.order_by(User.created_at.desc()).all()
    
    return render_template('admin/users.html', users=users)


# ── DELETE USER ────────────────────────────────────────────────────────────
@admin_bp.route('/user/<int:user_id>/delete', methods=['POST'])
def delete_user(user_id):
    """Delete a user (admin only)."""
    
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    
    # Don't allow deleting yourself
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
    """Update user role."""
    
    if not require_admin():
        return jsonify({'success': False, 'error': 'Admin required'}), 403
    
    # Don't allow changing your own role
    if user_id == session.get('user_id'):
        return jsonify({'success': False, 'error': 'Cannot change your own role'}), 400
    
    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'error': 'User not found'}), 404
    
    new_role = request.form.get('role')
    if new_role not in ['student', 'teacher', 'parent', 'admin']:
        return jsonify({'success': False, 'error': 'Invalid role'}), 400
    
    try:
        user.role = new_role
        
        # Reset permissions for non-students
        if new_role != 'student':
            user.can_upload_notes = False
            user.can_create_events = False
        
        db.session.commit()
        return jsonify({'success': True, 'message': f'Role updated to {new_role}'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── VIEW TEACHER/PARENT CHAT ──────────────────────────────────────────────
@admin_bp.route('/teacher-chat')
def teacher_chat():
    """Admin view of Teacher-Parent Connect chat (for oversight)."""
 
    if not require_admin():
        return redirect(url_for('main.index'))
 
    from app.models import Group
    # ✅ UPDATED: matches the new restructured group name
    tp_group = Group.query.filter_by(group_type='teacher_parent').first()
 
    if tp_group:
        return redirect(url_for('chat.view_group', group_id=tp_group.id))
    else:
        flash('Teacher-Parent Connect group not yet created. Visit /chat as any user first.', 'warning')
        return redirect(url_for('admin.dashboard'))
"""
Group Chat Routes - RESTRUCTURED
Two core chat groups per classroom:
  1. Student Discussion  -> students + student_admins ONLY
  2. Teacher-Parent Connect -> teachers + parents ONLY
Admin can see/access both for oversight.
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Group, Message, User
from datetime import datetime

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')

def get_or_create_classroom_groups(branch, year):
    """Find or create the Student Discussion + Teacher-Parent Connect groups
    for a given (branch, year) classroom."""
 
    student_name = f"{branch} Year{year} - Student Discussion"
    tp_name = f"{branch} Year{year} - Teacher-Parent Connect"
 
    student_group = Group.query.filter_by(name=student_name).first()
    if not student_group:
        student_group = Group(
            name=student_name, group_type='students', branch=branch, year=year,
            description=f'Student-only chat for {branch} Year {year}. Ask questions, request notes.'
        )
        db.session.add(student_group)
 
    tp_group = Group.query.filter_by(name=tp_name).first()
    if not tp_group:
        tp_group = Group(
            name=tp_name, group_type='teacher_parent', branch=branch, year=year,
            description=f'Teacher-Parent chat for {branch} Year {year}.'
        )
        db.session.add(tp_group)
 
    db.session.commit()
    return student_group, tp_group
 
 
def find_linked_student_for_parent(parent_user):
    """Same lookup used in app/routes/parent.py — kept local to avoid
    circular imports between blueprints."""
    if not parent_user.roll_no or not parent_user.branch:
        return None
    return User.query.filter(
        User.role.in_(['student', 'student_admin']),
        User.roll_no == parent_user.roll_no,
        User.branch == parent_user.branch
    ).first()
 
 
def get_user_groups():
    """Resolve + auto-enroll the current user into their classroom's group(s)."""
 
    user_id = session.get('user_id')
    if not user_id:
        return []
 
    user = User.query.get(user_id)
    if not user:
        return []
 
    # Admin uses the dedicated classroom browser instead of auto-joining everything
    if user.role == 'admin':
        return []
 
    target_groups = []
 
    if user.role in ['student', 'student_admin']:
        if user.branch and user.year:
            student_group, _ = get_or_create_classroom_groups(user.branch, user.year)
            target_groups = [student_group]
 
    elif user.role == 'teacher':
        if user.branch and user.year:
            _, tp_group = get_or_create_classroom_groups(user.branch, user.year)
            target_groups = [tp_group]
 
    elif user.role == 'parent':
        child = find_linked_student_for_parent(user)
        if child and child.branch and child.year:
            _, tp_group = get_or_create_classroom_groups(child.branch, child.year)
            target_groups = [tp_group]
 
    changed = False
    for g in target_groups:
        if user not in g.members:
            g.members.append(user)
            changed = True
    if changed:
        db.session.commit()
 
    return user.groups
 
 
# ── LIST GROUPS ────────────────────────────────────────────────────────────
@chat_bp.route('/')
def chat_list():
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
 
    user = User.query.get(session.get('user_id'))
 
    if user.role == 'admin':
        # Admin gets the classroom browser instead of a personal chat list
        return redirect(url_for('admin.classroom_chats'))
 
    groups = get_user_groups()
 
    if not groups:
        flash(
            'No classroom chat available yet. ' +
            ('Make sure your child has registered with the correct roll number/branch.'
             if user.role == 'parent' else
             'Your classroom (branch + year) may not be set up correctly — contact admin.'),
            'warning'
        )
 
    group_stats = {
        g.id: {
            'message_count': Message.query.filter_by(group_id=g.id).count(),
            'member_count': len(g.members),
            'unread': 0
        } for g in groups
    }
 
    return render_template('chat/list.html', groups=groups, stats=group_stats)
 
 
# ── VIEW GROUP CHAT ────────────────────────────────────────────────────────
@chat_bp.route('/group/<int:group_id>')
def view_group(group_id):
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
 
    group = Group.query.get_or_404(group_id)
    user = User.query.get(session.get('user_id'))
    is_admin = (user.role == 'admin')
 
    if user not in group.members and not is_admin:
        flash('You are not a member of this group.', 'error')
        return redirect(url_for('chat.chat_list'))
 
    messages = Message.query.filter_by(group_id=group_id).order_by(Message.created_at.desc()).limit(50).all()
    messages.reverse()
 
    return render_template(
        'chat/group.html', group=group, messages=messages, user_id=user.id,
        is_admin_viewing=is_admin and user not in group.members
    )
 
 
# ── SEND MESSAGE ───────────────────────────────────────────────────────────
@chat_bp.route('/send', methods=['POST'])
def send_message():
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
 
    data = request.get_json()
    group_id = data.get('group_id')
    content = data.get('content', '').strip()
 
    if not content:
        return jsonify({'success': False, 'error': 'Empty message'}), 400
    if len(content) > 5000:
        return jsonify({'success': False, 'error': 'Message too long (max 5000 chars)'}), 400
 
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Group not found'}), 404
 
    user = User.query.get(session.get('user_id'))
 
    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member of this group'}), 403
 
    try:
        message = Message(content=content, author_id=user.id, group_id=group_id)
        db.session.add(message)
        db.session.commit()
        return jsonify({'success': True, 'message_id': message.id, 'timestamp': message.created_at.isoformat()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
# ── API: GET MESSAGES ──────────────────────────────────────────────────────
@chat_bp.route('/api/messages/<int:group_id>')
def api_get_messages(group_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
 
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Group not found'}), 404
 
    user = User.query.get(session.get('user_id'))
    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member'}), 403
 
    messages = Message.query.filter_by(group_id=group_id).order_by(Message.created_at.asc()).all()
 
    return jsonify([{
        'id': m.id, 'author': m.author.username, 'author_full': m.author.full_name or m.author.username,
        'author_role': m.author.role, 'content': m.content, 'timestamp': m.created_at.isoformat(),
        'time_display': m.created_at.strftime('%H:%M'), 'date_display': m.created_at.strftime('%d %b %Y'),
        'is_author': m.author_id == user.id
    } for m in messages])
 
 
# ── DELETE MESSAGE ─────────────────────────────────────────────────────────
@chat_bp.route('/message/<int:message_id>/delete', methods=['POST'])
def delete_message(message_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
 
    message = Message.query.get_or_404(message_id)
    user_id = session.get('user_id')
 
    if message.author_id != user_id and session.get('role') != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403
 
    try:
        db.session.delete(message)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
# ── GROUP INFO ─────────────────────────────────────────────────────────────
@chat_bp.route('/group/<int:group_id>/info')
def group_info(group_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
 
    group = Group.query.get_or_404(group_id)
    user = User.query.get(session.get('user_id'))
 
    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member'}), 403
 
    return jsonify({
        'success': True, 'name': group.name, 'description': group.description,
        'type': group.group_type, 'branch': group.branch, 'year': group.year,
        'members': [{'id': m.id, 'username': m.username, 'full_name': m.full_name or m.username, 'role': m.role} for m in group.members],
        'message_count': Message.query.filter_by(group_id=group_id).count()
    })
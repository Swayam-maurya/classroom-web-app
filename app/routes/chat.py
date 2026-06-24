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

# ── Default Groups (Restructured) ──────────────────────────────────────────
DEFAULT_GROUPS = [
    {
        'name': 'Student Discussion',
        'type': 'students',
        'desc': 'Students-only space. Ask questions, request notes, discuss with classmates.'
    },
    {
        'name': 'Teacher-Parent Connect',
        'type': 'teacher_parent',
        'desc': 'Teachers and parents discuss student progress, events, and announcements.'
    },
]


def init_default_groups():
    """Create default groups if they don't exist."""
    for group_data in DEFAULT_GROUPS:
        if not Group.query.filter_by(name=group_data['name']).first():
            group = Group(
                name=group_data['name'],
                group_type=group_data['type'],
                description=group_data['desc']
            )
            db.session.add(group)
    db.session.commit()


def get_target_group_names(role):
    """Decide which default group(s) a role should belong to."""
    if role in ['student', 'student_admin']:
        return ['Student Discussion']
    elif role in ['teacher', 'parent']:
        return ['Teacher-Parent Connect']
    elif role == 'admin':
        # Admin gets oversight access to BOTH groups
        return ['Student Discussion', 'Teacher-Parent Connect']
    return []


def get_user_groups():
    """Get all groups the current user is a member of (auto-enrolling as needed)."""
    user_id = session.get('user_id')
    if not user_id:
        return []

    user = User.query.get(user_id)
    if not user:
        return []

    init_default_groups()

    target_names = get_target_group_names(user.role)
    changed = False

    for name in target_names:
        group = Group.query.filter_by(name=name).first()
        if group and user not in group.members:
            group.members.append(user)
            changed = True

    if changed:
        db.session.commit()

    return user.groups

# ── CREATE GROUP ───────────────────────────────────────────────────────────
@chat_bp.route('/create', methods=['GET', 'POST'])
def create_group():
    """Allow teachers and admins to create custom groups."""
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
        
    if session.get('role') not in ['teacher', 'admin']:
        flash('Only teachers and admins can create custom groups.', 'error')
        return redirect(url_for('chat.chat_list'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        group_type = request.form.get('group_type', 'class')

        if not name:
            flash('Group name is required.', 'error')
            return redirect(url_for('chat.create_group'))

        try:
            new_group = Group(name=name, description=description, group_type=group_type)
            # Add the creator to the group immediately
            user = User.query.get(session.get('user_id'))
            new_group.members.append(user)
            
            db.session.add(new_group)
            db.session.commit()
            
            flash(f'Group "{name}" created successfully!', 'success')
            return redirect(url_for('chat.view_group', group_id=new_group.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating group: {str(e)}', 'error')
            return redirect(url_for('chat.create_group'))

    return render_template('chat/create.html')


# ── LIST GROUPS ────────────────────────────────────────────────────────────
@chat_bp.route('/')
def chat_list():
    """Display all groups user is in."""

    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))

    groups = get_user_groups()

    group_stats = {}
    for group in groups:
        group_stats[group.id] = {
            'message_count': Message.query.filter_by(group_id=group.id).count(),
            'member_count': len(group.members)
        }

    return render_template('chat/list.html', groups=groups, stats=group_stats)


# ── VIEW GROUP CHAT ────────────────────────────────────────────────────────
@chat_bp.route('/group/<int:group_id>')
def view_group(group_id):
    """View chat for a specific group."""

    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))

    group = Group.query.get_or_404(group_id)
    user_id = session.get('user_id')
    user = User.query.get(user_id)

    # Admins get oversight access even if not explicitly a member
    is_admin = (user.role == 'admin')

    if user not in group.members and not is_admin:
        flash('You are not a member of this group.', 'error')
        return redirect(url_for('chat.chat_list'))

    messages = Message.query.filter_by(group_id=group_id).order_by(
        Message.created_at.desc()
    ).limit(50).all()
    messages.reverse()

    return render_template(
        'chat/group.html',
        group=group,
        messages=messages,
        user_id=user_id,
        is_admin_viewing=is_admin and user not in group.members
    )


# ── SEND MESSAGE ───────────────────────────────────────────────────────────
@chat_bp.route('/send', methods=['POST'])
def send_message():
    """Send a message to a group."""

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

    user_id = session.get('user_id')
    user = User.query.get(user_id)

    # Admins can post for oversight; otherwise must be a member
    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member of this group'}), 403

    try:
        message = Message(
            content=content,
            author_id=user_id,
            group_id=group_id
        )
        db.session.add(message)
        db.session.commit()

        return jsonify({
            'success': True,
            'message_id': message.id,
            'timestamp': message.created_at.isoformat()
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── API: GET MESSAGES (POLLING) ────────────────────────────────────────────
@chat_bp.route('/api/messages/<int:group_id>')
def api_get_messages(group_id):
    """Get messages for a group (JSON). Used by JS polling."""

    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401

    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Group not found'}), 404

    user_id = session.get('user_id')
    user = User.query.get(user_id)

    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member'}), 403

    messages = Message.query.filter_by(group_id=group_id).order_by(
        Message.created_at.asc()
    ).all()

    return jsonify([{
        'id': m.id,
        'author': m.author.username,
        'author_full': m.author.full_name or m.author.username,
        'author_role': m.author.role,
        'content': m.content,
        'timestamp': m.created_at.isoformat(),
        'time_display': m.created_at.strftime('%H:%M'),
        'date_display': m.created_at.strftime('%d %b %Y'),
        'is_author': m.author_id == user_id
    } for m in messages])


# ── DELETE MESSAGE ─────────────────────────────────────────────────────────
@chat_bp.route('/message/<int:message_id>/delete', methods=['POST'])
def delete_message(message_id):
    """Delete a message (author or admin only)."""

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
    """Get group members and info."""

    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401

    group = Group.query.get_or_404(group_id)
    user_id = session.get('user_id')
    user = User.query.get(user_id)

    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member'}), 403

    return jsonify({
        'success': True,
        'name': group.name,
        'description': group.description,
        'type': group.group_type,
        'members': [{
            'id': m.id,
            'username': m.username,
            'full_name': m.full_name or m.username,
            'role': m.role
        } for m in group.members],
        'message_count': Message.query.filter_by(group_id=group_id).count()
    })
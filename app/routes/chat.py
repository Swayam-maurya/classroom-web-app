"""
Group Chat Routes
Class chat, parents group, mentors group with real-time message polling
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Group, Message, User
from datetime import datetime

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')

# Default groups to create on first run
DEFAULT_GROUPS = [
    {'name': 'Class Discussion', 'type': 'class', 'desc': 'Main class conversation'},
    {'name': 'Parents Group', 'type': 'parents', 'desc': 'For parents and guardians'},
    {'name': 'Mentors Group', 'type': 'mentors', 'desc': 'For mentors and advisors'},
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


def get_user_groups():
    """Get all groups the current user is a member of."""
    user_id = session.get('user_id')
    if not user_id:
        return []
    
    user = User.query.get(user_id)
    if not user:
        return []
    
    # If user has no groups, add to default ones
    if len(user.groups) == 0:
        init_default_groups()
        for group in Group.query.all():
            if user not in group.members:
                group.members.append(user)
        db.session.commit()
    
    return user.groups


# ── LIST GROUPS ────────────────────────────────────────────────────────────
@chat_bp.route('/')
def chat_list():
    """Display all groups user is in."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    groups = get_user_groups()
    
    # Count unread messages per group (if tracking reads)
    group_stats = {}
    for group in groups:
        unread_count = Message.query.filter_by(group_id=group.id).count()
        group_stats[group.id] = {
            'message_count': unread_count,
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
    
    # Check if user is member of group
    if user not in group.members:
        flash('You are not a member of this group.', 'error')
        return redirect(url_for('chat.chat_list'))
    
    # Load recent messages (last 50)
    messages = Message.query.filter_by(group_id=group_id).order_by(
        Message.created_at.desc()
    ).limit(50).all()
    messages.reverse()  # Reverse to show oldest first
    
    return render_template(
        'chat/group.html',
        group=group,
        messages=messages,
        user_id=user_id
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
    
    # Check membership
    if user not in group.members:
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
    """
    Get messages for a group (JSON).
    Used by JavaScript polling to update chat in real-time.
    """
    
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Group not found'}), 404
    
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    
    # Check membership
    if user not in group.members:
        return jsonify({'success': False, 'error': 'Not a member'}), 403
    
    # Get messages (last 100)
    messages = Message.query.filter_by(group_id=group_id).order_by(
        Message.created_at.asc()
    ).all()
    
    return jsonify([{
        'id': m.id,
        'author': m.author.username,
        'author_full': m.author.full_name or m.author.username,
        'content': m.content,
        'timestamp': m.created_at.isoformat(),
        'time_display': m.created_at.strftime('%H:%M'),
        'date_display': m.created_at.strftime('%d %b %Y'),
        'is_author': m.author_id == user_id
    } for m in messages])


# ── DELETE MESSAGE ─────────────────────────────────────────────────────────
@chat_bp.route('/message/<int:message_id>/delete', methods=['POST'])
def delete_message(message_id):
    """Delete a message (author only)."""
    
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    message = Message.query.get_or_404(message_id)
    user_id = session.get('user_id')
    
    # Only author or admin can delete
    if message.author_id != user_id and session.get('role') != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403
    
    try:
        db.session.delete(message)
        db.session.commit()
        return jsonify({'success': True}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── CREATE GROUP (ADMIN/TEACHER) ───────────────────────────────────────────
@chat_bp.route('/create', methods=['GET', 'POST'])
def create_group():
    """Create a new group (admin/teacher only)."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    if session.get('role') not in ['admin', 'teacher']:
        flash('Only teachers can create groups.', 'error')
        return redirect(url_for('chat.chat_list'))
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        group_type = request.form.get('type', 'class')
        
        if not name:
            flash('Group name required.', 'error')
            return redirect(url_for('chat.create_group'))
        
        if len(name) > 120:
            flash('Group name too long (max 120 chars).', 'error')
            return redirect(url_for('chat.create_group'))
        
        if Group.query.filter_by(name=name).first():
            flash('A group with that name already exists.', 'error')
            return redirect(url_for('chat.create_group'))
        
        try:
            group = Group(
                name=name,
                description=description,
                group_type=group_type
            )
            db.session.add(group)
            db.session.commit()
            
            # Add creator as member
            user = User.query.get(session.get('user_id'))
            group.members.append(user)
            db.session.commit()
            
            flash(f'✓ Group "{name}" created!', 'success')
            return redirect(url_for('chat.view_group', group_id=group.id))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Failed to create group: {str(e)}', 'error')
            return redirect(url_for('chat.create_group'))
    
    return render_template('chat/create.html')


# ── ADD MEMBER TO GROUP ────────────────────────────────────────────────────
@chat_bp.route('/group/<int:group_id>/add-member', methods=['POST'])
def add_member(group_id):
    """Add a user to a group."""
    
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    group = Group.query.get_or_404(group_id)
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    
    # Only admin/teacher can add members
    if session.get('role') not in ['admin', 'teacher']:
        return jsonify({'success': False, 'error': 'Permission denied'}), 403
    
    data = request.get_json()
    username = data.get('username', '').strip()
    
    member = User.query.filter_by(username=username).first()
    if not member:
        return jsonify({'success': False, 'error': 'User not found'}), 404
    
    if member in group.members:
        return jsonify({'success': False, 'error': 'User already in group'}), 400
    
    try:
        group.members.append(member)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{username} added to group'}), 200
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
    
    if user not in group.members:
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
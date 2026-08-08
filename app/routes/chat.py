"""
Group Chat Routes - RESTRUCTURED & UPGRADED
Supports text, document, and image attachments via Cloudflare R2.
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Group, Message, User, GroupMemberStatus, MessageReaction
from datetime import datetime
from app.utils.files import save_upload_file, get_file_public_url, allowed_file, MAX_FILE_SIZE, get_file_type, format_file_size
from sqlalchemy import func
from app.utils.push import notify_group_members

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')

def get_or_create_classroom_groups(branch, year):
    student_name = f"{branch} Year {year} - Student Discussion"
    general_name = f"{branch} Year {year} - Classroom General"
 
    student_group = Group.query.filter_by(name=student_name).first()
    if not student_group:
        student_group = Group(
            name=student_name, group_type='students', branch=branch, year=year,
            description=f'Student-only chat for {branch} Year {year}. Ask questions, request notes.'
        )
        db.session.add(student_group)
 
    general_group = Group.query.filter_by(name=general_name).first()
    if not general_group:
        general_group = Group(
            name=general_name, group_type='general', branch=branch, year=year,
            description=f'General classroom chat for {branch} Year {year}. Teachers, parents, and students.'
        )
        db.session.add(general_group)
 
    db.session.commit()
    return student_group, general_group
 
 
def find_linked_student_for_parent(parent_user):
    if not parent_user.roll_no or not parent_user.branch:
        return None
    return User.query.filter(
        User.role.in_(['student', 'student_admin']),
        User.roll_no == parent_user.roll_no,
        User.branch == parent_user.branch
    ).first()
 
 
def get_user_groups():
    user_id = session.get('user_id')
    if not user_id:
        return []
 
    user = User.query.get(user_id)
    if not user or user.role == 'admin':
        return []
 
    target_groups = []
 
    if user.role in ['student', 'student_admin']:
        if user.branch and user.year:
            student_group, general_group = get_or_create_classroom_groups(user.branch, user.year)
            target_groups = [student_group, general_group]
 
    elif user.role == 'teacher':
        if user.branch and user.year:
            _, general_group = get_or_create_classroom_groups(user.branch, user.year)
            target_groups = [general_group]
 
    elif user.role == 'parent':
        child = find_linked_student_for_parent(user)
        if child and child.branch and child.year:
            _, general_group = get_or_create_classroom_groups(child.branch, child.year)
            target_groups = [general_group]
 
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
        return redirect(url_for('admin.classroom_chats'))
 
    groups = get_user_groups()
 
    if not groups:
        flash(
            'No classroom chat available yet.', 'warning'
        )
 
    # --- FIXED: ACTUALLY CALCULATE UNREAD MESSAGES PER GROUP ---
    group_stats = {}
    for g in groups:
        status = GroupMemberStatus.query.filter_by(user_id=user.id, group_id=g.id).first()
        last_read = status.last_read_at if status else None
        
        unread_query = Message.query.filter_by(group_id=g.id)
        if last_read:
            unread_query = unread_query.filter(Message.created_at > last_read)
            
        group_stats[g.id] = {
            'message_count': Message.query.filter_by(group_id=g.id).count(),
            'member_count': len(g.members),
            'unread': unread_query.count() # Now calculates correctly!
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
 
    return render_template(
        'chat/group.html', group=group, user_id=user.id,
        is_admin_viewing=is_admin
    )
 
 
# ── SEND MESSAGE & ATTACHMENTS ─────────────────────────────────────────────
@chat_bp.route('/send', methods=['POST'])
def send_message():
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    user = User.query.get(session.get('user_id'))
    
    # Check if request is JSON (Text only) or Form Data (Has Attachment)
    if request.is_json:
        data = request.get_json()
        group_id = data.get('group_id')
        content = data.get('content', '').strip()
        file_url = file_name = file_type = file_size = None
    else:
        group_id = request.form.get('group_id')
        content = request.form.get('content', '').strip()
        file = request.files.get('file')
        file_url = file_name = file_type = file_size = None
        
        # Process the file if it exists
        if file and file.filename != '':
            if not allowed_file(file.filename):
                return jsonify({'success': False, 'error': 'File type not allowed'}), 400
            
            original_name = file.filename
            stored_name, raw_size = save_upload_file(file)
            
            file_type = get_file_type(original_name)
            file_url = get_file_public_url(stored_name)
            file_name = original_name
            file_size = raw_size
 
    if not content and not file_url:
        return jsonify({'success': False, 'error': 'Message cannot be empty'}), 400
    if len(content) > 5000:
        return jsonify({'success': False, 'error': 'Message too long (max 5000 chars)'}), 400
 
    group = Group.query.get(group_id)
    if not group:
        return jsonify({'success': False, 'error': 'Group not found'}), 404
 
    if user not in group.members and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Not a member of this group'}), 403
 
    try:
        # Save a blank space if content is empty but there's a file to bypass nullable constraints
        safe_content = content if content else " "
        
        message = Message(
            content=safe_content, 
            author_id=user.id, 
            group_id=group_id,
            file_url=file_url,
            file_name=file_name,
            file_type=file_type,
            file_size=file_size
        )
        db.session.add(message)
        db.session.commit()
        
        # --- NEW PUSH NOTIFICATION TRIGGER ---
        preview_text = content if content else (f"📎 Attached a file: {file_name}" if file_name else "Sent an attachment")
        notify_group_members(group.id, user.full_name, preview_text)
        # -------------------------------------

        return jsonify({'success': True}), 201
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
 
    # Find the most recent time ANY OTHER user looked at this chat
    max_read_time = db.session.query(func.max(GroupMemberStatus.last_read_at)).filter(
        GroupMemberStatus.group_id == group_id,
        GroupMemberStatus.user_id != user.id
    ).scalar()

    messages = Message.query.filter_by(group_id=group_id).order_by(Message.created_at.asc()).limit(150).all()
 
# Format the messages and bundle the reactions
    formatted_messages = []
    for m in messages:
        # Group reactions by emoji type
        reaction_counts = {}
        user_reacted_with = None
        
        for r in m.reactions:
            if r.emoji not in reaction_counts:
                reaction_counts[r.emoji] = 0
            reaction_counts[r.emoji] += 1
            if r.user_id == user.id:
                user_reacted_with = r.emoji

        formatted_messages.append({
            'id': m.id, 
            'author': m.author.username, 
            'author_full': m.author.full_name or m.author.username,
            'author_role': m.author.role, 
            'content': m.content.strip() if m.content and m.content.strip() else None, 
            'timestamp': m.created_at.isoformat(),
            'time_display': m.created_at.strftime('%H:%M'), 
            'date_display': m.created_at.strftime('%d %b %Y'),
            'is_author': m.author_id == user.id,
            'file_url': m.file_url,
            'file_name': m.file_name,
            'file_type': m.file_type,
            'file_size': format_file_size(m.file_size) if m.file_size else None,
            'is_read': True if max_read_time and m.created_at <= max_read_time else False,
            'reactions': reaction_counts,
            'user_reacted': user_reacted_with
        })
        
    return jsonify(formatted_messages)
 
 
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

# ── MARK CHAT AS READ ──────────────────────────────────────────────────────
@chat_bp.route('/group/<int:group_id>/read', methods=['POST'])
def mark_read(group_id):
    if not session.get('user_id'):
        return jsonify({'success': False})
    
    user_id = session.get('user_id')
    status = GroupMemberStatus.query.filter_by(user_id=user_id, group_id=group_id).first()
    
    if not status:
        status = GroupMemberStatus(user_id=user_id, group_id=group_id)
        db.session.add(status)
    
    status.last_read_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})

# ── ADD / REMOVE REACTION ──────────────────────────────────────────────────
@chat_bp.route('/message/<int:message_id>/react', methods=['POST'])
def react_to_message(message_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    data = request.get_json()
    emoji = data.get('emoji')
    if not emoji:
        return jsonify({'success': False, 'error': 'No emoji provided'}), 400

    user_id = session.get('user_id')
    
    # Check if this user already reacted to this message
    existing_reaction = MessageReaction.query.filter_by(message_id=message_id, user_id=user_id).first()
    
    try:
        if existing_reaction:
            if existing_reaction.emoji == emoji:
                # Clicking the same emoji removes it
                db.session.delete(existing_reaction)
            else:
                # Clicking a different emoji changes it
                existing_reaction.emoji = emoji
        else:
            # Create a new reaction
            new_reaction = MessageReaction(message_id=message_id, user_id=user_id, emoji=emoji)
            db.session.add(new_reaction)
            
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# ── API: UNREAD MESSAGE COUNT ──────────────────────────────────────────────
@chat_bp.route('/api/unread')
def api_unread_count():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'unread': 0})
    
    user = User.query.get(user_id)
    if not user or user.role == 'admin':
        return jsonify({'unread': 0})

    # 1. Figure out which groups this user belongs to
    groups = get_user_groups()
    if not groups:
        return jsonify({'unread': 0})
    
    group_ids = [g.id for g in groups]
    
    # 2. Get the last time the user checked each group
    statuses = GroupMemberStatus.query.filter(
        GroupMemberStatus.user_id == user_id,
        GroupMemberStatus.group_id.in_(group_ids)
    ).all()
    
    last_read_map = {s.group_id: s.last_read_at for s in statuses}
    
    total_unread = 0
    
    # 3. Count how many messages in each group were sent AFTER their last read time
    for group_id in group_ids:
        last_read = last_read_map.get(group_id)
        
        query = Message.query.filter(Message.group_id == group_id)
        if last_read:
            query = query.filter(Message.created_at > last_read)
            
        total_unread += query.count()

    return jsonify({'unread': total_unread})
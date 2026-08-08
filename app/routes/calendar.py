"""
Calendar Routes - ACADEMIC PLANNER UPGRADE
Supports unified fetching of Events and Tasks, and AJAX modal creation.
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Event, User, Notification, Task
from datetime import datetime, timedelta, date
from app.utils.push import notify_classroom

calendar_bp = Blueprint('calendar', __name__, url_prefix='/calendar')

EVENT_CATEGORIES = {
    'exam':           {'bg': '#e0cffc', 'text': '#4b1b9e', 'border': '#c8adfa', 'icon': '📝'}, # Light Purple
    'practical_exam': {'bg': '#f8d7ea', 'text': '#9a165a', 'border': '#f1b3d5', 'icon': '🔬'}, # Light Pink
    'assignment':     {'bg': '#fff3cd', 'text': '#856404', 'border': '#ffeeba', 'icon': '✏️'}, # Light Yellow
    'holiday':        {'bg': '#f8d7da', 'text': '#842029', 'border': '#f5c2c7', 'icon': '🎉'}, # Light Red
    'deadline':       {'bg': '#ffe5d0', 'text': '#b04100', 'border': '#ffcba3', 'icon': '⏰'}, # Light Orange
    'other':          {'bg': '#d1ecf1', 'text': '#0c5460', 'border': '#bee5eb', 'icon': '📌'}, # Light Teal
}

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']
YEARS = [1, 2, 3, 4]

def can_create_event():
    if not session.get('user_id'): return False
    return session.get('role') in ['teacher', 'admin', 'student_admin']

def get_current_user():
    user_id = session.get('user_id')
    return User.query.get(user_id) if user_id else None

def visible_events_query(user):
    if user.role == 'admin':
        return Event.query
    return Event.query.filter(
        (Event.branch == user.branch) | (Event.branch.is_(None))
    ).filter(
        (Event.year == user.year) | (Event.year.is_(None))
    )

# ── VIEW CALENDAR ──────────────────────────────────────────────────────────
@calendar_bp.route('/')
def view_calendar():
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    user = get_current_user()
    return render_template('calendar/calendar.html', 
                           categories=EVENT_CATEGORIES, 
                           can_manage=can_create_event(),
                           is_admin=(user.role == 'admin'),
                           branches=BRANCHES, years=YEARS)


# ── API: GET ALL EVENTS & TASKS ────────────────────────────────────────────
@calendar_bp.route('/api/events')
def api_get_events():
    if not session.get('user_id'):
        return jsonify([]), 401
    
    user = get_current_user()
    result = []
    
# 1. Global/Classroom Events
    events = visible_events_query(user).all()
    for event in events:
        category = event.category or 'other'
        color_info = EVENT_CATEGORIES.get(category, EVENT_CATEGORIES['other'])
        
        result.append({
            'id': f'event-{event.id}',
            'title': f"{color_info['icon']} {event.title}",
            'start': event.date.isoformat(),
            'backgroundColor': color_info['bg'],
            'borderColor': color_info['border'],
            'textColor': color_info['text'],
            'allDay': True if category == 'holiday' else False,
            'extendedProps': {
                'type': 'event',
                'raw_id': event.id,
                'category': category,
                'importance': event.importance,
                'description': event.description,
                'creator': event.creator.full_name or event.creator.username,
            }
        })

    # 2. Class Tasks (Visible to whole class)
    tasks_q = Task.query.filter_by(task_type='class')
    if user.role != 'admin':
        tasks_q = tasks_q.filter(
            (Task.branch == user.branch) | (Task.branch.is_(None)),
            (Task.year == user.year) | (Task.year.is_(None))
        )

    for task in tasks_q.all():
        result.append({
            'id': f'task-{task.id}',
            'title': f"{'✅ ' if task.is_completed else '📌 '} {task.title}",
            'start': task.date.isoformat(),
            'backgroundColor': '#d1e7dd' if task.is_completed else '#cff4fc',
            'borderColor': '#badbcc' if task.is_completed else '#b6effb',
            'textColor': '#0f5132' if task.is_completed else '#055160',
            'extendedProps': {
                'type': 'class_task',
                'raw_id': task.id,
                'is_completed': task.is_completed,
            }
        })

    # 3. Personal Tasks (Visible ONLY to the logged-in user)
    for task in Task.query.filter_by(task_type='personal', created_by=user.id).all():
        result.append({
            'id': f'ptask-{task.id}',
            'title': f"{'✅ ' if task.is_completed else '🔒 '} {task.title}",
            'start': task.date.isoformat(),
            'backgroundColor': '#e2d9f3',
            'borderColor': '#d2c4eb',
            'textColor': '#4b1b9e',
            'extendedProps': {
                'type': 'personal_task',
                'raw_id': task.id,
                'is_completed': task.is_completed,
            }
        })

    return jsonify(result)

# ── API: CREATE EVENT (AJAX) ───────────────────────────────────────────────
@calendar_bp.route('/api/event/create', methods=['POST'])
def api_create_event():
    if not can_create_event():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    user = get_current_user()
    data = request.get_json()
    
    title = data.get('title', '').strip()
    date_str = data.get('date', '')
    
    if not title or not date_str:
        return jsonify({'success': False, 'error': 'Title and date required'}), 400

    try:
        event_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        
        target_branch = data.get('branch') if user.role == 'admin' else user.branch
        target_year = int(data.get('year')) if user.role == 'admin' and data.get('year') else (user.year if user.role != 'admin' else None)

        event = Event(
            title=title,
            date=event_date,
            category=data.get('category', 'other'),
            importance=data.get('importance', 'normal'),
            description=data.get('description', ''),
            created_by=user.id,
            branch=target_branch,
            year=target_year
        )

        db.session.add(event)
        db.session.commit()
        
        # --- EVENT PUSH NOTIFICATION ---
        try:
            target_group = f"{target_branch} Year {target_year}" if target_branch and target_year else "All Students"
            notify_classroom(
                branch=target_branch,
                year=target_year,
                title=f"📅 New Event: {title}",
                body=f"Scheduled for {event_date.strftime('%B %d, %Y')} ({target_group})",
                url="/calendar/",
                sender_id=user.id
            )
        except Exception as e:
            print(f"Event push error: {e}")
        # -------------------------------

        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# ── API: CREATE TASK (AJAX) ────────────────────────────────────────────────
@calendar_bp.route('/api/task/create', methods=['POST'])
def api_create_task():
    if not session.get('user_id'): return jsonify({'success': False}), 401
    
    user = get_current_user()
    data = request.get_json()
    
    title = data.get('title', '').strip()
    task_type = data.get('task_type', 'personal')
    
    if not title: return jsonify({'success': False, 'error': 'Title required'}), 400

    # Only managers/admins can create 'class' tasks
    if task_type == 'class' and user.role not in ['student_admin', 'teacher', 'admin']:
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    try:
        task = Task(
            title=title,
            date=date.fromisoformat(data.get('date', '').split('T')[0]),
            task_type=task_type,
            created_by=user.id,
            branch=user.branch if task_type == 'class' else None,
            year=user.year if task_type == 'class' else None,
        )

        db.session.add(task)
        db.session.commit()
        
        # --- TASK PUSH NOTIFICATION ---
        if task_type == 'class':
            try:
                notify_classroom(
                    branch=user.branch,
                    year=user.year,
                    title=f"📌 New Class Task: {title}",
                    body=f"Added to your planner by {user.full_name}",
                    url="/calendar/",
                    sender_id=user.id
                )
            except Exception:
                pass
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# ── API: DELETE EVENT / TASK ───────────────────────────────────────────────
@calendar_bp.route('/api/delete/<item_type>/<int:item_id>', methods=['POST'])
def api_delete_item(item_type, item_id):
    user = get_current_user()
    if not user: return jsonify({'success': False}), 401

    try:
        if item_type == 'event':
            item = Event.query.get_or_404(item_id)
        else:
            item = Task.query.get_or_404(item_id)

        if item.created_by != user.id and user.role != 'admin':
            return jsonify({'success': False, 'error': 'Permission denied'}), 403

        db.session.delete(item)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
"""
Calendar Routes - SIMPLE FIX for can_create_event function
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Event, User, Notification
from datetime import datetime, timedelta

calendar_bp = Blueprint('calendar', __name__, url_prefix='/calendar')

EVENT_CATEGORIES = {
    'exam':       {'color': '#1565c0', 'icon': '📝'},   # blue
    'practical_exam': {'color': '#1976d2', 'icon': '🔬'}, # blue variant
    'assignment': {'color': '#ffc107', 'icon': '✏️'},   # yellow (working-day feel)
    'holiday':    {'color': '#e53935', 'icon': '🎉'},   
    'deadline':   {'color': '#fd7e14', 'icon': '⏰'},
    'other':      {'color': '#6c757d', 'icon': '📌'},
}

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']
YEARS = [1, 2, 3, 4]

# ✅ FIXED: Simple role check instead of user.can_create_event()
def can_create_event():
    """Check if user can create events (teacher, admin, or student_admin)"""
    if not session.get('user_id'):
        return False
    user_role = session.get('role')
    return user_role in ['teacher', 'admin','student_admin']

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
    """Display calendar view."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    return render_template('calendar/calendar.html', categories=EVENT_CATEGORIES)


# ── API: GET ALL EVENTS ────────────────────────────────────────────────────
@calendar_bp.route('/api/events')
def api_get_events():
    """Get all events as JSON for FullCalendar."""
    
    if not session.get('user_id'):
        return jsonify([]), 401
    
    user = get_current_user()
    events = Event.query.all()
    result = []
    
    result = []
    for event in events:
        category = event.category or 'other'
        color_info = EVENT_CATEGORIES.get(category, EVENT_CATEGORIES['other'])
        
        result.append({
            'id': event.id,
            'title': event.title,
            'start': event.date.isoformat(),
            'backgroundColor': color_info['color'],
            'borderColor': color_info['color'],
            'textColor': '#fff',
            'extendedProps': {
                'category': category,
                'importance': event.importance,
                'description': event.description,
                'creator': event.creator.username,
                'branch': event.branch or 'All Branches',
                'year': f'Year {event.year}' if event.year else 'All Years',
            }
        })
    
    return jsonify(result)

    # Class tasks (student_admin created, visible to whole classroom)
    tasks_q = Task.query.filter_by(task_type='class')
    if user.role != 'admin':
        tasks_q = tasks_q.filter(
            (Task.branch == user.branch) | (Task.branch.is_(None))
        ).filter(
            (Task.year == user.year) | (Task.year.is_(None))
        )

    for task in tasks_q.all():
        result.append({
            'id': f'task-{task.id}',
            'title': ('✅ ' if task.is_completed else '📌 ') + task.title,
            'start': task.date.isoformat(),
            'backgroundColor': '#28a745' if task.is_completed else '#17a2b8',
            'borderColor': '#28a745' if task.is_completed else '#17a2b8',
            'textColor': '#fff',
            'extendedProps': {
                'kind': 'class_task',
                'task_id': task.id,
                'is_completed': task.is_completed,
            }
        })

    # Personal tasks (only visible to the creator)
    for task in Task.query.filter_by(task_type='personal', created_by=user.id).all():
        result.append({
            'id': f'ptask-{task.id}',
            'title': ('✅ ' if task.is_completed else '🔒 ') + task.title,
            'start': task.date.isoformat(),
            'backgroundColor': '#6f42c1' if not task.is_completed else '#adb5bd',
            'borderColor': '#6f42c1' if not task.is_completed else '#adb5bd',
            'textColor': '#fff',
            'extendedProps': {
                'kind': 'personal_task',
                'task_id': task.id,
                'is_completed': task.is_completed,
            }
        })

    return jsonify(result)


# ── API: TASKS FOR A SPECIFIC DATE (for day-panel sidebar) ─────────────────
@calendar_bp.route('/api/day/<date_str>')
def api_day_tasks(date_str):
    if not session.get('user_id'):
        return jsonify({'events': [], 'class_tasks': [], 'personal_tasks': []}), 401

    user = get_user()
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        return jsonify({'error': 'Invalid date'}), 400

    # Events on this day
    events_q = visible_events_query(user).filter(
        db.func.date(Event.date) == day
    )
    events = [{'id': e.id, 'title': e.title, 'category': e.category,
                'importance': e.importance, 'description': e.description} for e in events_q.all()]

    # Class tasks on this day
    ctq = Task.query.filter_by(task_type='class', date=day)
    if user.role != 'admin':
        ctq = ctq.filter(
            (Task.branch == user.branch) | (Task.branch.is_(None))
        ).filter(
            (Task.year == user.year) | (Task.year.is_(None))
        )
    class_tasks = [{'id': t.id, 'title': t.title, 'is_completed': t.is_completed,
                    'can_edit': (session.get('role') in ['student_admin', 'admin'])}
                   for t in ctq.all()]

    # Personal tasks on this day (only for current user)
    personal_tasks = [{'id': t.id, 'title': t.title, 'is_completed': t.is_completed}
                      for t in Task.query.filter_by(
                          task_type='personal', created_by=user.id, date=day).all()]

    return jsonify({'events': events, 'class_tasks': class_tasks, 'personal_tasks': personal_tasks})


# ── CREATE TASK (inline, no redirect) ──────────────────────────────────────
@calendar_bp.route('/api/task/create', methods=['POST'])
def api_create_task():
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401

    user = get_user()
    data = request.get_json()
    title = data.get('title', '').strip()
    date_str = data.get('date', '')
    task_type = data.get('task_type', 'personal')

    if not title or not date_str:
        return jsonify({'success': False, 'error': 'Title and date required'}), 400

    # Only student_admin/teacher/admin can create class tasks
    if task_type == 'class' and user.role not in ['student_admin', 'teacher', 'admin']:
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    try:
        task_date = date.fromisoformat(date_str)
        task = Task(
            title=title,
            date=task_date,
            task_type=task_type,
            created_by=user.id,
            branch=user.branch if task_type == 'class' else None,
            year=user.year if task_type == 'class' else None,
        )
        db.session.add(task)
        db.session.commit()
        return jsonify({'success': True, 'task_id': task.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── TOGGLE TASK COMPLETION ──────────────────────────────────────────────────
@calendar_bp.route('/api/task/<int:task_id>/toggle', methods=['POST'])
def api_toggle_task(task_id):
    if not session.get('user_id'):
        return jsonify({'success': False}), 401

    task = Task.query.get_or_404(task_id)
    user = get_user()

    # Only creator (or admin) can toggle
    if task.created_by != user.id and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    task.is_completed = not task.is_completed
    db.session.commit()
    return jsonify({'success': True, 'is_completed': task.is_completed})


# ── DELETE TASK ─────────────────────────────────────────────────────────────
@calendar_bp.route('/api/task/<int:task_id>/delete', methods=['POST'])
def api_delete_task(task_id):
    if not session.get('user_id'):
        return jsonify({'success': False}), 401

    task = Task.query.get_or_404(task_id)
    user = get_user()

    if task.created_by != user.id and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    db.session.delete(task)
    db.session.commit()
    return jsonify({'success': True})

# ── CREATE EVENT (FIXED) ───────────────────────────────────────────────────
@calendar_bp.route('/create', methods=['GET', 'POST'])
def create_event():
    """Create a new event."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    if not can_create_event():
        flash('❌ You do not have permission to create events. Only teachers and content managers can create.', 'error')
        return redirect(url_for('calendar.view_calendar'))
    
    # 👑 PLACE THIS HERE: This ensures 'user' exists for BOTH GET and POST requests
    user = get_current_user()
    if not user:
        flash('User account not found.', 'error')
        return redirect(url_for('auth.login'))
    
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        date_str = request.form.get('date', '')
        category = request.form.get('category', 'other')
        importance = request.form.get('importance', 'normal')
        description = request.form.get('description', '').strip()

        if user.role == 'admin':
            target_branch = request.form.get('branch', '').strip() or None
            year_raw = request.form.get('year', '').strip()
            target_year = int(year_raw) if year_raw else None
        else:
            target_branch = user.branch
            target_year = user.year
            
        if not title:
            flash('Event title required.', 'error')
            return redirect(url_for('calendar.create_event'))
        
        if not date_str:
            flash('Event date required.', 'error')
            return redirect(url_for('calendar.create_event'))
        
        if len(title) > 200:
            flash('Title too long (max 200 chars).', 'error')
            return redirect(url_for('calendar.create_event'))
        
        try:
            event_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            
            event = Event(
                title=title,
                date=event_date,
                category=category,
                importance=importance,
                description=description,
                created_by=session.get('user_id'),
                branch=target_branch,
                year=target_year
            )
            
            db.session.add(event)
            db.session.commit()

            recipients_query = User.query
            if target_branch:
                recipients_query = recipients_query.filter_by(branch=target_branch)
            if target_year:
                recipients_query = recipients_query.filter_by(year=target_year)
            recipients = recipients_query.all()
 
            for recipient in recipients:
                notif = Notification(
                    user_id=recipient.id,
                    type='event',
                    title=f'New event: {title}',
                    message=f'{session.get("username")} created "{title}" on {event_date.strftime("%d %b %Y")}',
                    link=url_for('calendar.view_calendar')
                )
                db.session.add(notif)
 
            db.session.commit()
 
            scope_msg = f'for {target_branch}' if target_branch else 'for ALL branches'
            flash(f'✅ Event "{title}" created {scope_msg}!', 'success')
            return redirect(url_for('calendar.view_calendar'))
 
        except Exception as e:
            db.session.rollback()
            flash(f'Failed to create event: {str(e)}', 'error')
            return redirect(url_for('calendar.create_event'))
 
    # This block handles the GET request, and 'user' is now fully accessible here
    return render_template(
        'calendar/create.html',
        categories=EVENT_CATEGORIES,
        branches=BRANCHES,
        years=YEARS,
        is_admin=(user.role == 'admin'),
        user_branch=user.branch,
        user_year=user.year
    )


# ── UPDATE EVENT ───────────────────────────────────────────────────────────
@calendar_bp.route('/event/<int:event_id>/edit', methods=['GET', 'POST'])
def edit_event(event_id):
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
 
    event = Event.query.get_or_404(event_id)
    user_id = session.get('user_id')
 
    if event.created_by != user_id and session.get('role') != 'admin':
        flash('You do not have permission to edit this event.', 'error')
        return redirect(url_for('calendar.view_calendar'))
 
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        date_str = request.form.get('date', '')
        category = request.form.get('category', 'other')
        importance = request.form.get('importance', 'normal')
        description = request.form.get('description', '').strip()
 
        if not title:
            flash('Event title required.', 'error')
            return redirect(url_for('calendar.edit_event', event_id=event_id))
 
        try:
            event_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
 
            event.title = title
            event.date = event_date
            event.category = category
            event.importance = importance
            event.description = description
 
            db.session.commit()
 
            flash('✅ Event updated!', 'success')
            return redirect(url_for('calendar.view_calendar'))
 
        except Exception as e:
            db.session.rollback()
            flash(f'Update failed: {str(e)}', 'error')
            return redirect(url_for('calendar.edit_event', event_id=event_id))
 
    return render_template('calendar/edit.html', event=event, categories=EVENT_CATEGORIES)
 
 
# ── DELETE EVENT ───────────────────────────────────────────────────────────
@calendar_bp.route('/event/<int:event_id>/delete', methods=['POST'])
def delete_event(event_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
 
    event = Event.query.get_or_404(event_id)
    user_id = session.get('user_id')
 
    if event.created_by != user_id and session.get('role') != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403
 
    try:
        db.session.delete(event)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Event deleted'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
 
 
# ── VIEW EVENT DETAILS ─────────────────────────────────────────────────────
@calendar_bp.route('/event/<int:event_id>')
def view_event(event_id):
    event = Event.query.get_or_404(event_id)
    can_edit = (event.created_by == session.get('user_id') or session.get('role') == 'admin')
    return render_template('calendar/detail.html', event=event, can_edit=can_edit)
 
 
# ── API: UPCOMING EVENTS (branch-scoped) ────────────────────────────────────
@calendar_bp.route('/api/upcoming')
def api_upcoming_events():
    if not session.get('user_id'):
        return jsonify([]), 401
 
    user = get_current_user()
    now = datetime.utcnow()
    week_from_now = now + timedelta(days=7)
 
    events = visible_events_query(user).filter(
        Event.date >= now,
        Event.date <= week_from_now
    ).order_by(Event.date.asc()).all()
 
    return jsonify([{
        'id': e.id,
        'title': e.title,
        'date': e.date.isoformat(),
        'category': e.category,
        'importance': e.importance,
        'days_away': (e.date.date() - now.date()).days
    } for e in events])
 
 
# ── API: EVENT STATS (branch-scoped) ────────────────────────────────────────
@calendar_bp.route('/api/stats')
def api_event_stats():
    if not session.get('user_id'):
        return jsonify({}), 401
 
    user = get_current_user()
    now = datetime.utcnow()
    month_from_now = now + timedelta(days=30)
 
    base_query = visible_events_query(user)
 
    total = base_query.count()
    upcoming = base_query.filter(
        Event.date >= now,
        Event.date <= month_from_now
    ).count()
 
    by_importance = {
        'high': base_query.filter(Event.importance == 'high').count(),
        'normal': base_query.filter(Event.importance == 'normal').count(),
        'low': base_query.filter(Event.importance == 'low').count(),
    }
 
    by_category = {}
    for cat in EVENT_CATEGORIES.keys():
        by_category[cat] = base_query.filter(Event.category == cat).count()
 
    return jsonify({
        'total': total,
        'upcoming': upcoming,
        'by_importance': by_importance,
        'by_category': by_category
    })
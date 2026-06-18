"""
Calendar & Events Routes - UPDATED for Selected Student Permissions
Exams, assignments, holidays, and important dates
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from app import db
from app.models import Event, User, Notification
from datetime import datetime, timedelta

calendar_bp = Blueprint('calendar', __name__, url_prefix='/calendar')

# Event categories and colors
EVENT_CATEGORIES = {
    'exam': {'color': '#dc3545', 'icon': '📝'},
    'assignment': {'color': '#ffc107', 'icon': '✏️'},
    'holiday': {'color': '#28a745', 'icon': '🎉'},
    'meeting': {'color': '#0dcaf0', 'icon': '👥'},
    'deadline': {'color': '#fd7e14', 'icon': '⏰'},
    'other': {'color': '#6c757d', 'icon': '📌'},
}


# ── Helper: Check if user can create events (UPDATED) ─────────────────────
def can_create_event():
    """Check if user can create events (teacher, admin, or selected student)"""
    if not session.get('user_id'):
        return False
    user = User.query.get(session.get('user_id'))
    return user.can_create_event() if user else False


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
    
    # Get all events
    events = Event.query.all()
    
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
            'extendedProps': {
                'category': category,
                'importance': event.importance,
                'description': event.description,
                'creator': event.creator.username,
            }
        })
    
    return jsonify(result)


# ── CREATE EVENT (UPDATED) ─────────────────────────────────────────────────
@calendar_bp.route('/create', methods=['GET', 'POST'])
def create_event():
    """Create a new event."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    # Check permission (UPDATED)
    if not can_create_event():
        flash('You do not have permission to create events. Contact your teacher.', 'error')
        return redirect(url_for('calendar.view_calendar'))
    
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        date_str = request.form.get('date', '')
        category = request.form.get('category', 'other')
        importance = request.form.get('importance', 'normal')
        description = request.form.get('description', '').strip()
        
        # Validation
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
            # Parse datetime
            event_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            
            # Create event
            event = Event(
                title=title,
                date=event_date,
                category=category,
                importance=importance,
                description=description,
                created_by=session.get('user_id')
            )
            
            db.session.add(event)
            db.session.commit()
            
            # Create notification for all users
            users = User.query.all()
            for user in users:
                notif = Notification(
                    user_id=user.id,
                    type='event',
                    title=f'New event: {title}',
                    message=f'{session.get("username")} created "{title}" on {event_date.strftime("%d %b %Y")}',
                    link=url_for('calendar.view_calendar')
                )
                db.session.add(notif)
            
            db.session.commit()
            
            flash(f'✓ Event "{title}" created!', 'success')
            return redirect(url_for('calendar.view_calendar'))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Failed to create event: {str(e)}', 'error')
            return redirect(url_for('calendar.create_event'))
    
    return render_template('calendar/create.html', categories=EVENT_CATEGORIES)


# ── UPDATE EVENT ───────────────────────────────────────────────────────────
@calendar_bp.route('/event/<int:event_id>/edit', methods=['GET', 'POST'])
def edit_event(event_id):
    """Edit an event (creator or admin only)."""
    
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))
    
    event = Event.query.get_or_404(event_id)
    user_id = session.get('user_id')
    
    # Check permission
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
            
            flash(f'✓ Event updated!', 'success')
            return redirect(url_for('calendar.view_calendar'))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Update failed: {str(e)}', 'error')
            return redirect(url_for('calendar.edit_event', event_id=event_id))
    
    return render_template('calendar/edit.html', event=event, categories=EVENT_CATEGORIES)


# ── DELETE EVENT ───────────────────────────────────────────────────────────
@calendar_bp.route('/event/<int:event_id>/delete', methods=['POST'])
def delete_event(event_id):
    """Delete an event (creator or admin only)."""
    
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    event = Event.query.get_or_404(event_id)
    user_id = session.get('user_id')
    
    # Check permission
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
    """View event details."""
    
    event = Event.query.get_or_404(event_id)
    can_edit = (event.created_by == session.get('user_id') or 
                session.get('role') == 'admin')
    
    return render_template('calendar/detail.html', event=event, can_edit=can_edit)


# ── API: UPCOMING EVENTS ───────────────────────────────────────────────────
@calendar_bp.route('/api/upcoming')
def api_upcoming_events():
    """Get upcoming events (next 7 days)."""
    
    if not session.get('user_id'):
        return jsonify([]), 401
    
    now = datetime.utcnow()
    week_from_now = now + timedelta(days=7)
    
    events = Event.query.filter(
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


# ── API: EVENT COUNT BY IMPORTANCE ─────────────────────────────────────────
@calendar_bp.route('/api/stats')
def api_event_stats():
    """Get event statistics."""
    
    if not session.get('user_id'):
        return jsonify({}), 401
    
    now = datetime.utcnow()
    month_from_now = now + timedelta(days=30)
    
    total = Event.query.count()
    upcoming = Event.query.filter(
        Event.date >= now,
        Event.date <= month_from_now
    ).count()
    
    by_importance = {
        'high': Event.query.filter_by(importance='high').count(),
        'normal': Event.query.filter_by(importance='normal').count(),
        'low': Event.query.filter_by(importance='low').count(),
    }
    
    by_category = {}
    for cat in EVENT_CATEGORIES.keys():
        by_category[cat] = Event.query.filter_by(category=cat).count()
    
    return jsonify({
        'total': total,
        'upcoming': upcoming,
        'by_importance': by_importance,
        'by_category': by_category
    })
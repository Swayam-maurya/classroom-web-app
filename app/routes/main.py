"""
Main Routes - v2
Role-based dashboard routing. Each role gets a tailored view.
"""

from flask import Blueprint, render_template, redirect, url_for, session, request, jsonify, send_from_directory, current_app
from app.models import User, SubjectFile, Event, Notification, Message, Group, SubjectUnit, Subject, PushSubscription
from datetime import datetime, timedelta, timezone
from sqlalchemy import func # <-- Moved to the top!
from app import db
from zoneinfo import ZoneInfo

main_bp = Blueprint('main', __name__)

def _upcoming_events(user, days=7):
    now  = datetime.utcnow()
    end  = now + timedelta(days=days)
    q    = Event.query
    if user.role != 'admin':
        q = q.filter(
            (Event.branch == user.branch) | (Event.branch.is_(None))
        ).filter(
            (Event.year == user.year) | (Event.year.is_(None))
        )
    return q.filter(Event.date >= now, Event.date <= end).order_by(Event.date.asc()).all()


def _classroom_file_count(user):
    """Total SubjectFiles visible to this user's classroom."""
    from app.models import SubjectUnit, Subject
    return (SubjectFile.query
            .join(SubjectUnit, SubjectFile.unit_id == SubjectUnit.id)
            .join(Subject,     SubjectUnit.subject_id == Subject.id)
            .filter(
                (Subject.branch == user.branch) | (Subject.branch.is_(None))
            ).filter(
                (Subject.year == user.year) | (Subject.year.is_(None))
            ).count())


def _my_uploads(user, limit=5):
    """Most recent SubjectFiles uploaded by this user."""
    return (SubjectFile.query
            .filter_by(uploaded_by=user.id)
            .order_by(SubjectFile.uploaded_at.desc())
            .limit(limit).all())


def _recent_class_files(user, limit=5):
    """Most recently uploaded files in the user's classroom."""
    from app.models import SubjectUnit, Subject
    return (SubjectFile.query
            .join(SubjectUnit, SubjectFile.unit_id == SubjectUnit.id)
            .join(Subject,     SubjectUnit.subject_id == Subject.id)
            .filter(
                (Subject.branch == user.branch) | (Subject.branch.is_(None))
            ).filter(
                (Subject.year == user.year) | (Subject.year.is_(None))
            ).order_by(SubjectFile.uploaded_at.desc())
            .limit(limit).all())

@main_bp.route('/')
def index():
    if not session.get('user_id'):
        return render_template('index.html')

    role = session.get('role')

    if role == 'parent':
        return redirect(url_for('parent.dashboard'))

    user = User.query.get(session.get('user_id'))
    if not user:
        return redirect(url_for('auth.logout'))

    now = datetime.utcnow()
    week_from_now = now + timedelta(days=7)

    if role == 'admin':
        # Local imports removed from here!
        total_users = User.query.count()
        pending = User.query.filter_by(requested_student_admin=True).count()
        total_notes = SubjectFile.query.count()
        total_events = Event.query.count()

        recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
        upcoming_events = Event.query.filter(
            Event.date >= now, Event.date <= week_from_now
        ).order_by(Event.date.asc()).limit(5).all()

        return render_template('dashboard/admin.html',
            total_users=total_users, pending=pending,
            total_notes=total_notes, total_events=total_events,
            recent_users=recent_users, upcoming_events=upcoming_events
        )

    elif role == 'teacher':
        my_uploads = _my_uploads(user)
        upcoming_events = _upcoming_events(user)
        class_count = _classroom_file_count(user)

        students_in_class = User.query.filter_by(
            branch=user.branch, year=user.year
        ).filter(User.role.in_(['student', 'student_admin'])).count()

        tp_group_name = f"{user.branch} Year{user.year} - Teacher-Parent Connect"
        tp_group = Group.query.filter_by(name=tp_group_name).first()

        return render_template('dashboard/teacher.html',
            user=user,
            my_notes=my_uploads,
            upcoming_events=upcoming_events,
            total_notes_in_class=class_count,
            students_in_class=students_in_class,
            tp_group=tp_group
        )

    elif role == 'student_admin':
        my_uploads = _my_uploads(user)
        upcoming_events = _upcoming_events(user)
        class_count = _classroom_file_count(user)

        student_group_name = f"{user.branch} Year{user.year} - Student Discussion"
        student_group = Group.query.filter_by(name=student_group_name).first()

        return render_template('dashboard/student_admin.html',
            user=user,
            my_notes=my_uploads,
            upcoming_events=upcoming_events,
            total_notes_in_class=class_count,
            student_group=student_group
        )

    else:  # plain student
        upcoming_events = Event.query.filter(
            (Event.branch == user.branch) | (Event.branch.is_(None))
        ).filter(
            (Event.year == user.year) | (Event.year.is_(None))
        ).filter(
            Event.date >= now, Event.date <= week_from_now
        ).order_by(Event.date.asc()).all()

        recent_notes = SubjectFile.query.filter(
            (SubjectFile.branch == user.branch) | (SubjectFile.branch.is_(None))
        ).filter(
            (SubjectFile.year == user.year) | (SubjectFile.year.is_(None))
        ).order_by(SubjectFile.uploaded_at.desc()).limit(5).all()

        student_group_name = f"{user.branch} Year{user.year} - Student Discussion"
        student_group = Group.query.filter_by(name=student_group_name).first()

        return render_template('dashboard/student.html',
            user=user,
            upcoming_events=upcoming_events,
            recent_notes=recent_notes,
            student_group=student_group,
        )

@main_bp.route('/about')
def about():
    return render_template('about.html')

@main_bp.route('/contact')
def contact():
    # Make sure contact.html exists in your templates folder!
    return render_template('contact.html')

@main_bp.route('/api/save-subscription', methods=['POST'])
def save_subscription():
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    sub_data = request.get_json()
    if not sub_data:
        return jsonify({'success': False}), 400
        
    endpoint = sub_data.get('endpoint')
    keys = sub_data.get('keys', {})
    p256dh = keys.get('p256dh')
    auth = keys.get('auth')
    
    if not endpoint or not p256dh or not auth:
        return jsonify({'success': False}), 400
        
    # Check if this exact device is already subscribed
    existing = PushSubscription.query.filter_by(endpoint=endpoint).first()
    if not existing:
        new_sub = PushSubscription(
            user_id=session.get('user_id'),
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth
        )
        db.session.add(new_sub)
        db.session.commit()
        
    return jsonify({'success': True})


# Note: Change 'main_bp' to whatever your blueprint is named in this file 
# (e.g., it might just be 'main')
@main_bp.route('/sw.js')
def serve_sw():
    # This grabs the file from the static folder, but serves it to the browser at the root URL
    return send_from_directory(current_app.static_folder, 'sw.js', mimetype='application/javascript')

# @main_bp.route('/api/heartbeat', methods=['POST'])
# def heartbeat():
#     user_id = session.get('user_id')
#     if not user_id:
#         return '', 401 # Ignore if not logged in
        
#     user = User.query.get(user_id)
#     if not user:
#         return '', 404
        
#     now_utc = datetime.now(timezone.utc)
#     now_india = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    
#     if user.last_active_ping:
#         # Calculate seconds since their last ping
#         diff = (now_india - user.last_active_ping).total_seconds()
        
#         # If the gap is less than 3 minutes, they are continuously online.
#         # If it's more, they likely closed the app and came back, so we don't count the massive gap.
#         if diff < 180:
#             user.total_time_online += int(diff)
            
#     user.last_active_ping = now_india
#     db.session.commit()
    
#     return '', 204 # Return empty success response to save bandwidth
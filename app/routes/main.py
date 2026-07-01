# cd "/mnt/c/Users/Abhishek Maurya/OneDrive/Desktop/flask - Shareit"
"""
Main Routes - v2
Role-based dashboard routing. Each role gets a tailored view.
Parent already has its own blueprint (/parent/dashboard).
"""

from flask import Blueprint, render_template, redirect, url_for, session
from app.models import User, Note, Event, Notification, Message, Group
from datetime import datetime, timedelta

main_bp = Blueprint('main', __name__)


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
        from app.models import Group
        from sqlalchemy import func

        total_users = User.query.count()
        pending = User.query.filter_by(requested_student_admin=True).count()
        total_notes = Note.query.count()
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
        # Scoped to teacher's own classroom
        my_notes = Note.query.filter_by(author_id=user.id).order_by(Note.uploaded_at.desc()).limit(5).all()
        upcoming_events = Event.query.filter(
            (Event.branch == user.branch) | (Event.branch.is_(None))
        ).filter(
            (Event.year == user.year) | (Event.year.is_(None))
        ).filter(
            Event.date >= now, Event.date <= week_from_now
        ).order_by(Event.date.asc()).all()

        total_notes_in_class = Note.query.filter(
            (Note.branch == user.branch) | (Note.branch.is_(None))
        ).filter(
            (Note.year == user.year) | (Note.year.is_(None))
        ).count()

        students_in_class = User.query.filter_by(
            branch=user.branch, year=user.year
        ).filter(User.role.in_(['student', 'student_admin'])).count()

        # Teacher's chat group
        tp_group_name = f"{user.branch} Year{user.year} - Teacher-Parent Connect"
        tp_group = Group.query.filter_by(name=tp_group_name).first()

        return render_template('dashboard/teacher.html',
            user=user,
            my_notes=my_notes,
            upcoming_events=upcoming_events,
            total_notes_in_class=total_notes_in_class,
            students_in_class=students_in_class,
            tp_group=tp_group
        )

    elif role == 'student_admin':
        # Content manager dashboard
        my_notes = Note.query.filter_by(author_id=user.id).order_by(Note.uploaded_at.desc()).limit(5).all()
        upcoming_events = Event.query.filter(
            (Event.branch == user.branch) | (Event.branch.is_(None))
        ).filter(
            (Event.year == user.year) | (Event.year.is_(None))
        ).filter(
            Event.date >= now, Event.date <= week_from_now
        ).order_by(Event.date.asc()).all()

        total_notes_in_class = Note.query.filter(
            (Note.branch == user.branch) | (Note.branch.is_(None))
        ).filter(
            (Note.year == user.year) | (Note.year.is_(None))
        ).count()

        student_group_name = f"{user.branch} Year{user.year} - Student Discussion"
        student_group = Group.query.filter_by(name=student_group_name).first()

        return render_template('dashboard/student_admin.html',
            user=user,
            my_notes=my_notes,
            upcoming_events=upcoming_events,
            total_notes_in_class=total_notes_in_class,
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

        recent_notes = Note.query.filter(
            (Note.branch == user.branch) | (Note.branch.is_(None))
        ).filter(
            (Note.year == user.year) | (Note.year.is_(None))
        ).order_by(Note.uploaded_at.desc()).limit(5).all()

        student_group_name = f"{user.branch} Year{user.year} - Student Discussion"
        student_group = Group.query.filter_by(name=student_group_name).first()

        return render_template('dashboard/student.html',
            user=user,
            upcoming_events=upcoming_events,
            recent_notes=recent_notes,
            student_group=student_group
        )


@main_bp.route('/about')
def about():
    return render_template('about.html')


@main_bp.route('/contact')
def contact():
    return "<h1>Contact Us</h1><p>Reach out at support@share-it.com</p>"
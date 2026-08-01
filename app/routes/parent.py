from flask import Blueprint, render_template, redirect, url_for, session, flash
from app.models import User, Subject, Event, Message, SubjectUnit, SubjectFile
from datetime import datetime, timedelta
from app import db

parent_bp = Blueprint('parent', __name__, url_prefix='/parent')


def require_parent():
    """Ensure current user is a parent."""
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return False
    if session.get('role') != 'parent':
        flash('This page is only for parents.', 'error')
        return False
    return True


def find_linked_student(parent_user):
    """
    Find the student account matching this parent's stored
    roll_no + branch (entered at registration).
    """
    if not parent_user.roll_no or not parent_user.branch:
        return None

    student = User.query.filter(
        User.role.in_(['student', 'student_admin']),
        User.roll_no == parent_user.roll_no,
        User.branch == parent_user.branch
    ).first()

    return student


# ── PARENT DASHBOARD ────────────────────────────────────────────────────────
@parent_bp.route('/dashboard')
def dashboard():
    """Show parent's dashboard with linked child's info."""

    if not require_parent():
        return redirect(url_for('main.index'))

    parent_user = User.query.get(session.get('user_id'))
    student = find_linked_student(parent_user)

    if not student:
        # Child hasn't registered yet, or roll_no/branch mismatch
        return render_template(
            'parent/no_student_found.html',
            roll_no=parent_user.roll_no,
            branch=parent_user.branch
        )

    # Notes/events scoped to the CHILD's classroom (branch + year)
    files_count = (SubjectFile.query
                   .join(SubjectUnit, SubjectFile.unit_id == SubjectUnit.id)
                   .join(Subject,     SubjectUnit.subject_id == Subject.id)
                   .filter(
                       (Subject.branch == student.branch) | (Subject.branch.is_(None))
                   ).filter(
                       (Subject.year == student.year) | (Subject.year.is_(None))
                   ).count())

    now = datetime.utcnow()
    week_from_now = now + timedelta(days=7)
    upcoming_events = Event.query.filter(
        (Event.branch == student.branch) | (Event.branch.is_(None))
    ).filter(
        (Event.year == student.year) | (Event.year.is_(None))
    ).filter(
        Event.date >= now, Event.date <= week_from_now
    ).order_by(Event.date.asc()).all()

    return render_template(
        'parent/dashboard.html',
        student=student,
        notes_count=files_count,
        upcoming_events=upcoming_events
    )


# ── RE-LINK CHILD (if roll_no/branch was wrong) ────────────────────────────
@parent_bp.route('/relink', methods=['GET', 'POST'])
def relink_child():
    """Allow parent to correct their child's roll_no/branch if mismatched."""
    from flask import request

    if not require_parent():
        return redirect(url_for('main.index'))

    parent_user = User.query.get(session.get('user_id'))

    if request.method == 'POST':
        raw_roll = request.form.get('roll_no', '').strip()
        roll_no = raw_roll.replace(" ", "").upper() if raw_roll else ""
        branch = request.form.get('branch', '').strip()

        if not roll_no or not branch:
            flash('Both roll number and branch are required.', 'error')
            return redirect(url_for('parent.relink_child'))

        parent_user.roll_no = roll_no
        parent_user.branch = branch
        db.session.commit()

        flash('✓ Information updated. Checking for a match...', 'success')
        return redirect(url_for('parent.dashboard'))

    return render_template(
        'parent/relink.html',
        current_roll_no=parent_user.roll_no,
        current_branch=parent_user.branch
    )
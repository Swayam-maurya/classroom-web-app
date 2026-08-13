from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from app.models import AttendanceSummary, User, Subject, LectureSession, Attendance
from datetime import datetime, timedelta
import math
from collections import defaultdict
from commands import calculate_attendance, determine_batch
import os
from app import db

student_bp = Blueprint('student', __name__, url_prefix='/student')

def calculate_safe_skips(attended, conducted, target=0.75):
    """
    Returns a positive number for how many classes a student can skip.
    Returns a negative number for how many consecutive classes they MUST attend to reach 75%.
    """
    if conducted == 0:
        return 0
        
    current_percentage = attended / conducted
    
    if current_percentage >= target:
        skips = (attended / target) - conducted
        return math.floor(skips)
    else:
        req = (target * conducted - attended) / (1 - target)
        return -math.ceil(req)

@student_bp.route('/attendance')
def view_attendance():
    if session.get('role') not in ['student', 'student_admin']:
        return redirect(url_for('main.index'))
        
    user_id = session.get('user_id')
    student = User.query.get(user_id)
    summary = AttendanceSummary.query.filter_by(student_id=user_id).first()
    
    theory_skips = practical_skips = 0
    if summary:
        theory_skips = calculate_safe_skips(summary.theory_attended, summary.theory_conducted)
        practical_skips = calculate_safe_skips(summary.practical_attended, summary.practical_conducted)
        
    subjects = Subject.query.filter_by(branch=student.branch, year=student.year).all()
    student_batch = determine_batch(student.roll_no)
    
    subject_metrics = []
    today = datetime.utcnow().date()
    for subj in subjects:
        session_query = LectureSession.query.filter(
            LectureSession.subject_id == subj.id,
            LectureSession.date <= today
        )
        
        if subj.subject_type == 'practical':
            session_query = session_query.filter_by(batch=student_batch)
            
        conducted_sessions = session_query.all()
        conducted = len(conducted_sessions)
        
        attended = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.session_id.in_([s.id for s in conducted_sessions]),
            Attendance.is_present == True
        ).count() if conducted > 0 else 0
        
        pct = (attended / conducted * 100) if conducted > 0 else 0
        
        subject_metrics.append({
            'name': subj.name,
            'type': subj.subject_type.capitalize(),
            'conducted': conducted,
            'attended': attended,
            'percentage': round(pct, 1)
        })
        
    subject_metrics.sort(key=lambda x: (x['type'], x['name']))
        
    august_sessions = LectureSession.query.filter(
        LectureSession.date >= datetime(2026, 8, 1).date(),
        LectureSession.session_type == 'theory'
    ).order_by(LectureSession.date).all()
    
    attended_ids = [a.session_id for a in Attendance.query.filter_by(student_id=user_id, is_present=True).all()]
    
    weeks_dict = defaultdict(lambda: {'days': {'M':[], 'T':[], 'W':[], 'Th':[], 'F':[]}})
    day_map = {1: 'M', 2: 'T', 3: 'W', 4: 'Th', 5: 'F'}
    
    for s in august_sessions:
        y, wk, d = s.date.isocalendar()
        if d > 5: continue # Skip weekends
        
        week_num = wk - 31 # Aug 3 is ISO week 32. So 32-31 = Week 1
        week_label = f"Week {week_num}"
        
        start_of_week = s.date - timedelta(days=d-1)
        end_of_week = start_of_week + timedelta(days=4)
        date_range = f"{start_of_week.strftime('%b %d')} - {end_of_week.strftime('%b %d')}"
        
        weeks_dict[week_label]['week_label'] = week_label
        weeks_dict[week_label]['date_range'] = date_range
        
        subj = Subject.query.get(s.subject_id)
        weeks_dict[week_label]['days'][day_map[d]].append({
            'id': s.id,
            'name': subj.name,
            'is_present': s.id in attended_ids
        })
        
    august_weeks = list(weeks_dict.values())
    august_weeks.sort(key=lambda x: x['week_label'])
        
    return render_template(
        'student/attendance_dashboard.html',
        summary=summary,
        theory_skips=theory_skips,
        practical_skips=practical_skips,
        subject_metrics=subject_metrics,
        august_weeks=august_weeks # Pass the new timetable to the template
    )


@student_bp.route('/api/mark_self_attendance', methods=['POST'])
def mark_self_attendance():
    """AJAX endpoint for students to manually track their attendance."""
    session_id = request.json.get('session_id')
    is_present = request.json.get('is_present')
    user_id = session.get('user_id')
    
    att = Attendance.query.filter_by(session_id=session_id, student_id=user_id).first()
    if not att:
        att = Attendance(session_id=session_id, student_id=user_id, is_present=is_present)
        db.session.add(att)
    else:
        att.is_present = is_present
        
    db.session.commit()
    
    # Recalculate their specific metrics instantly
    calculate_attendance.callback()
    
    return jsonify({"success": True})

@student_bp.route('/api/cron/trigger-attendance', methods=['GET'])
def cron_trigger():
    # Fallback nightly reconciliation just in case
    secret = request.args.get('key')
    expected_secret = os.getenv('CRON_SECRET', 'secure_attendance_sync_20519884422')
    
    if secret != expected_secret:
        return "Unauthorized", 401
        
    try:
        calculate_attendance.callback()
        return "Attendance calculated successfully", 200
    except Exception as e:
        return f"Error: {str(e)}", 500

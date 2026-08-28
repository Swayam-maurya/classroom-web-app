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
    
    subjects = Subject.query.filter_by(branch=student.branch, year=student.year).all()
    student_batch = determine_batch(student.roll_no)
    
    subject_metrics = []
    today = datetime.utcnow().date()
    
    # --- NEW: Live Totals for the Top Rings ---
    t_conducted = 0
    t_attended = 0
    p_conducted = 0
    p_attended = 0
    
    for subj in subjects:
        session_query = LectureSession.query.filter(
            LectureSession.subject_id == subj.id,
            LectureSession.date <= today,
            LectureSession.status.notin_(['cancelled', 'holiday']) # NEW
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
        
        # Add to live totals
        if subj.subject_type == 'theory':
            t_conducted += conducted
            t_attended += attended
        else:
            p_conducted += conducted
            p_attended += attended
        
        subject_metrics.append({
            'name': subj.name,
            'type': subj.subject_type.capitalize(),
            'conducted': conducted,
            'attended': attended,
            'percentage': round(pct, 1)
        })
        
    subject_metrics.sort(key=lambda x: (x['type'], x['name']))
    
    # --- NEW: Create a live summary object instead of using the database cache ---
    live_summary = {
        'theory_conducted': t_conducted,
        'theory_attended': t_attended,
        'theory_percentage': (t_attended / t_conducted * 100) if t_conducted > 0 else 0.0,
        'practical_conducted': p_conducted,
        'practical_attended': p_attended,
        'practical_percentage': (p_attended / p_conducted * 100) if p_conducted > 0 else 0.0,
        'last_updated': datetime.utcnow()
    }
    
    theory_skips = calculate_safe_skips(t_attended, t_conducted)
    practical_skips = calculate_safe_skips(p_attended, p_conducted)

    # --- Fetch August Timetable grouped by Week ---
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
            'is_present': s.id in attended_ids,
            'status': s.status # NEW: Pass status to template
        })
        
    august_weeks = list(weeks_dict.values())
    august_weeks.sort(key=lambda x: x['week_label'])
        
    return render_template(
        'student/attendance_dashboard.html',
        summary=live_summary,  # <-- Pass the LIVE math here!
        theory_skips=theory_skips,
        practical_skips=practical_skips,
        subject_metrics=subject_metrics,
        august_weeks=august_weeks
    )


@student_bp.route('/api/mark_self_attendance', methods=['POST'])
def mark_self_attendance():
    """AJAX endpoint for students to manually track their attendance."""
    session_id = request.json.get('session_id')
    is_present = request.json.get('is_present')
    user_id = session.get('user_id')
    student = User.query.get(user_id)
    
    # 1. Save the individual class mark
    att = Attendance.query.filter_by(session_id=session_id, student_id=user_id).first()
    if not att:
        att = Attendance(session_id=session_id, student_id=user_id, is_present=is_present)
        db.session.add(att)
    else:
        att.is_present = is_present
        
    db.session.commit()
    
    # 2. Instantly recalculate ONLY this student's summary (No heavy server load!)
    summary = AttendanceSummary.query.filter_by(student_id=user_id).first()
    if not summary:
        summary = AttendanceSummary(student_id=user_id)
        db.session.add(summary)
        
    today = datetime.utcnow().date()
    student_batch = determine_batch(student.roll_no)
    
    # -- Theory Math --
    theory_sessions = LectureSession.query.join(Subject).filter(
        LectureSession.session_type == 'theory',
        Subject.branch == student.branch,
        Subject.year == student.year,
        LectureSession.date <= today
    ).all()
    theory_conducted = len(theory_sessions)
    theory_attended = Attendance.query.filter(
        Attendance.student_id == user_id,
        Attendance.session_id.in_([s.id for s in theory_sessions]),
        Attendance.is_present == True
    ).count() if theory_conducted > 0 else 0
    
    # -- Practical Math --
    practical_sessions = LectureSession.query.join(Subject).filter(
        LectureSession.session_type == 'practical',
        LectureSession.batch == student_batch,
        Subject.branch == student.branch,
        Subject.year == student.year,
        LectureSession.date <= today
    ).all()
    practical_conducted = len(practical_sessions)
    practical_attended = Attendance.query.filter(
        Attendance.student_id == user_id,
        Attendance.session_id.in_([s.id for s in practical_sessions]),
        Attendance.is_present == True
    ).count() if practical_conducted > 0 else 0
    
    summary.theory_conducted = theory_conducted
    summary.theory_attended = theory_attended
    summary.theory_percentage = (theory_attended / theory_conducted * 100) if theory_conducted > 0 else 0.0
    summary.practical_conducted = practical_conducted
    summary.practical_attended = practical_attended
    summary.practical_percentage = (practical_attended / practical_conducted * 100) if practical_conducted > 0 else 0.0
    summary.last_updated = datetime.utcnow()
    
    db.session.commit()
    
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

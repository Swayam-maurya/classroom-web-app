from flask import Blueprint, render_template, session, redirect, url_for, request
from app.models import AttendanceSummary, User, Subject, LectureSession, Attendance
import math
from commands import calculate_attendance, determine_batch
import os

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
        # Math: attended / (conducted + skips) = 0.75
        skips = (attended / target) - conducted
        return math.floor(skips)
    else:
        # Math: (attended + req) / (conducted + req) = 0.75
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
        
    # --- NEW: Subject-wise breakdown ---
    subjects = Subject.query.filter_by(branch=student.branch, year=student.year).all()
    student_batch = determine_batch(student.roll_no)
    
    subject_metrics = []
    for subj in subjects:
        # Base query to find all sessions for this specific subject
        session_query = LectureSession.query.filter_by(subject_id=subj.id)
        
        # Filter practicals down to the student's specific batch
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
        
    # Sort them so Theory is listed before Practical
    subject_metrics.sort(key=lambda x: (x['type'], x['name']))
        
    return render_template(
        'student/attendance_dashboard.html',
        summary=summary,
        theory_skips=theory_skips,
        practical_skips=practical_skips,
        subject_metrics=subject_metrics
    )

@student_bp.route('/api/cron/trigger-attendance', methods=['GET'])
def cron_trigger():
    # Require a secret key so students can't just refresh this page and spam your database
    secret = request.args.get('key')
    expected_secret = os.getenv('CRON_SECRET', 'my_super_secret_cron_key_123')
    
    if secret != expected_secret:
        return "Unauthorized", 401
        
    try:
        # Run the exact same logic
        calculate_attendance.callback()
        return "Attendance calculated successfully", 200
    except Exception as e:
        return f"Error: {str(e)}", 500
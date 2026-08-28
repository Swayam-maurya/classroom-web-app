from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from app.models import User, AttendanceSummary, Subject, LectureSession, Attendance
from datetime import datetime, timedelta
from app import db

student_bp = Blueprint('student', __name__, url_prefix='/student')

@student_bp.route('/attendance')
def view_attendance():
    if session.get('role') not in ['student', 'student_admin']:
        return redirect(url_for('main.index'))

    student = User.query.get(session.get('user_id'))
    summary = AttendanceSummary.query.filter_by(student_id=student.id).first()

    # --- 1. Subject-wise Breakdown ---
    subjects = Subject.query.filter_by(branch=student.branch, year=student.year).all()
    subject_metrics = []
    today = datetime.utcnow().date()

    for subj in subjects:
        session_query = LectureSession.query.filter(
            LectureSession.subject_id == subj.id,
            LectureSession.date <= today,
            LectureSession.status.notin_(['cancelled', 'holiday']) # Ignore holidays for accurate math
        ).all()
        
        conducted = len(session_query)
        attended = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.session_id.in_([s.id for s in session_query]),
            Attendance.is_present == True
        ).count() if conducted > 0 else 0
        
        percentage = round((attended / conducted * 100), 1) if conducted > 0 else 0
        
        subject_metrics.append({
            'name': subj.name,
            'type': subj.subject_type.title(),
            'attended': attended,
            'conducted': conducted,
            'percentage': percentage
        })

    # --- 2. Generate Chronological Self-Track Grid (Aug 3 to Oct 31) ---
    start_date = datetime(2026, 8, 3).date()
    end_date = datetime(2026, 10, 31).date()
    
    # CRITICAL FIX: order_by(LectureSession.date) ensures weeks are perfectly sequential
    all_sessions = LectureSession.query.filter(
        LectureSession.date >= start_date,
        LectureSession.date <= end_date,
        LectureSession.session_type == 'theory',
        LectureSession.subject_id.in_([s.id for s in subjects if s.subject_type == 'theory'])
    ).order_by(LectureSession.date, LectureSession.id).all()

    attended_ids = {a.session_id for a in Attendance.query.filter_by(student_id=student.id, is_present=True).all()}
    
    august_weeks = []
    current_week_dict = None
    day_map = {1: 'M', 2: 'T', 3: 'W', 4: 'Th', 5: 'F'}

    for s in all_sessions:
        y, wk, d = s.date.isocalendar()
        if d > 5: continue # Skip weekends
        
        # Aug 3 is ISO week 32. So week 32 - 31 = Week 1.
        week_num = wk - 31 
        
        if not current_week_dict or current_week_dict['week_num'] != week_num:
            if current_week_dict:
                august_weeks.append(current_week_dict)
            w_start = s.date - timedelta(days=d-1)
            w_end = w_start + timedelta(days=4)
            current_week_dict = {
                'week_num': week_num,
                'date_range': f"{w_start.strftime('%b %d')} - {w_end.strftime('%b %d')}",
                'days': {'M': [], 'T': [], 'W': [], 'Th': [], 'F': []}
            }
            
        subj = next((x for x in subjects if x.id == s.subject_id), None)
        if subj:
            current_week_dict['days'][day_map[d]].append({
                'id': s.id,
                'name': subj.name,
                'is_present': s.id in attended_ids,
                'status': s.status
            })
            
    if current_week_dict:
        august_weeks.append(current_week_dict)

    # --- 3. Bunk/Recover Logic ---
    def calc_skips(attended, conducted):
        if conducted == 0: return 0
        current_pct = attended / conducted
        if current_pct > 0.75:
            skips = 0
            while (attended / (conducted + skips + 1)) >= 0.75:
                skips += 1
            return skips
        elif current_pct == 0.75:
            return 0
        else:
            req = 0
            while ((attended + req) / (conducted + req)) < 0.75:
                req += 1
            return -req

    theory_skips = calc_skips(summary.theory_attended, summary.theory_conducted) if summary else 0
    practical_skips = calc_skips(summary.practical_attended, summary.practical_conducted) if summary else 0

    # Auto-Slide to current week
    today_iso = datetime.utcnow().date().isocalendar()
    current_week_target = today_iso[1] - 31 if today_iso[1] >= 32 else 1
    if current_week_target < 1: current_week_target = 1
    if current_week_target > len(august_weeks): current_week_target = len(august_weeks) if len(august_weeks) > 0 else 1

    return render_template(
        'student/attendance_dashboard.html',
        summary=summary,
        subject_metrics=subject_metrics,
        august_weeks=august_weeks,
        theory_skips=theory_skips,
        practical_skips=practical_skips,
        current_week_target=current_week_target
    )

@student_bp.route('/attendance/mark', methods=['POST'])
def mark_self_attendance():
    if session.get('role') not in ['student', 'student_admin']:
        return jsonify({'error': 'Unauthorized'}), 403
        
    data = request.get_json()
    session_id = data.get('session_id')
    is_present = data.get('is_present')
    student_id = session.get('user_id')
    
    att = Attendance.query.filter_by(session_id=session_id, student_id=student_id).first()
    if att:
        att.is_present = is_present
    else:
        att = Attendance(session_id=session_id, student_id=student_id, is_present=is_present)
        db.session.add(att)
        
    db.session.commit()
    return jsonify({'success': True})
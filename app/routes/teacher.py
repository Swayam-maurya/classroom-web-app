from flask import Blueprint, render_template, request, redirect, url_for, session, flash, make_response, copy_current_request_context
from app.models import User, Subject, LectureSession, Attendance, AttendanceSummary, PushSubscription
from datetime import datetime, timedelta
from app import db
import re, json, os, threading
from commands import determine_batch

teacher_bp = Blueprint('teacher', __name__, url_prefix='/teacher')

def require_teacher():
    if session.get('role') not in ['teacher', 'admin']:
        flash('Permission denied. Teachers only.', 'error')
        return False
    return True

def recalculate_summary(student):
    """Recompute one student's cached summary immediately after a save."""
    summary = AttendanceSummary.query.filter_by(student_id=student.id).first()
    if not summary:
        summary = AttendanceSummary(student_id=student.id)
        db.session.add(summary)

    student_batch = determine_batch(student.roll_no)

    theory_sessions = LectureSession.query.join(Subject).filter(
        LectureSession.session_type == 'theory',
        Subject.branch == student.branch,
        Subject.year == student.year,
        LectureSession.status.notin_(['cancelled', 'holiday'])
    ).all()
    theory_conducted = len(theory_sessions)
    theory_attended = Attendance.query.filter(
        Attendance.student_id == student.id,
        Attendance.session_id.in_([s.id for s in theory_sessions]),
        Attendance.is_present == True
    ).count() if theory_conducted else 0

    practical_sessions = LectureSession.query.join(Subject).filter(
        LectureSession.session_type == 'practical',
        LectureSession.batch == student_batch,
        Subject.branch == student.branch,
        Subject.year == student.year,
        LectureSession.status.notin_(['cancelled', 'holiday'])
    ).all()
    practical_conducted = len(practical_sessions)
    practical_attended = Attendance.query.filter(
        Attendance.student_id == student.id,
        Attendance.session_id.in_([s.id for s in practical_sessions]),
        Attendance.is_present == True
    ).count() if practical_conducted else 0

    summary.theory_conducted = theory_conducted
    summary.theory_attended = theory_attended
    summary.theory_percentage = (theory_attended / theory_conducted * 100) if theory_conducted else 0.0
    summary.practical_conducted = practical_conducted
    summary.practical_attended = practical_attended
    summary.practical_percentage = (practical_attended / practical_conducted * 100) if practical_conducted else 0.0
    summary.last_updated = datetime.utcnow()

def notify_student(student, subject_name, is_present):
    subs = PushSubscription.query.filter_by(user_id=student.id).all()
    if not subs: return
    
    from pywebpush import webpush, WebPushException
    
    status_text = "marked PRESENT ✅" if is_present else "marked ABSENT ❌"
    payload = json.dumps({
        "title": f"Attendance — {subject_name}",
        "body": f"You were just {status_text}. Flag your teacher right now if that's wrong."
    })
    
    vapid_private = os.getenv('VAPID_PRIVATE_KEY')
    if not vapid_private: return 
        
    for sub in list(subs):
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload, vapid_private_key=vapid_private, vapid_claims={"sub": "mailto:admin@share-it.com"}
            )
        except WebPushException:
            db.session.delete(sub)
            db.session.commit()

@teacher_bp.route('/attendance/take', methods=['GET', 'POST'])
def take_attendance():
    if not require_teacher():
        return redirect(url_for('main.index'))

    teacher_id = session.get('user_id')
    teacher = User.query.get(teacher_id)
    branch = teacher.branch if teacher.branch else 'EXTC'
    year = teacher.year if teacher.year else 3

    students = User.query.filter(User.role.in_(['student', 'student_admin']), User.branch == branch, User.year == year).all()

    def get_roll_num(student):
        if not student.roll_no: return 0
        match = re.search(r'\d+', str(student.roll_no))
        return int(match.group()) if match else 0
    students.sort(key=get_roll_num)

    subjects = Subject.query.filter_by(branch=branch, year=year).all()

    if request.method == 'POST':
        session_id = request.form.get('session_id') # Fetch clicked tile ID
        subject_id = request.form.get('subject_id')
        session_type = request.form.get('session_type')
        batch = request.form.get('batch') if session_type == 'practical' else None
        is_extra = 'is_extra_lecture' in request.form
        lecture_status = request.form.get('status', 'completed')
        present_ids = set(request.form.getlist('present_ids'))

        subject = Subject.query.get(subject_id)
        
        # If teacher clicked a specific tile, update THAT exact session
        if session_id:
            new_session = LectureSession.query.get(session_id)
            if new_session:
                new_session.status = lecture_status
                new_session.is_extra_lecture = is_extra
                new_session.subject_id = subject.id # Just in case they changed the dropdown manually
                Attendance.query.filter_by(session_id=new_session.id).delete()
        else:
            # Fallback for ad-hoc sessions or practicals
            existing_session = LectureSession.query.filter_by(
                subject_id=subject.id, date=datetime.utcnow().date(), session_type=session_type, batch=batch
            ).first()

            if existing_session:
                new_session = existing_session
                new_session.status = lecture_status
                new_session.is_extra_lecture = is_extra
                Attendance.query.filter_by(session_id=new_session.id).delete()
            else:
                new_session = LectureSession(
                    subject_id=subject.id, teacher_id=teacher_id, date=datetime.utcnow().date(),
                    session_type=session_type, batch=batch, is_extra_lecture=is_extra, status=lecture_status
                )
                db.session.add(new_session)
            
        db.session.flush()

        if lecture_status in ['cancelled', 'holiday']:
            db.session.commit()
            flash(f'{subject.name} marked as {lecture_status.title()}.', 'info')
            return redirect(url_for('teacher.take_attendance'))

        roster = students
        if session_type == 'practical' and batch:
            roster = [s for s in students if determine_batch(s.roll_no) == batch]

        marks = {}
        for student in roster:
            is_present = str(student.id) in present_ids
            marks[student.id] = is_present
            db.session.add(Attendance(session_id=new_session.id, student_id=student.id, is_present=is_present))
            recalculate_summary(student)

        db.session.commit()

        @copy_current_request_context
        def send_all_pushes(student_roster, subject_name, attendance_marks):
            for student in student_roster:
                notify_student(student, subject_name, attendance_marks[student.id])

        threading.Thread(target=send_all_pushes, args=(roster, subject.name, marks)).start()

        flash(f'Attendance saved for {len(roster)} students — {subject.name}.', 'success')
        return redirect(url_for('teacher.attendance_pdf', session_id=new_session.id))

    theory_subjects = [s for s in subjects if s.subject_type == 'theory']
    
    # Generate Timetable exactly like Student Dashboard
    start_date = datetime(2026, 8, 3).date()
    end_date = datetime(2026, 10, 31).date()
    all_sessions = LectureSession.query.filter(
        LectureSession.date >= start_date,
        LectureSession.date <= end_date,
        LectureSession.session_type == 'theory'
    ).order_by(LectureSession.date, LectureSession.id).all()

    teacher_weeks = []
    current_week_dict = None
    day_map = {1: 'M', 2: 'T', 3: 'W', 4: 'Th', 5: 'F'}

    # Track the current active week to auto-slide to it on page load
    today_iso = datetime.utcnow().date().isocalendar()
    current_week_target = today_iso[1] - 31 if today_iso[1] >= 32 else 1

    for s in all_sessions:
        y, wk, d = s.date.isocalendar()
        if d > 5: continue
        
        week_num = wk - 31
        week_label = f"Week {week_num}"
        
        if not current_week_dict or current_week_dict['label'] != week_label:
            if current_week_dict:
                teacher_weeks.append(current_week_dict)
            w_start = s.date - timedelta(days=d-1)
            w_end = w_start + timedelta(days=4)
            current_week_dict = {
                'label': week_label,
                'week_num': week_num,
                'date_range': f"{w_start.strftime('%b %d')} - {w_end.strftime('%b %d')}",
                'days': {'M': [], 'T': [], 'W': [], 'Th': [], 'F': []}
            }
            
        subj = Subject.query.get(s.subject_id)
        
        # Check if attendance is already marked
        marked_count = Attendance.query.filter_by(session_id=s.id).count()
        is_marked = marked_count > 0

        current_week_dict['days'][day_map[d]].append({
            'id': s.id,
            'name': subj.name,
            'subject_id': subj.id,
            'status': s.status,
            'date_str': s.date.strftime('%d %b %Y'),
            'is_marked': is_marked
        })
        
    if current_week_dict:
        teacher_weeks.append(current_week_dict)

    # Class report generation
    report_data = []
    today = datetime.utcnow().date()
    for student in students:
        student_row = {'roll_no': student.roll_no, 'name': student.full_name, 'subjects': {}, 'total_attended': 0, 'total_conducted': 0}
        for subj in theory_subjects:
            sessions = LectureSession.query.filter(LectureSession.subject_id == subj.id, LectureSession.session_type == 'theory', LectureSession.date <= today, LectureSession.status.notin_(['cancelled', 'holiday'])).all()
            conducted = len(sessions)
            attended = Attendance.query.filter(Attendance.student_id == student.id, Attendance.session_id.in_([s.id for s in sessions]), Attendance.is_present == True).count() if conducted > 0 else 0
            student_row['subjects'][subj.name] = {'attended': attended, 'conducted': conducted, 'pct': round((attended / conducted * 100), 2) if conducted > 0 else 0}
            student_row['total_attended'] += attended
            student_row['total_conducted'] += conducted
        overall = (student_row['total_attended'] / student_row['total_conducted'] * 100) if student_row['total_conducted'] > 0 else 0
        student_row['overall_pct'] = round(overall, 2)
        report_data.append(student_row)

    class_summaries = AttendanceSummary.query.join(User).filter(User.branch == branch, User.year == year).all()
    avg_theory = sum(s.theory_percentage for s in class_summaries) / len(class_summaries) if class_summaries else 0
    avg_practical = sum(s.practical_percentage for s in class_summaries) / len(class_summaries) if class_summaries else 0

    return render_template(
        'teacher/take_attendance.html', 
        students=students, subjects=subjects, teacher=teacher,
        avg_theory=round(avg_theory, 1), avg_practical=round(avg_practical, 1),
        theory_subjects=theory_subjects, report_data=report_data,
        teacher_weeks=teacher_weeks, current_week_target=current_week_target
    )

@teacher_bp.route('/attendance/session/<int:session_id>/pdf')
def attendance_pdf(session_id):
    if not require_teacher(): return redirect(url_for('main.index'))
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except ImportError:
        flash('PDF generation library (reportlab) is not installed.', 'error')
        return redirect(url_for('teacher.take_attendance'))
        
    from io import BytesIO
    lecture_session = LectureSession.query.get_or_404(session_id)
    subject = Subject.query.get(lecture_session.subject_id)
    present = Attendance.query.filter_by(session_id=session_id, is_present=True).all()

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 50

    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, f"{subject.name} — {lecture_session.session_type.title()} — {lecture_session.date.strftime('%d %b %Y')}")
    y -= 25
    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Present: {len(present)} students")
    y -= 25

    for att in present:
        student = User.query.get(att.student_id)
        c.drawString(60, y, f"{student.roll_no}   {student.full_name}")
        y -= 18
        if y < 50:
            c.showPage()
            y = height - 50

    c.save()
    buf.seek(0)
    response = make_response(buf.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=attendance_{lecture_session.date}_{subject.name.replace(" ", "_")}.pdf'
    return response
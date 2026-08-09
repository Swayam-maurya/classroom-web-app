from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.models import User, Subject, LectureSession, Attendance, AttendanceSummary
from datetime import datetime
from app import db
import re

teacher_bp = Blueprint('teacher', __name__, url_prefix='/teacher')

def require_teacher():
    """Ensure current user is a teacher."""
    if session.get('role') not in ['teacher', 'admin']:
        flash('Permission denied. Teachers only.', 'error')
        return False
    return True

@teacher_bp.route('/attendance/take', methods=['GET', 'POST'])
def take_attendance():
    if not require_teacher():
        return redirect(url_for('main.index'))

    teacher_id = session.get('user_id')
    teacher = User.query.get(teacher_id)
    
    # Fetch all students
    students = User.query.filter(
        User.role.in_(['student', 'student_admin']),
        User.branch == teacher.branch,
        User.year == teacher.year
    ).all()

    def get_roll_num(student):
        if not student.roll_no: return 0
        match = re.search(r'\d+', str(student.roll_no))
        return int(match.group()) if match else 0
        
    students.sort(key=get_roll_num)
    subjects = Subject.query.filter_by(branch=teacher.branch, year=teacher.year).all()

    # --- POST REQUEST LOGIC (Keep your existing attendance saving code here) ---
    if request.method == 'POST':
        # ... (Keep your existing POST block exactly as it is) ...
        pass
    # --------------------------------------------------------------------------

    # --- NEW: CALCULATE PDF-STYLE CLASS REPORT ---
    theory_subjects = [s for s in subjects if s.subject_type == 'theory']
    report_data = []

    for student in students:
        student_row = {
            'roll_no': student.roll_no,
            'name': student.full_name,
            'subjects': {},
            'total_attended': 0,
            'total_conducted': 0
        }
        for subj in theory_subjects:
            # Count sessions and attendance for this specific subject
            sessions = LectureSession.query.filter_by(subject_id=subj.id, session_type='theory').all()
            conducted = len(sessions)
            attended = Attendance.query.filter(
                Attendance.student_id == student.id,
                Attendance.session_id.in_([s.id for s in sessions]),
                Attendance.is_present == True
            ).count() if conducted > 0 else 0
            
            student_row['subjects'][subj.name] = {
                'attended': attended,
                'conducted': conducted,
                'pct': round((attended / conducted * 100), 2) if conducted > 0 else 0
            }
            student_row['total_attended'] += attended
            student_row['total_conducted'] += conducted
            
        overall = (student_row['total_attended'] / student_row['total_conducted'] * 100) if student_row['total_conducted'] > 0 else 0
        student_row['overall_pct'] = round(overall, 2)
        report_data.append(student_row)

    # Calculate top metrics
    class_summaries = AttendanceSummary.query.join(User).filter(User.branch == teacher.branch, User.year == teacher.year).all()
    avg_theory = sum(s.theory_percentage for s in class_summaries) / len(class_summaries) if class_summaries else 0
    avg_practical = sum(s.practical_percentage for s in class_summaries) / len(class_summaries) if class_summaries else 0

    return render_template(
        'teacher/take_attendance.html', 
        students=students, 
        subjects=subjects,
        teacher=teacher,
        avg_theory=round(avg_theory, 1),
        avg_practical=round(avg_practical, 1),
        theory_subjects=theory_subjects,
        report_data=report_data
    )

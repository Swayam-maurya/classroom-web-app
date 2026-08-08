from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.models import User, Subject, LectureSession, Attendance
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
    
    # Fetch all students in the teacher's designated classroom
    # For your specific case, this will automatically grab the 73 TE EXTC students
    students = User.query.filter(
        User.role.in_(['student', 'student_admin']),
        User.branch == teacher.branch,
        User.year == teacher.year
    ).all()

    # Sort them perfectly by their numeric roll number
    def get_roll_num(student):
        if not student.roll_no: 
            return 0
        match = re.search(r'\d+', str(student.roll_no))
        return int(match.group()) if match else 0
        
    students.sort(key=get_roll_num)

    # Fetch subjects assigned to this classroom
    subjects = Subject.query.filter_by(branch=teacher.branch, year=teacher.year).all()

    if request.method == 'POST':
        subject_id = request.form.get('subject_id')
        session_type = request.form.get('session_type', 'theory')
        batch = request.form.get('batch', '') if session_type == 'practical' else None
        is_extra = request.form.get('is_extra_lecture') == 'on'
        
        # The frontend will send a list of student IDs who were marked PRESENT
        present_student_ids = request.form.getlist('present_ids') 
        
        try:
            # 1. Create the new Lecture Session
            new_session = LectureSession(
                subject_id=subject_id,
                teacher_id=teacher_id,
                date=datetime.utcnow().date(), # Or take from a date picker in the form
                session_type=session_type,
                batch=batch,
                is_extra_lecture=is_extra
            )
            db.session.add(new_session)
            db.session.flush() # Gets the new_session.id before committing
            
            # 2. Loop through ALL students in the class/batch to mark Present or Absent
            for student in students:
                # If taking practical attendance, only mark students in that specific batch
                if session_type == 'practical' and batch and batch not in student.roll_no:
                    continue 
                    
                is_present = str(student.id) in present_student_ids
                
                attendance_record = Attendance(
                    session_id=new_session.id,
                    student_id=student.id,
                    is_present=is_present
                )
                db.session.add(attendance_record)
                
            db.session.commit()
            flash('✅ Attendance recorded successfully!', 'success')
            return redirect(url_for('teacher.take_attendance'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error saving attendance: {str(e)}', 'error')

    return render_template(
        'teacher/take_attendance.html', 
        students=students, 
        subjects=subjects,
        teacher=teacher
    )
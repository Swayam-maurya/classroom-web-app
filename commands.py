import click
from flask.cli import with_appcontext
from app import db
# FIX: Added 'Subject' to the import list below
from app.models import User, LectureSession, Attendance, AttendanceSummary, Subject
import re
from datetime import datetime

def determine_batch(roll_no):
    """Helper to figure out A1, A2, or A3 based on numeric roll number."""
    if not roll_no: return None
    match = re.search(r'\d+', roll_no)
    if not match: return None
    num = int(match.group())
    if 1 <= num <= 24: return 'A1'
    if 25 <= num <= 48: return 'A2'
    if num >= 49: return 'A3'
    return None

@click.command(name='calculate-attendance')
@with_appcontext
def calculate_attendance():
    """Calculates daily attendance percentages for all students."""
    print("Starting daily attendance calculation...")
    
    students = User.query.filter(User.role.in_(['student', 'student_admin'])).all()
    
    for student in students:
        # Initialize or fetch the summary row for this student
        summary = AttendanceSummary.query.filter_by(student_id=student.id).first()
        if not summary:
            summary = AttendanceSummary(student_id=student.id)
            db.session.add(summary)
        
        student_batch = determine_batch(student.roll_no)
        
        # --- THEORY CALCULATION ---
        # FIX: Join the Subject model directly and filter accurately
        theory_sessions = LectureSession.query.join(Subject).filter(
            LectureSession.session_type == 'theory',
            Subject.branch == student.branch,
            Subject.year == student.year
        ).all()
        
        theory_conducted = len(theory_sessions)
        theory_attended = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.session_id.in_([s.id for s in theory_sessions]),
            Attendance.is_present == True
        ).count() if theory_conducted > 0 else 0
        
        # --- PRACTICAL CALCULATION ---
        # FIX: Join the Subject model directly and filter accurately
        practical_sessions = LectureSession.query.join(Subject).filter(
            LectureSession.session_type == 'practical',
            LectureSession.batch == student_batch,
            Subject.branch == student.branch,
            Subject.year == student.year
        ).all()
            
        practical_conducted = len(practical_sessions)
        practical_attended = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.session_id.in_([s.id for s in practical_sessions]),
            Attendance.is_present == True
        ).count() if practical_conducted > 0 else 0
        
        # Update the summary row
        summary.theory_conducted = theory_conducted
        summary.theory_attended = theory_attended
        summary.theory_percentage = (theory_attended / theory_conducted * 100) if theory_conducted > 0 else 0.0
        
        summary.practical_conducted = practical_conducted
        summary.practical_attended = practical_attended
        summary.practical_percentage = (practical_attended / practical_conducted * 100) if practical_conducted > 0 else 0.0
        
        summary.last_updated = datetime.utcnow()
        
    db.session.commit()
    print(f"Successfully updated attendance for {len(students)} students.")
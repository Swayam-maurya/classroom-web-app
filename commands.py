import click
from flask.cli import with_appcontext
from app import db
from app.models import User, LectureSession, Attendance, AttendanceSummary, Subject
import re
from datetime import datetime, timedelta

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

    today = datetime.utcnow().date()
    students = User.query.filter(User.role.in_(['student', 'student_admin'])).all()
    
    for student in students:
        summary = AttendanceSummary.query.filter_by(student_id=student.id).first()
        if not summary:
            summary = AttendanceSummary(student_id=student.id)
            db.session.add(summary)
        
        student_batch = determine_batch(student.roll_no)
        
        # --- THEORY CALCULATION (FIXED: Now respects holidays & cancellations) ---
        theory_sessions = LectureSession.query.join(Subject).filter(
            LectureSession.session_type == 'theory',
            Subject.branch == student.branch,
            Subject.year == student.year,
            LectureSession.date <= today,
            LectureSession.status.notin_(['cancelled', 'holiday']) # NEW CRITICAL FIX
        ).all()
        
        theory_conducted = len(theory_sessions)
        theory_attended = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.session_id.in_([s.id for s in theory_sessions]),
            Attendance.is_present == True
        ).count() if theory_conducted > 0 else 0
        
        # --- PRACTICAL CALCULATION (FIXED) ---
        practical_sessions = LectureSession.query.join(Subject).filter(
            LectureSession.session_type == 'practical',
            LectureSession.batch == student_batch,
            Subject.branch == student.branch,
            Subject.year == student.year,
            LectureSession.date <= today,
            LectureSession.status.notin_(['cancelled', 'holiday']) # NEW CRITICAL FIX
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
    print(f"✅ Successfully updated attendance for {len(students)} students.")


@click.command(name='fix-july-data')
@with_appcontext
def fix_july_data():
    """Safely cleans and restores the July data."""
    print("1. Cleaning up old July sessions and attendance...")
    
    old_sessions = LectureSession.query.filter(
        LectureSession.date < datetime(2026, 8, 1).date(), 
        LectureSession.session_type == 'theory'
    ).all()
    
    if old_sessions:
        old_ids = [s.id for s in old_sessions]
        Attendance.query.filter(Attendance.session_id.in_(old_ids)).delete(synchronize_session=False)
        LectureSession.query.filter(LectureSession.id.in_(old_ids)).delete(synchronize_session=False)
        db.session.commit()

    print("2. Generating exactly 58 new sessions...")
    subjects = Subject.query.filter_by(branch='EXTC', year=3, subject_type='theory').all()
    subj_map = {s.name.upper().replace(' ', '').replace('&', ''): s for s in subjects}

    pdf_counts = {'DTSP': 15, 'DBMS': 10, 'DVLSI': 10, 'NTCS': 11, 'CCN': 12}
    session_lists = {'DTSP': [], 'DBMS': [], 'DVLSI': [], 'NTCS': [], 'CCN': []}
    teacher = User.query.filter_by(role='teacher').first()

    day_counter = 6
    for key, total in pdf_counts.items():
        actual_subj = subj_map.get(key)
        if not actual_subj: continue
        
        for i in range(total):
            new_session = LectureSession(
                subject_id=actual_subj.id,
                teacher_id=teacher.id if teacher else 1,
                date=datetime(2026, 7, (day_counter + i) % 25 + 6).date(),
                session_type='theory'
            )
            db.session.add(new_session)
            session_lists[key].append(new_session)
    db.session.commit()

    print("3. Applying PDF Attendance Matrix...")
    july_roster = {
        1: [7,4,4,5,6], 2: [7,7,6,6,5], 3: [11,9,8,8,10], 4: [7,8,5,7,10], 5: [7,10,4,7,5],
        6: [13,10,8,9,12], 7: [14,10,8,10,11], 8: [12,6,5,7,10], 9: [13,6,7,7,11], 10: [10,8,6,6,10],
        11: [10,6,6,8,8], 12: [13,9,10,10,12], 13: [14,10,9,9,10], 14: [5,4,4,5,8], 15: [15,10,10,11,11],
        16: [5,4,4,4,8], 17: [10,7,6,8,7], 18: [4,3,4,5,9], 19: [14,10,9,10,11], 20: [7,4,4,4,4],
        21: [11,9,8,11,11], 22: [10,6,5,6,7], 23: [13,8,8,8,9], 24: [10,7,6,8,9], 25: [1,1,0,0,2],
        26: [12,9,8,7,9], 27: [9,4,7,6,10], 28: [14,7,9,6,11], 29: [11,7,6,6,10], 30: [12,7,8,9,8],
        31: [4,3,2,0,1], 32: [11,6,6,5,7], 33: [14,9,8,8,11], 34: [12,9,8,8,11], 35: [7,3,4,5,10],
        36: [10,7,6,9,8], 37: [8,7,6,10,8], 38: [9,4,5,7,7], 39: [6,2,4,2,4], 40: [8,5,3,6,5],
        41: [14,9,9,6,12], 42: [11,8,8,10,9], 43: [10,4,6,6,12], 44: [9,7,5,7,7], 45: [12,8,8,8,9],
        46: [11,7,7,10,9], 47: [8,7,4,8,8], 48: [15,10,10,11,12], 49: [13,10,9,10,11], 50: [9,7,6,8,9],
        51: [15,10,10,11,12], 52: [13,10,9,10,11], 53: [4,2,2,3,2], 54: [12,8,7,9,9], 55: [12,6,7,8,9],
        56: [7,6,6,6,9], 57: [8,7,7,6,7], 58: [6,10,3,2,7], 59: [7,10,5,4,7], 60: [11,8,7,10,8],
        61: [13,10,10,11,12], 62: [14,7,9,6,11], 63: [9,6,5,6,7], 64: [11,8,6,6,6], 65: [8,8,7,5,11],
        66: [15,9,10,8,12], 67: [6,3,5,5,7], 68: [9,6,6,8,11], 69: [14,10,9,10,11], 70: [12,8,6,9,9],
        71: [7,10,5,3,7], 72: [5,1,4,5,6], 73: [5,2,2,2,3]
    }

    students = User.query.filter(User.role.in_(['student', 'student_admin'])).all()
    for student in students:
        match = re.search(r'\d+', str(student.roll_no))
        if not match: continue
        roll_int = int(match.group())
        
        if roll_int in july_roster:
            counts = july_roster[roll_int]
            for idx, key in enumerate(['DTSP', 'DBMS', 'DVLSI', 'NTCS', 'CCN']):
                if key in session_lists:
                    for s_idx, session_obj in enumerate(session_lists[key]):
                        is_present = (s_idx < counts[idx])
                        db.session.add(Attendance(
                            session_id=session_obj.id, 
                            student_id=student.id, 
                            is_present=is_present
                        ))

    db.session.commit()
    print("✅ Data fully restored! Run 'flask calculate-attendance' now.")


@click.command(name='extend-timetable-safely')
@with_appcontext
def extend_timetable_safely():
    """Completely rebuilds Aug-Oct chronologically to fix week order, preserving all attendance."""
    print("1. Backing up student attendance for August...")
    
    # Fetch all sessions from Aug 1 onwards
    aug_onwards_sessions = LectureSession.query.filter(
        LectureSession.date >= datetime(2026, 8, 1).date(),
        LectureSession.session_type == 'theory'
    ).all()
    
    # Backup structure: (date, subject_id) -> [ list of attendance objects ]
    attendance_backup = {}
    session_ids = [s.id for s in aug_onwards_sessions]
    
    if session_ids:
        attendances = Attendance.query.filter(Attendance.session_id.in_(session_ids)).all()
        session_map = {s.id: (s.date, s.subject_id) for s in aug_onwards_sessions}
        
        for att in attendances:
            s_date, s_subj = session_map[att.session_id]
            key = (s_date, s_subj)
            if key not in attendance_backup:
                attendance_backup[key] = []
            attendance_backup[key].append({
                'student_id': att.student_id,
                'is_present': att.is_present
            })
        
        # Delete old records to allow clean chronological rebuild
        print("2. Wiping old out-of-order sessions to fix week tracking...")
        Attendance.query.filter(Attendance.session_id.in_(session_ids)).delete(synchronize_session=False)
        LectureSession.query.filter(LectureSession.id.in_(session_ids)).delete(synchronize_session=False)
        db.session.commit()

    print("3. Generating Sept & Oct timetable chronologically...")
    holidays = [datetime(2026, 8, 26).date(), datetime(2026, 8, 28).date()]
    
    subjects = Subject.query.filter_by(branch='EXTC', year=3, subject_type='theory').all()
    subj_map = {s.name.upper().replace(' ', '').replace('&', ''): s for s in subjects}
    teacher = User.query.filter_by(role='teacher').first()
    t_id = teacher.id if teacher else 1
    
    timetable = {
        0: ['NTCS', 'CCN', 'DBMS', 'DVLSI'],
        1: ['NTCS', 'DTSP', 'CCN', 'DVLSI'],
        2: ['DVLSI', 'DBMS', 'DTSP'],
        3: ['NTCS'],
        4: ['DBMS', 'DTSP', 'CCN']
    }
    
    start_date = datetime(2026, 8, 3).date()
    restored_count = 0
    
    # 13 weeks covers from Aug 3 up to Oct 31
    for week in range(13): 
        for day in range(5):
            current_date = start_date + timedelta(weeks=week, days=day)
            
            # Stop if we bleed into November
            if current_date.month > 10: continue
            
            day_status = 'holiday' if current_date in holidays else 'scheduled'
            
            for subj_key in timetable[day]:
                actual_subj = subj_map.get(subj_key)
                if actual_subj:
                    new_session = LectureSession(
                        subject_id=actual_subj.id, teacher_id=t_id,
                        date=current_date, session_type='theory',
                        status=day_status
                    )
                    db.session.add(new_session)
                    db.session.flush() # Secure the new chronological ID
                    
                    # Restore attendance if we backed it up for this date/subject
                    key = (current_date, actual_subj.id)
                    if key in attendance_backup:
                        for backup_att in attendance_backup[key]:
                            new_att = Attendance(
                                session_id=new_session.id,
                                student_id=backup_att['student_id'],
                                is_present=backup_att['is_present']
                            )
                            db.session.add(new_att)
                            restored_count += 1
    
    # Clear the summary cache so the dashboard maths force a refresh
    AttendanceSummary.query.delete()
    db.session.commit()
    print(f"✅ Timetable successfully rebuilt in chronological order!")
    print(f"✅ Restored {restored_count} manual attendance entries.")
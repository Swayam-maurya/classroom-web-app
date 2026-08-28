import click
from flask.cli import with_appcontext
from app import db
# FIX: Added 'Subject' to the import list below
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
            Subject.year == student.year,
            LectureSession.date <= today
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
            Subject.year == student.year,
            LectureSession.date <= today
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


# @click.command(name='seed-july-data')
# @with_appcontext
# def seed_july_data():
#     """Seeds the database with the exact July Defaulter List data."""
#     print("Starting July 2026 Data Import...")
    
#     # 1. Ensure the 5 Theory Subjects Exist
#     subjects_data = {
#         'DTSP': 15, 'DBMS': 10, 'DVLSI': 10, 'NT&CS': 11, 'CCN': 12
#     }
    
#     subject_objs = {}
#     for sub_name, total_lectures in subjects_data.items():
#         # Check if subject exists, if not create it
#         subj = Subject.query.filter_by(name=sub_name, branch='EXTC', year=3).first()
#         if not subj:
#             # We assign created_by=1 as a fallback (assuming an admin exists)
#             admin = User.query.filter_by(role='admin').first()
#             admin_id = admin.id if admin else 1
#             subj = Subject(name=sub_name, subject_type='theory', branch='EXTC', year=3, created_by=admin_id)
#             db.session.add(subj)
#             db.session.commit()
#         subject_objs[sub_name] = subj

#     # 2. Create the Lecture Sessions for July
#     # We will create exactly 58 sessions in the database dated in July 2026
#     print("Generating Lecture Sessions...")
#     session_lists = { 'DTSP': [], 'DBMS': [], 'DVLSI': [], 'NT&CS': [], 'CCN': [] }
    
#     teacher = User.query.filter_by(role='teacher').first()
#     teacher_id = teacher.id if teacher else 1

#     # Clear old dummy sessions to prevent duplicates if run twice
#     LectureSession.query.filter(LectureSession.date < datetime(2026, 8, 1).date()).delete()
#     db.session.commit()

#     day_counter = 6 # Starting from July 6th as per your calendar
#     for sub_name, total in subjects_data.items():
#         for i in range(total):
#             # Space them out across the month
#             lecture_date = datetime(2026, 7, (day_counter + i) % 25 + 6).date() 
#             new_session = LectureSession(
#                 subject_id=subject_objs[sub_name].id,
#                 teacher_id=teacher_id,
#                 date=lecture_date,
#                 session_type='theory'
#             )
#             db.session.add(new_session)
#             session_lists[sub_name].append(new_session)
#     db.session.commit()

#     # 3. The Extracted July Attendance Data (Total attended per subject)
#     # Format -> Roll_No: [DTSP, DBMS, DVLSI, NT&CS, CCN]
#     july_roster = {
#         1: [7,4,4,5,6], 2: [7,7,6,6,5], 3: [11,9,8,8,10], 4: [7,8,5,7,10], 5: [7,10,4,7,5],
#         6: [13,10,8,9,12], 7: [14,10,8,10,11], 8: [12,6,5,7,10], 9: [13,6,7,7,11], 10: [10,8,6,6,10],
#         11: [10,6,6,8,8], 12: [13,9,10,10,12], 13: [14,10,9,9,10], 14: [5,4,4,5,8], 15: [15,10,10,11,11],
#         16: [5,4,4,4,8], 17: [10,7,6,8,7], 18: [4,3,4,5,9], 19: [14,10,9,10,11], 20: [7,4,4,4,4],
#         21: [11,9,8,11,11], 22: [10,6,5,6,7], 23: [13,8,8,8,9], 24: [10,7,6,8,9], 25: [1,1,0,0,2],
#         26: [12,9,8,7,9], 27: [9,4,7,6,10], 28: [14,7,9,6,11], 29: [11,7,6,6,10], 30: [12,7,8,9,8],
#         31: [4,3,2,0,1], 32: [11,6,6,5,7], 33: [14,9,8,8,11], 34: [12,9,8,8,11], 35: [7,3,4,5,10],
#         36: [10,7,6,9,8], 37: [8,7,6,10,8], 38: [9,4,5,7,7], 39: [6,2,4,2,4], 40: [8,5,3,6,5],
#         41: [14,9,9,6,12], 42: [11,8,8,10,9], 43: [10,4,6,6,12], 44: [9,7,5,7,7], 45: [12,8,8,8,9],
#         46: [11,7,7,10,9], 47: [8,7,4,8,8], 48: [15,10,10,11,12], 49: [13,10,9,10,11], 50: [9,7,6,8,9],
#         51: [15,10,10,11,12], 52: [13,10,9,10,11], 53: [4,2,2,3,2], 54: [12,8,7,9,9], 55: [12,6,7,8,9],
#         56: [7,6,6,6,9], 57: [8,7,7,6,7], 58: [6,10,3,2,7], 59: [7,10,5,4,7], 60: [11,8,7,10,8],
#         61: [13,10,10,11,12], 62: [14,7,9,6,11], 63: [9,6,5,6,7], 64: [11,8,6,6,6], 65: [8,8,7,5,11],
#         66: [15,9,10,8,12], 67: [6,3,5,5,7], 68: [9,6,6,8,11], 69: [14,10,9,10,11], 70: [12,8,6,9,9],
#         71: [7,10,5,3,7], 72: [5,1,4,5,6], 73: [5,2,2,2,3]
#     }

#     # 4. Apply Attendance for Registered Students
#     print("Mapping students to attendance records...")
#     students = User.query.filter(User.role.in_(['student', 'student_admin'])).all()
    
#     for student in students:
#         # Extract their roll number integer (e.g., gets 29 from "EXTC 29")
#         match = re.search(r'\d+', str(student.roll_no))
#         if not match: continue
#         roll_int = int(match.group())
        
#         # If they are in the PDF list, give them their exact attendance
#         if roll_int in july_roster:
#             counts = july_roster[roll_int]
#             subject_keys = ['DTSP', 'DBMS', 'DVLSI', 'NT&CS', 'CCN']
            
#             for idx, sub in enumerate(subject_keys):
#                 attended_count = counts[idx]
#                 sessions = session_lists[sub]
                
#                 # Mark True for the first 'attended_count' sessions, False for the rest
#                 for s_idx, session_obj in enumerate(sessions):
#                     is_present = (s_idx < attended_count)
                    
#                     att = Attendance(
#                         session_id=session_obj.id,
#                         student_id=student.id,
#                         is_present=is_present
#                     )
#                     db.session.add(att)

#     db.session.commit()
#     print("✅ July Data Import Complete! Run 'flask calculate-attendance' next to update the dashboards.")


@click.command(name='fix-july-data')
@with_appcontext
def fix_july_data():
    """Safely cleans and restores the July data."""
    print("1. Cleaning up old July sessions and attendance...")
    
    # Safely fetch old sessions
    old_sessions = LectureSession.query.filter(
        LectureSession.date < datetime(2026, 8, 1).date(), 
        LectureSession.session_type == 'theory'
    ).all()
    
    if old_sessions:
        old_ids = [s.id for s in old_sessions]
        # Delete the attendance FIRST to satisfy the database rules
        Attendance.query.filter(Attendance.session_id.in_(old_ids)).delete(synchronize_session=False)
        # NOW delete the sessions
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

# @click.command(name='rebuild-august')
# @with_appcontext
# def rebuild_august():
#     """Wipes old data, restores July, and builds blank August timetable."""
#     print("1. Wiping old theory sessions...")
#     old_sessions = LectureSession.query.filter_by(session_type='theory').all()
#     if old_sessions:
#         old_ids = [s.id for s in old_sessions]
#         Attendance.query.filter(Attendance.session_id.in_(old_ids)).delete(synchronize_session=False)
#         LectureSession.query.filter(LectureSession.id.in_(old_ids)).delete(synchronize_session=False)
#         db.session.commit()

#     subjects = Subject.query.filter_by(branch='EXTC', year=3, subject_type='theory').all()
#     subj_map = {s.name.upper().replace(' ', '').replace('&', ''): s for s in subjects}
#     teacher = User.query.filter_by(role='teacher').first()
#     t_id = teacher.id if teacher else 1

#     print("2. Restoring Official July Data...")
#     july_conducted = {'DTSP': 15, 'DBMS': 10, 'DVLSI': 10, 'NTCS': 11, 'CCN': 12}
#     session_lists = {'DTSP': [], 'DBMS': [], 'DVLSI': [], 'NTCS': [], 'CCN': []}

#     offset = 0
#     for key, total in july_conducted.items():
#         actual_subj = subj_map.get(key)
#         if not actual_subj: continue
#         for _ in range(total):
#             new_session = LectureSession(
#                 subject_id=actual_subj.id, teacher_id=t_id,
#                 date=datetime(2026, 7, 6).date() + timedelta(days=offset % 25),
#                 session_type='theory'
#             )
#             db.session.add(new_session)
#             session_lists[key].append(new_session)
#             offset += 1
#     db.session.commit()

#     july_roster = {
#         1: [7,4,4,5,6], 2: [7,7,6,6,5], 3: [11,9,8,8,10], 4: [7,8,5,7,10], 5: [7,10,4,7,5],
#         6: [13,10,8,9,12], 7: [14,10,8,10,11], 8: [12,6,5,7,10], 9: [13,6,7,7,11], 10: [10,8,6,6,10],
#         11: [10,6,6,8,8], 12: [13,9,10,10,12], 13: [14,10,9,9,10], 14: [5,4,4,5,8], 15: [15,10,10,11,11],
#         16: [5,4,4,4,8], 17: [10,7,6,8,7], 18: [4,3,4,5,9], 19: [14,10,9,10,11], 20: [7,4,4,4,4],
#         21: [11,9,8,11,11], 22: [10,6,5,6,7], 23: [13,8,8,8,9], 24: [10,7,6,8,9], 25: [1,1,0,0,2],
#         26: [12,9,8,7,9], 27: [9,4,7,6,10], 28: [14,7,9,6,11], 29: [11,7,6,6,10], 30: [12,7,8,9,8],
#         31: [4,3,2,0,1], 32: [11,6,6,5,7], 33: [14,9,8,8,11], 34: [12,9,8,8,11], 35: [7,3,4,5,10],
#         36: [10,7,6,9,8], 37: [8,7,6,10,8], 38: [9,4,5,7,7], 39: [6,2,4,2,4], 40: [8,5,3,6,5],
#         41: [14,9,9,6,12], 42: [11,8,8,10,9], 43: [10,4,6,6,12], 44: [9,7,5,7,7], 45: [12,8,8,8,9],
#         46: [11,7,7,10,9], 47: [8,7,4,8,8], 48: [15,10,10,11,12], 49: [13,10,9,10,11], 50: [9,7,6,8,9],
#         51: [15,10,10,11,12], 52: [13,10,9,10,11], 53: [4,2,2,3,2], 54: [12,8,7,9,9], 55: [12,6,7,8,9],
#         56: [7,6,6,6,9], 57: [8,7,7,6,7], 58: [6,10,3,2,7], 59: [7,10,5,4,7], 60: [11,8,7,10,8],
#         61: [13,10,10,11,12], 62: [14,7,9,6,11], 63: [9,6,5,6,7], 64: [11,8,6,6,6], 65: [8,8,7,5,11],
#         66: [15,9,10,8,12], 67: [6,3,5,5,7], 68: [9,6,6,8,11], 69: [14,10,9,10,11], 70: [12,8,6,9,9],
#         71: [7,10,5,3,7], 72: [5,1,4,5,6], 73: [5,2,2,2,3]
#     }

#     students = User.query.filter(User.role.in_(['student', 'student_admin'])).all()
#     for student in students:
#         match = re.search(r'\d+', str(student.roll_no))
#         if not match: continue
#         r = int(match.group())
#         if r in july_roster:
#             for idx, key in enumerate(['DTSP', 'DBMS', 'DVLSI', 'NTCS', 'CCN']):
#                 if key in session_lists:
#                     for s_idx, session_obj in enumerate(session_lists[key]):
#                         is_present = (s_idx < july_roster[r][idx])
#                         db.session.add(Attendance(session_id=session_obj.id, student_id=student.id, is_present=is_present))
#     db.session.commit()

#     print("3. Generating Blank August Timetable...")
#     timetable = {
#         0: ['NTCS', 'CCN', 'DBMS', 'DVLSI'],
#         1: ['NTCS', 'DTSP', 'CCN', 'DVLSI'],
#         2: ['DVLSI', 'DBMS', 'DTSP'],
#         3: ['NTCS'],
#         4: ['DBMS', 'DTSP', 'CCN']
#     }

#     start_aug = datetime(2026, 8, 3).date()
#     for week in range(4):
#         for day in range(5):
#             current_date = start_aug + timedelta(weeks=week, days=day)
#             for subj_key in timetable[day]:
#                 actual_subj = subj_map.get(subj_key)
#                 if actual_subj:
#                     new_session = LectureSession(
#                         subject_id=actual_subj.id, teacher_id=t_id,
#                         date=current_date, session_type='theory'
#                     )
#                     db.session.add(new_session)

#     # Reset all cached summaries so the background job starts fresh
#     AttendanceSummary.query.delete()
#     db.session.commit()

#     print("✅ Done! July restored and blank August timetable built.")
#     print("👉 Now run: flask calculate-attendance")

@click.command(name='extend-timetable-safely')
@with_appcontext
def extend_timetable_safely():
    """Safely updates August holidays and adds Sept-Oct without deleting student data."""
    print("1. Updating August holidays (Aug 26, Aug 28)...")
    holidays = [datetime(2026, 8, 26).date(), datetime(2026, 8, 28).date()]
    
    # Mark existing sessions on those dates as holidays and clear any accidental attendance
    holiday_sessions = LectureSession.query.filter(LectureSession.date.in_(holidays)).all()
    for session in holiday_sessions:
        session.status = 'holiday'
        Attendance.query.filter_by(session_id=session.id).delete()
    
    db.session.commit()
    
    print("2. Generating missing sessions for Sept and Oct...")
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
                    # CRITICAL FIX: Check if session already exists so we don't wipe data!
                    exists = LectureSession.query.filter_by(
                        subject_id=actual_subj.id,
                        date=current_date,
                        session_type='theory'
                    ).first()
                    
                    if not exists:
                        new_session = LectureSession(
                            subject_id=actual_subj.id, teacher_id=t_id,
                            date=current_date, session_type='theory',
                            status=day_status
                        )
                        db.session.add(new_session)
    
    # Reset summary cache so the dashboard maths refresh correctly
    AttendanceSummary.query.delete()
    db.session.commit()
    print("✅ Timetable safely extended to October without data loss!")
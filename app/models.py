from app import db
from datetime import datetime
from itsdangerous import URLSafeTimedSerializer

class User(db.Model):
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120),  unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='student')  # student, student_admin, teacher, parent, admin
    
    # Profile Information
    full_name = db.Column(db.String(120), nullable=False)
    profile_pic = db.Column(db.String(500))
    bio = db.Column(db.Text)
    
    # NEW: Student/Parent specific fields
    roll_no = db.Column(db.String(50))  # e.g., "EXTC 29", "CS(A)02"
    branch = db.Column(db.String(50))   # e.g., "EXTC", "CS", "AIML"
    year = db.Column(db.Integer, index=True)
    semester = db.Column(db.String(20))

    erp_id = db.Column(db.String(50))
    college_email = db.Column(db.String(50))
    seat_no = db.Column(db.String(50))

    theme = db.Column(db.String(10), default='light')

    # NEW: Admin-approval workflow for Content Manager (student_admin) role
    # A user who picks "Student (Content Manager)" at registration is created as
    # a plain 'student' with this flag set True. Main admin reviews and approves,
    # which flips role -> 'student_admin' and clears this flag.
    requested_student_admin = db.Column(db.Boolean, default=False, index=True)

    # NEW: Parent specific - link to child (student)
    parent_of_student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    
    # Permissions - Selected students can upload notes and create events
    can_upload_notes = db.Column(db.Boolean, default=False)
    can_create_events = db.Column(db.Boolean, default=False)
    
    # Email Verification
    is_verified = db.Column(db.Boolean, default=False)
    verification_token = db.Column(db.String(500))
    verification_sent_at = db.Column(db.DateTime)
    
    # Password Reset
    reset_token = db.Column(db.String(500))
    reset_token_expires = db.Column(db.DateTime)
    
    # Account Status
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Relationships
    files_uploaded = db.relationship('SubjectFile', backref='author', lazy=True, foreign_keys='SubjectFile.uploaded_by')
    messages = db.relationship('Message', backref='author', lazy=True, foreign_keys='Message.author_id')
    groups = db.relationship('Group', secondary='group_members', backref='members', lazy=True)
    events_created = db.relationship('Event', backref='creator', lazy=True, foreign_keys='Event.created_by')
    notifications = db.relationship('Notification', backref='user', lazy=True)
    task = db.relationship('Task', backref='creator' , lazy=True , foreign_keys='Task.created_by')
    suggestions = db.relationship('Suggestion' , backref='author' , lazy=True)

    # For parents: link to their children
    children = db.relationship('User', backref=db.backref('parent', remote_side=[id]), foreign_keys=[parent_of_student_id])

    first_login = db.Column(db.Boolean, default=False)

    last_active_ping = db.Column(db.DateTime, nullable=True)
    total_time_online = db.Column(db.Integer, default=0) # Stored in exact seconds
    
    def format_online_time(self):
        """Helper to convert raw seconds into a readable '5h 23m' format"""
        if not self.total_time_online: return "0m"
        hours = self.total_time_online // 3600
        minutes = (self.total_time_online % 3600) // 60
        if hours > 0:
            return f"{hours}h {minutes}m"
        return f"{minutes}m"
    
    def generate_verification_token(self):
        """Generate email verification token (valid for 24 hours)"""
        serializer = URLSafeTimedSerializer(db.engine.url.database or 'secret-key')
        return serializer.dumps(self.email, salt='email-confirm-salt')
    
    def verify_email_token(self, token, max_age=86400):
        """Verify email token (24 hours = 86400 seconds)"""
        serializer = URLSafeTimedSerializer(db.engine.url.database or 'secret-key')
        try:
            email = serializer.loads(token, salt='email-confirm-salt', max_age=max_age)
            return email == self.email
        except:
            return False
    
    def generate_password_reset_token(self):
        """Generate password reset token (valid for 1 hour)"""
        serializer = URLSafeTimedSerializer(db.engine.url.database or 'secret-key')
        return serializer.dumps(self.email, salt='password-reset-salt')
    
    def verify_password_reset_token(self, token, max_age=3600):
        """Verify password reset token (1 hour = 3600 seconds)"""
        serializer = URLSafeTimedSerializer(db.engine.url.database or 'secret-key')
        try:
            email = serializer.loads(token, salt='password-reset-salt', max_age=max_age)
            return email == self.email
        except:
            return False

    def classroom_label(self):
        """Human-readable classroom name, e.g. 'CS Year 2'"""
        if self.branch and self.year:
            return f"{self.branch} Year {self.year}"
        return None

    def __repr__(self):
        return f'<User {self.username}>'
    
    def can_upload(self):
        """Check if user can upload notes"""
        if self.role in ['teacher', 'admin']:
            return True
        if self.role == 'student_admin' and self.can_upload_notes:
            return True
        return False
    
    def can_create_event(self):
        """Check if user can create events"""
        if self.role in ['teacher', 'admin']:
            return True
        if self.role == 'student_admin' and self.can_create_events:
            return True
        return False
    
    def __repr__(self):
        return f'<User {self.username}>'

# Association table for Group-User many-to-many relationship
group_members = db.Table(
    'group_members',
    db.Column('group_id', db.Integer, db.ForeignKey('group.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
)

class Group(db.Model):
    """Group Model - Represents class groups, parent groups, mentor groups"""
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    group_type = db.Column(db.String(20))  # class, parents, mentors, teachers
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('Message', backref='group', lazy=True, cascade='all, delete-orphan')
    notes = db.relationship('SubjectFile', backref='group', lazy=True)
    branch = db.Column(db.String(50), nullable=True) 
    year = db.Column(db.Integer, index=True, nullable=True)
    member_statuses = db.relationship('GroupMemberStatus', backref='group', lazy=True, cascade='all, delete-orphan')


class GroupMemberStatus(db.Model):
    """Tracks the last time each member read a group — used for unread counts."""
    __tablename__ = 'group_member_status'
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), primary_key=True)
    last_read_at = db.Column(db.DateTime, default=datetime.utcnow)
 
    def __repr__(self):
        return f'<Group {self.name}>'


class Message(db.Model):
    """Message Model - Represents chat messages in groups"""
    
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=True)  # Changed to nullable=True so users can send JUST an image!
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    edited_at = db.Column(db.DateTime)
    branch = db.Column(db.String(50), nullable=True) 
    
    # NEW: Chat Attachments (WhatsApp-style media)
    file_url = db.Column(db.String(500), nullable=True)    # The Cloudflare R2 public link
    file_name = db.Column(db.String(255), nullable=True)   # Original file name
    file_type = db.Column(db.String(50), nullable=True)    # 'image', 'document', 'audio', etc.
    file_size = db.Column(db.Integer, nullable=True)       # Size in bytes

    reactions = db.relationship('MessageReaction', backref='message', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Message from {self.author.username}>'


class MessageReaction(db.Model):
    """Tracks emoji reactions on chat messages"""
    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(db.Integer, db.ForeignKey('message.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    emoji = db.Column(db.String(10), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # A user can only leave one reaction per message
    __table_args__ = (db.UniqueConstraint('message_id', 'user_id', name='unique_user_message_reaction'),)


class Event(db.Model):
    """Event Model - Represents calendar events (exams, assignments, holidays)"""
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    date = db.Column(db.DateTime, nullable=False)
    category = db.Column(db.String(50))  # exam, assignment, holiday, meeting, other
    importance = db.Column(db.String(20), default='normal')  # low, normal, high
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    branch = db.Column(db.String(50), nullable=True) 
    year = db.Column(db.Integer, index=True, nullable=True)
    
    def __repr__(self):
        return f'<Event {self.title}>'


class Notification(db.Model):
    """Notification Model - Represents system notifications"""
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    type = db.Column(db.String(50))  # message, event, note, update
    title = db.Column(db.String(200))
    message = db.Column(db.Text)
    link = db.Column(db.String(300))
    read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    branch = db.Column(db.String(50), nullable=True) 
    
    def __repr__(self):
        return f'<Notification for {self.user.username}>'

# ── NOTES: SUBJECT → MODULE/EXPERIMENT → FILES ──────────────────────────────

class Subject(db.Model):
    """A subject tile on the Notes page. Theory or Practical."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)       # "DBMS", "DVLSI"
    subject_type = db.Column(db.String(20), nullable=False) # 'theory' or 'practical'
    branch = db.Column(db.String(50), index=True, nullable=True)  # NULL = all branches
    year = db.Column(db.Integer, index=True, nullable=True)        # NULL = all years
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    units = db.relationship('SubjectUnit', backref='subject', lazy=True,
                             order_by='SubjectUnit.number', cascade='all, delete-orphan')
    creator = db.relationship('User', foreign_keys=[created_by])

# --- NEW SYLLABUS DATA COLUMNS ---
    course_code = db.Column(db.String(50)) 
    marking_scheme = db.Column(db.String(200)) # e.g., "MSE: 20 | CIE: 20 | ESE: 60"
    course_outcomes = db.Column(db.Text) # Stored as a JSON string or bulleted text
    
    # units = db.relationship('SubjectUnit', backref='subject', lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f'<Subject {self.name} ({self.subject_type})>'


class SubjectUnit(db.Model):
    """
    For Theory subjects  → a Module   (number 1-6, optional name)
    For Practical subjects → an Experiment (number 1-12+, optional name)
    """
    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)
    number = db.Column(db.Integer, nullable=False)    # Module 1 / Exp 1
    name = db.Column(db.String(200))                  # Optional: "Relational Algebra"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    files = db.relationship('SubjectFile', backref='unit', lazy=True,
                             cascade='all, delete-orphan')

    def unit_label(self, subject_type):
        label = 'Module' if subject_type == 'theory' else 'Exp'
        suffix = f' — {self.name}' if self.name else ''
        return f'{label} {self.number}{suffix}'


class SubjectFile(db.Model):
    """
    A file inside a Module or Experiment.
    category:
      theory  → 'note' (lecture notes, assignments, images)
      practical → 'lab_writeup', 'output', 'other'
    """
    id = db.Column(db.Integer, primary_key=True)
    unit_id = db.Column(db.Integer, db.ForeignKey('subject_unit.id'), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)     # stored filename on disk
    original_name = db.Column(db.String(255))                  # user's original filename
    file_url = db.Column(db.String(500))
    file_type = db.Column(db.String(10))                       # pdf, jpg, png, docx...
    file_size = db.Column(db.Integer)
    category = db.Column(db.String(20), default='note')        # note / lab_writeup / output / other
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    downloads = db.Column(db.Integer, default=0)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=True)
    branch = db.Column(db.String(50), index=True, nullable=True) 
    year = db.Column(db.Integer, nullable=True)
    is_text = db.Column(db.Boolean, default=False)
    text_content = db.Column(db.Text, nullable=True)
    def is_previewable(self):
        return self.file_type in ['pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp']

    def __repr__(self):
        return f'<SubjectFile {self.original_name}>'


class Task(db.Model):
    """
    Lightweight inline tasks written directly on a calendar day.
    task_type:
      'class'    → created by student_admin, visible to whole classroom
      'personal' → created by any student, visible ONLY to them
    """
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    date = db.Column(db.Date, nullable=False, index=True)
    task_type = db.Column(db.String(20), default='personal')  # 'class' or 'personal'
    is_completed = db.Column(db.Boolean, default=False)
    branch = db.Column(db.String(50), nullable=True)          # set for class tasks
    year = db.Column(db.Integer, nullable=True)               # set for class tasks
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── SUGGESTIONS / BUG REPORTS ────────────────────────────────────────────────

class Suggestion(db.Model):
    """User-submitted suggestions for new features or bug reports sent to admin."""
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False)     # 'suggestion' or 'bug'
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, acknowledged, resolved
    admin_reply = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PushSubscription(db.Model):
    __tablename__ = 'push_subscription'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    
    # The URL to Google/Apple's specific push server for this device
    endpoint = db.Column(db.String(500), nullable=False, unique=True)
    
    # Encryption keys unique to this specific device
    p256dh = db.Column(db.String(200), nullable=False)
    auth = db.Column(db.String(200), nullable=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationship to easily access a user's devices (e.g., user.push_subscriptions)
    user = db.relationship('User', backref=db.backref('push_subscriptions', lazy=True, cascade='all, delete-orphan'))


class LectureSession(db.Model):
    """
    Represents a single instance of a class being taught.
    This makes it incredibly easy to count the "Total Conducted" denominator.
    """
    __tablename__ = 'lecture_session'
    
    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=True) 
    
    session_type = db.Column(db.String(20), default='theory') # 'theory' or 'practical'
    batch = db.Column(db.String(10), nullable=True)           # e.g., 'A1', 'A2' for practicals
    is_extra_lecture = db.Column(db.Boolean, default=False)   # True for those weekend slots

    status = db.Column(db.String(20), default='scheduled') # scheduled, completed, cancelled, holiday
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Link to the actual student attendance records for this specific session
    attendances = db.relationship('Attendance', backref='session', lazy=True, cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Session {self.date} - Subject {self.subject_id}>'


class Attendance(db.Model):
    """
    Tracks if a specific student was present for a specific LectureSession.
    """
    __tablename__ = 'attendance'
    
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('lecture_session.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    is_present = db.Column(db.Boolean, default=False)
    
    # Optional: Track if they were late or excused
    remarks = db.Column(db.String(100), nullable=True)

    # Ensure a student can't be marked present/absent twice for the same exact session
    __table_args__ = (db.UniqueConstraint('session_id', 'student_id', name='unique_student_session'),)


class Holiday(db.Model):
    """
    Allows teachers/admins to block out dates (like the Ganpati vacation).
    If a date is marked here, the system knows not to expect any timetable lectures.
    """
    __tablename__ = 'holiday'
    
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, index=True)
    description = db.Column(db.String(200), nullable=False) # e.g., "Ganpati Vacation"
    
    # Null means it's a global college holiday. 
    # If branch/year are set, it only applies to that specific class.
    branch = db.Column(db.String(50), nullable=True)
    year = db.Column(db.Integer, nullable=True)

    def __repr__(self):
        return f'<Holiday {self.date}: {self.description}>'

class AttendanceSummary(db.Model):
    """Stores the daily compiled attendance tallies for instant dashboard loading."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, unique=True)
    
    theory_attended = db.Column(db.Integer, default=0)
    theory_conducted = db.Column(db.Integer, default=0)
    theory_percentage = db.Column(db.Float, default=0.0)
    
    practical_attended = db.Column(db.Integer, default=0)
    practical_conducted = db.Column(db.Integer, default=0)
    practical_percentage = db.Column(db.Float, default=0.0)
    
    last_updated = db.Column(db.DateTime, default=datetime.utcnow)
    
    student = db.relationship('User', backref=db.backref('attendance_summary', uselist=False))
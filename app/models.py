"""
Updated User Model - Add branch and roll_no for students/parents
"""

from app import db
from datetime import datetime
from itsdangerous import URLSafeTimedSerializer

class User(db.Model):
    """User Model - Enhanced for role-specific fields"""
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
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
    semester = db.Column(db.string(10))

    erp_id = db.Column(db.String(50))
    college_email = db.Column(db.String(50))
    seat_no = db.Column(db.String(50))

    theme = db.Column(db.string(10), default='light')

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
    notes = db.relationship('Note', backref='author', lazy=True, foreign_keys='Note.author_id')
    messages = db.relationship('Message', backref='author', lazy=True, foreign_keys='Message.author_id')
    groups = db.relationship('Group', secondary='group_members', backref='members', lazy=True)
    events_created = db.relationship('Event', backref='creator', lazy=True, foreign_keys='Event.created_by')
    notifications = db.relationship('Notification', backref='user', lazy=True)
    task = db.relationship('Notification', backref='creator' , lazy=True , foreign_keys='Task.created_by')
    suggestions = db.relationship('Suggestion' , backref='author' , lazy=True)

    # For parents: link to their children
    children = db.relationship('User', backref=db.backref('parent', remote_side=[id]), foreign_keys=[parent_of_student_id])
    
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


class Note(db.Model):
    """Note Model - Represents study notes and lab manuals"""
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=False, index=True)
    semester = db.Column(db.String(20), nullable=False)
    file_url = db.Column(db.String(500), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)  # Unique filename on disk
    file_type = db.Column(db.String(10))  # pdf, doc, docx, txt, ppt, pptx, xls, xlsx
    file_size = db.Column(db.Integer)  # Size in bytes
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    description = db.Column(db.Text)
    visibility = db.Column(db.String(20), default='class')  # class, group, private
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=True)
    downloads = db.Column(db.Integer, default=0)
    branch = db.Column(db.String(50), nullable=True) # Nullable=True allows global notes
    is_approved = db.Column(db.Boolean, default=False, nullable=False)
    year = db.Column(db.Integer, index=True, nullable=True)
    
    def __repr__(self):
        return f'<Note {self.title}>'


class Group(db.Model):
    """Group Model - Represents class groups, parent groups, mentor groups"""
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    group_type = db.Column(db.String(20))  # class, parents, mentors, teachers
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('Message', backref='group', lazy=True, cascade='all, delete-orphan')
    notes = db.relationship('Note', backref='group', lazy=True)
    branch = db.Column(db.String(50), nullable=True) 
    year = db.Column(db.Integer, index=True, nullable=True)
 
    def __repr__(self):
        return f'<Group {self.name}>'


class Message(db.Model):
    """Message Model - Represents chat messages in groups"""
    
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    edited_at = db.Column(db.DateTime)
    branch = db.Column(db.String(50), nullable=True) 
    
    def __repr__(self):
        return f'<Message from {self.author.username}>'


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

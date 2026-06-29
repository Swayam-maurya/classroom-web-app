"""
Notes Routes - SIMPLE FIX for can_upload function
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, send_from_directory, jsonify
from app import db
from app.models import Note, User
from app.utils.files import allowed_file, get_file_type, format_file_size, save_upload_file, delete_upload_file, MAX_FILE_SIZE
import os

notes_bp = Blueprint('notes', __name__, url_prefix='/notes')

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'notes')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

SUBJECTS = [
    'Mathematics', 'AIDS', 'Microcontroller', 'DSA', 'ADC' , 'OE' ,'BCS' , 'DBMS' , 'Mini Project'
]

SEMESTERS = [ 'Sem 1', 'Sem 2', 'Sem 3', 'Sem 4', 'Sem 5', 'Sem 6', 'Sem 7', 'Sem 8']

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']

YEARS = [1, 2, 3, 4]


# ✅ FIXED: Simple role check instead of user.can_upload()
def can_upload():
    """Check if user can upload notes (teacher or student_admin)"""
    if not session.get('user_id'):
        return False
    user_role = session.get('role')
    return user_role in ['teacher', 'admin' 'student_admin']


def can_delete(note):
    """Only the author or admin can delete a note."""
    user_id = session.get('user_id')
    user_role = session.get('role')
    return user_id == note.author_id or user_role == 'admin'

def get_current_user():
    user_id = session.get('user_id')
    return User.query.get(user_id) if user_id else None

def classroom_filter(query, user):
    """Filter a Note query to user's (branch, year) classroom + any broader/global notes."""
    return query.filter(
        (Note.branch == user.branch) | (Note.branch.is_(None))
    ).filter(
        (Note.year == user.year) | (Note.year.is_(None))
    )

# ── LIST NOTES ─────────────────────────────────────────────────────────────
@notes_bp.route('/')
def list_notes():
    """Display notes scoped to the user's branch (+ global notes)."""

    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))

    user = get_current_user()
    subject = request.args.get('subject', '').strip()
    semester = request.args.get('semester', '').strip()
    search = request.args.get('search', '').strip()
    branch_filter = request.args.get('branch', '').strip()  # admin-only filter
    year_filter = request.args.get('year', '').strip()
    
    query = Note.query
    
    if user.role == 'admin':
        # Admin sees everything; optional branch filter via dropdown
        if branch_filter:
            query = query.filter_by(branch=branch_filter)
        if year_filter:
            query = query.filter_by(year=int(year_filter))
    else:
        query = classroom_filter(query, user)
        # Everyone else: only their branch + global (branch IS NULL) notes
        query = query.filter(
            (Note.branch == user.branch) | (Note.branch.is_(None))
        )


    if subject:
        query = query.filter_by(subject=subject)
    if semester:
        query = query.filter_by(semester=semester)
    if search:
        query = query.filter(Note.title.ilike(f'%{search}%') | Note.description.ilike(f'%{search}%'))
    
    notes = query.order_by(Note.uploaded_at.desc()).all()
    
    for note in notes:
        note.file_size_formatted = format_file_size(note.file_size if hasattr(note, 'file_size') else 0)
    
    return render_template(
        'notes/list.html',
        notes=notes,
        subjects=SUBJECTS,
        semesters=SEMESTERS,
        branches=BRANCHES,
        years=YEARS,
        selected_subject=subject,
        selected_semester=semester,
        selected_branch=branch_filter,
        selected_year=year_filter,
        search_query=search,
        can_upload=can_upload(),  # ✅ FIXED
        is_admin=(user.role == 'admin')
    )


# ── UPLOAD NOTE ────────────────────────────────────────────────────────────
@notes_bp.route('/upload', methods=['GET', 'POST'])
def upload_note():
    """Upload a new note/lab manual."""
    
    # ✅ FIXED: Check can_upload() function
    if not can_upload():
        flash('❌ You do not have permission to upload notes. Only teachers and content managers can upload.', 'error')
        return redirect(url_for('notes.list_notes'))
    
    user = get_current_user()

    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected.', 'error')
            return redirect(url_for('notes.upload_note'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected.', 'error')
            return redirect(url_for('notes.upload_note'))

        title = request.form.get('title', '').strip()
        subject = request.form.get('subject', '').strip()
        semester = request.form.get('semester', '').strip()
        description = request.form.get('description', '').strip()

        # Admin can pick a target branch (or leave blank = global for all branches)
        # Teacher/student_admin: always their own branch
        if user.role == 'admin':
            target_branch = request.form.get('branch', '').strip() or None
            year_raw = request.form.get('year', '').strip()
            target_year = int(year_raw) if year_raw else None
        else:
            target_branch = user.branch
            target_year = user.year
        
        if not title:
            flash('Please enter a title.', 'error')
            return redirect(url_for('notes.upload_note'))
        if not subject:
            flash('Please select a subject.', 'error')
            return redirect(url_for('notes.upload_note'))
        if not semester:
            flash('Please select a semester.', 'error')
            return redirect(url_for('notes.upload_note'))
        
        if not allowed_file(file.filename):
            flash('File type not allowed. Accepted: PDF, DOC, DOCX, PPT, PPTX, TXT, XLS, XLSX', 'error')
            return redirect(url_for('notes.upload_note'))
        
        if file.content_length and file.content_length > MAX_FILE_SIZE:
            flash(f'File too large. Maximum size: 50 MB', 'error')
            return redirect(url_for('notes.upload_note'))
        
        try:
            filename, file_size = save_upload_file(file, UPLOAD_FOLDER)
            file_type = get_file_type(file.filename)
            
            note = Note(
                title=title,
                subject=subject,
                semester=semester,
                description=description,
                file_url=f'/uploads/notes/{filename}',
                file_name=filename,
                file_type=file_type,
                file_size=file_size,
                author_id=session.get('user_id'),
                branch=target_branch,
                year=target_year
            )
            
            db.session.add(note)
            db.session.commit()
            
            scope_msg = f'for {target_branch}' if target_branch else 'for ALL branches'
            flash(f'✅ "{title}" uploaded successfully!', 'success')
            return redirect(url_for('notes.list_notes'))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Upload failed: {str(e)}', 'error')
            return redirect(url_for('notes.upload_note'))
    
    return render_template('notes/upload.html', subjects=SUBJECTS, semesters=SEMESTERS, branches=BRANCHES, years=YEARS, is_admin=(user.role == 'admin'),user_branch=user.branch, user_year=user.year )


# ── DOWNLOAD NOTE ──────────────────────────────────────────────────────────
@notes_bp.route('/download/<int:note_id>')
def download_note(note_id):
    """Download a note file."""
    
    note = Note.query.get_or_404(note_id)
    
    note.downloads = (note.downloads or 0) + 1
    db.session.commit()
    
    try:
        return send_from_directory(
            UPLOAD_FOLDER,
            note.file_name,
            as_attachment=True,
            download_name=note.title.replace(' ', '_') + '.' + note.file_type
        )
    except Exception as e:
        flash(f'Download failed: {str(e)}', 'error')
        return redirect(url_for('notes.list_notes'))


# ── DELETE NOTE ────────────────────────────────────────────────────────────
@notes_bp.route('/delete/<int:note_id>', methods=['POST'])
def delete_note(note_id):
    """Delete a note (author or admin only)."""
    
    note = Note.query.get_or_404(note_id)
    
    if not can_delete(note):
        flash('You do not have permission to delete this note.', 'error')
        return redirect(url_for('notes.list_notes'))
    
    try:
        delete_upload_file(note.file_name, UPLOAD_FOLDER)
        db.session.delete(note)
        db.session.commit()
        
        flash('✅ Note deleted successfully.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Delete failed: {str(e)}', 'error')
    
    return redirect(url_for('notes.list_notes'))


# ── VIEW NOTE DETAILS ──────────────────────────────────────────────────────
@notes_bp.route('/<int:note_id>')
def view_note(note_id):
    """View details of a single note."""
    
    note = Note.query.get_or_404(note_id)
    
    return render_template(
        'notes/detail.html',
        note=note,
        can_delete=can_delete(note)
    )


# ── API: Search notes ──────────────────────────────────────────────────────
@notes_bp.route('/api/search')
def api_search():
    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify([])

    user = get_current_user()
    results_query = Note.query.filter(Note.title.ilike(f'%{query}%'))

    if user and user.role != 'student_admin':
        results_query = results_query.filter(
            (Note.branch == user.branch) | (Note.branch.is_(None))
        )

    results = results_query.limit(10).all()

    return jsonify([{
        'id': n.id,
        'title': n.title,
        'subject': n.subject,
        'author': n.author.username,
        'type': n.file_type
    } for n in results])
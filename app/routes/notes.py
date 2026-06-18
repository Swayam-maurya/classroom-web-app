"""
Notes & Lab Manuals Routes - UPDATED for Selected Student Permissions
Upload, list, download, delete study materials organized by subject
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, send_from_directory, jsonify
from werkzeug.security import check_password_hash
from app import db
from app.models import Note, User
from app.utils.files import allowed_file, get_file_type, format_file_size, save_upload_file, delete_upload_file, MAX_FILE_SIZE
import os

notes_bp = Blueprint('notes', __name__, url_prefix='/notes')

# ── Configuration ──────────────────────────────────────────────────────────
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'notes')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

SUBJECTS = [
    'Mathematics', 'AIDS', 'Microcontroller', 'DSA', 'ADC' , 'OE' ,'BCS' , 'DBMS' , 'Mini Project'
]

SEMESTERS = [ 'Sem 1', 'Sem 2', 'Sem 3', 'Sem 4',]


# ── Helper: Check if user can upload (UPDATED) ─────────────────────────────
def can_upload():
    """Check if user can upload notes (teacher, admin, or selected student)"""
    if not session.get('user_id'):
        return False
    user = User.query.get(session.get('user_id'))
    return user.can_upload() if user else False


def can_delete(note):
    """Only the author or admin can delete a note."""
    user_id = session.get('user_id')
    user_role = session.get('role')
    return user_id == note.author_id or user_role == 'admin'


# ── LIST NOTES ─────────────────────────────────────────────────────────────
@notes_bp.route('/')
def list_notes():
    """Display all notes with subject/semester filters."""
    
    # Get filter parameters
    subject = request.args.get('subject', '').strip()
    semester = request.args.get('semester', '').strip()
    search = request.args.get('search', '').strip()
    
    # Build query
    query = Note.query
    
    if subject:
        query = query.filter_by(subject=subject)
    if semester:
        query = query.filter_by(semester=semester)
    if search:
        query = query.filter(Note.title.ilike(f'%{search}%') | Note.description.ilike(f'%{search}%'))
    
    # Order by newest first
    notes = query.order_by(Note.uploaded_at.desc()).all()
    
    # Format file sizes
    for note in notes:
        note.file_size_formatted = format_file_size(note.file_size if hasattr(note, 'file_size') else 0)
    
    return render_template(
        'notes/list.html',
        notes=notes,
        subjects=SUBJECTS,
        semesters=SEMESTERS,
        selected_subject=subject,
        selected_semester=semester,
        search_query=search,
        can_upload=can_upload()
    )


# ── UPLOAD NOTE (UPDATED) ──────────────────────────────────────────────────
@notes_bp.route('/upload', methods=['GET', 'POST'])
def upload_note():
    """Upload a new note/lab manual."""
    
    # Check permission (UPDATED)
    if not can_upload():
        flash('You do not have permission to upload notes. Contact your teacher.', 'error')
        return redirect(url_for('notes.list_notes'))
    
    if request.method == 'POST':
        # Validation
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
        
        # Validate inputs
        if not title:
            flash('Please enter a title.', 'error')
            return redirect(url_for('notes.upload_note'))
        if not subject:
            flash('Please select a subject.', 'error')
            return redirect(url_for('notes.upload_note'))
        if not semester:
            flash('Please select a semester.', 'error')
            return redirect(url_for('notes.upload_note'))
        
        # Validate file
        if not allowed_file(file.filename):
            flash('File type not allowed. Accepted: PDF, DOC, DOCX, PPT, PPTX, TXT, XLS, XLSX', 'error')
            return redirect(url_for('notes.upload_note'))
        
        if file.content_length and file.content_length > MAX_FILE_SIZE:
            flash(f'File too large. Maximum size: 50 MB', 'error')
            return redirect(url_for('notes.upload_note'))
        
        try:
            # Save file
            filename, file_size = save_upload_file(file, UPLOAD_FOLDER)
            file_type = get_file_type(file.filename)
            
            # Create database entry
            note = Note(
                title=title,
                subject=subject,
                semester=semester,
                description=description,
                file_url=f'/uploads/notes/{filename}',
                file_name=filename,
                file_type=file_type,
                file_size=file_size,
                author_id=session.get('user_id')
            )
            
            db.session.add(note)
            db.session.commit()
            
            flash(f'✓ "{title}" uploaded successfully!', 'success')
            return redirect(url_for('notes.list_notes'))
        
        except Exception as e:
            db.session.rollback()
            flash(f'Upload failed: {str(e)}', 'error')
            return redirect(url_for('notes.upload_note'))
    
    return render_template('notes/upload.html', subjects=SUBJECTS, semesters=SEMESTERS)


# ── DOWNLOAD NOTE ──────────────────────────────────────────────────────────
@notes_bp.route('/download/<int:note_id>')
def download_note(note_id):
    """Download a note file."""
    
    note = Note.query.get_or_404(note_id)
    
    # Update download count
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
        # Delete file from disk
        delete_upload_file(note.file_name, UPLOAD_FOLDER)
        
        # Delete from database
        db.session.delete(note)
        db.session.commit()
        
        flash('Note deleted successfully.', 'success')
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
    """Search notes and return JSON results."""
    
    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify([])
    
    results = Note.query.filter(
        Note.title.ilike(f'%{query}%')
    ).limit(10).all()
    
    return jsonify([{
        'id': n.id,
        'title': n.title,
        'subject': n.subject,
        'author': n.author.username,
        'type': n.file_type
    } for n in results])
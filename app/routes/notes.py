"""
Notes v4 - Subject-based routes
Notes → Subject Tiles → Theory: Modules → Files | Practical: Experiments → Files
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory, abort
from app import db
from app.models import Subject, SubjectUnit, SubjectFile, User, LectureSession 
from app.utils.files import allowed_file, get_file_type, format_file_size, save_upload_file, delete_upload_file, MAX_FILE_SIZE, get_file_public_url, get_file_download_url
import os
from io import BytesIO
from PIL import Image, ImageOps
from fpdf import FPDF
from app.utils.push import notify_classroom

notes_bp = Blueprint('notes', __name__, url_prefix='/notes')

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'notes')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_PREVIEW = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'docx', 'doc', 'wav', 'pkt'}

BRANCHES = ['EXTC', 'CS', 'AIML', 'IoT', 'MECH', 'ELEC', 'DS']

def get_user():
    uid = session.get('user_id')
    return User.query.get(uid) if uid else None


def can_manage():
    """Who can create subjects, modules, upload files."""
    return session.get('role') in ['teacher', 'admin', 'student_admin']


def classroom_subject_filter(query, user):
    """Filter subjects to user's classroom + global ones."""
    return query.filter(
        (Subject.branch == user.branch) | (Subject.branch.is_(None))
    ).filter(
        (Subject.year == user.year) | (Subject.year.is_(None))
    )


# ── SUBJECT TILES (home of notes) ──────────────────────────────────────────
@notes_bp.route('/')
def list_notes():
    if not session.get('user_id'):
        flash('Please log in first.', 'error')
        return redirect(url_for('auth.login'))

    user = get_user()
    tab = request.args.get('tab', 'theory')  # 'theory' or 'practical'

    base = Subject.query.filter_by(subject_type=tab)
    if user.role != 'admin':
        base = classroom_subject_filter(base, user)

    subjects = base.order_by(Subject.name).all()

    return render_template('notes/subjects_list.html',
        subjects=subjects, tab=tab,
        can_manage=can_manage(), user=user)


# ── THEORY SUBJECT DETAIL (Modules) ────────────────────────────────────────
@notes_bp.route('/theory/<int:subject_id>')
def theory_detail(subject_id):
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    subject = Subject.query.get_or_404(subject_id)
    if subject.subject_type != 'theory':
        return redirect(url_for('notes.practical_detail', subject_id=subject_id))

    # Ensure 6 modules exist for this subject
    existing_numbers = {u.number for u in subject.units}
    for n in range(1, 7):
        if n not in existing_numbers:
            db.session.add(SubjectUnit(subject_id=subject.id, number=n))
    db.session.commit()

    units = SubjectUnit.query.filter_by(subject_id=subject_id).order_by(SubjectUnit.number).all()

    return render_template('notes/theory_detail.html',
        subject=subject, units=units, can_manage=can_manage())


# ── PRACTICAL SUBJECT DETAIL (Experiments) ─────────────────────────────────
@notes_bp.route('/practical/<int:subject_id>')
def practical_detail(subject_id):
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    subject = Subject.query.get_or_404(subject_id)
    if subject.subject_type != 'practical':
        return redirect(url_for('notes.theory_detail', subject_id=subject_id))

    units = SubjectUnit.query.filter_by(subject_id=subject_id).order_by(SubjectUnit.number).all()

    return render_template('notes/practical_detail.html',
        subject=subject, units=units, can_manage=can_manage())


# ── ADD SUBJECT (admin / teacher / student_admin) ───────────────────────────
@notes_bp.route('/subject/add', methods=['GET', 'POST'])
def add_subject():
    if not can_manage():
        flash('Permission denied.', 'error')
        return redirect(url_for('notes.list_notes'))

    user = get_user()

    if request.method == 'POST':
        name = request.form.get('name', '').strip().upper()
        subject_type = request.form.get('subject_type', 'theory')

        if not name:
            flash('Subject name required.', 'error')
            return redirect(url_for('notes.add_subject'))

        # admin can target any branch/year; others default to their own
        if user.role == 'admin':
            branch = request.form.get('branch') or None
            year_raw = request.form.get('year', '')
            year = int(year_raw) if year_raw.isdigit() else None
        else:
            branch = user.branch
            year = user.year

        existing = Subject.query.filter_by(name=name, subject_type=subject_type,
                                           branch=branch, year=year).first()
        if existing:
            flash(f'Subject "{name}" already exists for this classroom.', 'warning')
            return redirect(url_for('notes.list_notes', tab=subject_type))

        subj = Subject(name=name, subject_type=subject_type,
                       branch=branch, year=year, created_by=user.id)
        db.session.add(subj)
        db.session.commit()

        # Auto-create 6 modules for theory subjects
        if subject_type == 'theory':
            for n in range(1, 7):
                db.session.add(SubjectUnit(subject_id=subj.id, number=n))
            db.session.commit()

        flash(f'✅ Subject "{name}" added!', 'success')
        return redirect(url_for('notes.list_notes', tab=subject_type))

    return render_template('notes/add_subject.html',
                           branches=['EXTC','CS','AIML','IoT','MECH','ELEC','DS'],
                           is_admin=(user.role == 'admin'),
                           user=user)


# ── ADD EXPERIMENT (practical only) ────────────────────────────────────────
@notes_bp.route('/practical/<int:subject_id>/add-exp', methods=['POST'])
def add_experiment(subject_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    subject = Subject.query.get_or_404(subject_id)

    # Find next experiment number
    last = SubjectUnit.query.filter_by(subject_id=subject_id).order_by(
        SubjectUnit.number.desc()).first()
    next_num = (last.number + 1) if last else 1
    exp_name = request.form.get('name', '').strip()

    unit = SubjectUnit(subject_id=subject_id, number=next_num, name=exp_name or None)
    db.session.add(unit)
    db.session.commit()

    return jsonify({'success': True, 'unit_id': unit.id, 'number': next_num})


# ── UPDATE MODULE/EXPERIMENT NAME ────────────────────────────────────────────
@notes_bp.route('/unit/<int:unit_id>/rename', methods=['POST'])
def rename_unit(unit_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    unit = SubjectUnit.query.get_or_404(unit_id)
    name = request.get_json().get('name', '').strip()
    unit.name = name or None
    db.session.commit()
    return jsonify({'success': True})

@notes_bp.route('/upload-note', methods=['GET'])
def upload_note():
    if not can_manage():
        flash('Permission denied.', 'error')
        return redirect(url_for('notes.list_notes'))
        
    return render_template('notes/upload_note.html')

# ── UPLOAD FILE(S) TO A MODULE/EXPERIMENT ──────────────────────────────────
@notes_bp.route('/unit/<int:unit_id>/upload', methods=['POST'])
def upload_file(unit_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    unit = SubjectUnit.query.get_or_404(unit_id)
    category = request.form.get('category', 'note')
    
    # Check if files were sent
    files = request.files.getlist('file')
    if not files or files[0].filename == '':
        return jsonify({'success': False, 'error': 'No file selected'}), 400

    try:
# --- SCENARIO A: Multiple Images uploaded at once ---
        if len(files) > 1:
            # Check if all files are images
            for f in files:
                if get_file_type(f.filename) not in ['jpg', 'jpeg', 'png', 'webp', 'doc', 'docx', 'pdf']:
                    return jsonify({'success': False, 'error': 'Multiple files can only be images (to stitch into a PDF)'}), 400
            
            # Stitch images into a single PDF (Defaults to standard A4 size)
            pdf = FPDF() 
            
            # Standard A4 paper dimensions in mm
            A4_W = 210.0
            A4_H = 297.0
            MARGIN = 10.0 # 10mm safe margin so Xerox printers don't cut off edges
            
            for f in files:
                f.seek(0) 
                img = Image.open(f)
                
                # CRITICAL FIX: Auto-rotate phone photos based on EXIF metadata
                img = ImageOps.exif_transpose(img)
                img = img.convert('RGB')
                
                width_px, height_px = img.size
                
                # Determine page orientation based on this specific image
                is_landscape = width_px > height_px
                orientation = 'L' if is_landscape else 'P'
                
                pdf.add_page(orientation=orientation)
                
                # Calculate available printable space
                page_w = (A4_H if is_landscape else A4_W) - (2 * MARGIN)
                page_h = (A4_W if is_landscape else A4_H) - (2 * MARGIN)
                
                # Calculate perfect scaling to fit the image on the A4 page without stretching
                scale = min(page_w / width_px, page_h / height_px)
                final_w = width_px * scale
                final_h = height_px * scale
                
                # Math to perfectly center the image on the paper
                x = MARGIN + (page_w - final_w) / 2
                y = MARGIN + (page_h - final_h) / 2
                
                # Save to virtual buffer (quality=85 reduces final PDF file size)
                temp_buffer = BytesIO()
                img.save(temp_buffer, format="JPEG", quality=85)
                temp_buffer.seek(0)
                
                pdf.image(temp_buffer, x=x, y=y, w=final_w, h=final_h)
            
            # Generate final PDF bytes
            final_pdf_bytes = bytes(pdf.output()) 
            
            # Mock a Werkzeug FileStorage object so save_upload_file can process it normally
            from werkzeug.datastructures import FileStorage
            pdf_io = BytesIO(final_pdf_bytes)
            
            # Create a nice filename based on the unit name
            base_name = unit.name.replace(' ', '_') if unit.name else f"Unit_{unit.number}"
            original_name = f"{base_name}_Notes.pdf"
            
            file_obj = FileStorage(stream=pdf_io, filename=original_name, content_type='application/pdf')
            stored_name, file_size = save_upload_file(file_obj)
            file_type = 'pdf'
            
        # --- SCENARIO B: Single file upload (normal behavior) ---
        else:
            file = files[0]
            if not allowed_file(file.filename):
                return jsonify({'success': False, 'error': 'File type not allowed'}), 400

            if file.content_length and file.content_length > MAX_FILE_SIZE:
                return jsonify({'success': False, 'error': 'File too large (max 50 MB)'}), 400
                
            original_name = file.filename
            stored_name, file_size = save_upload_file(file)
            file_type = get_file_type(original_name)
            
        public_url = get_file_public_url(stored_name)

        sf = SubjectFile(
            unit_id=unit_id,
            file_name=stored_name,
            original_name=original_name,
            file_url=public_url,
            file_type=file_type,
            file_size=file_size,
            category=category,
            uploaded_by=session.get('user_id'),
            author_id=session.get('user_id')
        )
        db.session.add(sf)
        db.session.commit()

        # --- NEW LOCK-SCREEN NOTIFICATION TRIGGER ---
        try:
            subject = unit.subject
            cat_label = category.replace('_', ' ').title()
            
            # Use relative URL for the push notification click
            target_url = f"/notes/{subject.subject_type}/{subject.id}"
            
            notify_classroom(
                branch=subject.branch,
                year=subject.year,
                title=f"New {cat_label} in {subject.name}",
                body=f"{original_name} was just uploaded to Module {unit.number}.",
                url=target_url,
                sender_id=session.get('user_id')
            )
        except Exception as e:
            print(f"Failed to send note push: {e}")
        # --------------------------------------------

        return jsonify({
            'success': True,
            'file_id': sf.id,
            'name': original_name,
            'type': file_type,
            'size': format_file_size(file_size),
            'previewable': sf.is_previewable()
        }), 201

    except Exception as e:
        import traceback
        traceback.print_exc()  # <--- THIS PRINTS THE REAL ERROR TO YOUR TERMINAL
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@notes_bp.route('/unit/<int:unit_id>/add-text', methods=['POST'])
def add_text_snippet(unit_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    unit = SubjectUnit.query.get_or_404(unit_id)
    data = request.get_json()
    
    category = data.get('category', 'note')
    title = data.get('title', '').strip()
    content = data.get('content', '').strip()

    if not content or not title:
        return jsonify({'success': False, 'error': 'Title and content are required'}), 400

    try:
        sf = SubjectFile(
            unit_id=unit_id,
            file_name=f"snippet_{session.get('user_id')}.txt", # Placeholder name
            original_name=title,
            file_type='txt',
            file_size=len(content.encode('utf-8')),
            category=category,
            uploaded_by=session.get('user_id'),
            author_id=session.get('user_id'),
            is_text=True,
            text_content=content
        )
        db.session.add(sf)
        db.session.commit()

        # --- LOCK-SCREEN NOTIFICATION TRIGGER ---
        try:
            from app.utils.push import notify_classroom
            subject = unit.subject
            cat_label = category.replace('_', ' ').lower()
            unit_type = 'exp' if subject.subject_type == 'practical' else 'module'
            
            notify_classroom(
                branch=subject.branch,
                year=subject.year,
                title=f"{subject.name} {unit_type} {unit.number} {cat_label} uploaded",
                body="Tap here to view the new material.",
                url=f"/notes/{subject.subject_type}/{subject.id}",
                sender_id=session.get('user_id')
            )
        except Exception as e:
            print(f"Failed to send snippet push: {e}")

        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# ── PREVIEW FILE IN BROWSER ─────────────────────────────────────────────────
@notes_bp.route('/file/<int:file_id>/view')
def view_file(file_id):
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    sf = SubjectFile.query.get_or_404(file_id)

    if sf.is_previewable():
        # THE FIX: We pass can_manage() here so the Annotate button shows for admins
        return render_template('notes/file_preview.html', sf=sf, can_manage=can_manage())
    else:
        return redirect(sf.file_url)

# ── IN-PLACE FILE OVERWRITE (FOR ANNOTATIONS & TEXT UPDATES) ───────────────
@notes_bp.route('/file/<int:file_id>/replace', methods=['POST'])
def replace_file(file_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403
        
    sf = SubjectFile.query.get_or_404(file_id)
    
    # Check if a file blob was sent from the client-side annotator
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'No file uploaded'}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No file selected'}), 400
        
    try:
        # 1. Safely remove old version from Cloudflare R2 storage
        try:
            delete_upload_file(sf.file_name)
        except Exception:
            pass 
            
        # 2. Save the newly annotated/modified file
        stored_name, file_size = save_upload_file(file)
        public_url = get_file_public_url(stored_name)
        
        # 3. Permanently update the existing database record 
        sf.file_name = stored_name
        sf.file_url = public_url
        sf.file_size = file_size
        db.session.commit()
        
        return jsonify({'success': True, 'url': public_url})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# ── DOWNLOAD FILE ────────────────────────────────────────────────────────────
@notes_bp.route('/file/<int:file_id>/download')
def download_file(file_id):
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    sf = SubjectFile.query.get_or_404(file_id)
    sf.downloads = (sf.downloads or 0) + 1
    db.session.commit()

    try:
        download_url = get_file_download_url(sf.file_name, sf.original_name)
        return redirect(download_url, code=302)
    except Exception as e:
        flash("Error downloading file.", "error")
        return redirect(request.referrer or url_for('notes.list_notes'))


# ── DELETE FILE ──────────────────────────────────────────────────────────────
@notes_bp.route('/file/<int:file_id>/delete', methods=['POST'])
def delete_file(file_id):
    if not session.get('user_id'):
        return jsonify({'success': False, 'error': 'Not logged in'}), 401

    sf = SubjectFile.query.get_or_404(file_id)
    user = get_user()

    if sf.uploaded_by != user.id and user.role != 'admin':
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    try:
        delete_upload_file(sf.file_name)  # , UPLOAD_FOLDER
        db.session.delete(sf)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


# ── DELETE MODULE/EXPERIMENT ───────────────────────────────────────────────
@notes_bp.route('/unit/<int:unit_id>/delete', methods=['POST'])
def delete_unit(unit_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    unit = SubjectUnit.query.get_or_404(unit_id)

    try:
        # 1. Delete all associated files from Cloudflare R2 first
        for sf in unit.files:
            delete_upload_file(sf.file_name)
            
        # 2. Delete the unit from the database (cascade handles SubjectFile rows)
        db.session.delete(unit)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@notes_bp.route('/subject/<int:subject_id>/delete', methods=['POST'])
def delete_subject(subject_id):
    if session.get('role') != 'admin':
        flash('Only admin can delete subjects.', 'error')
        return redirect(url_for('notes.list_notes'))

    subj = Subject.query.get_or_404(subject_id)
    tab = subj.subject_type

    # Delete R2 files
    for unit in subj.units:
        for sf in unit.files:
            delete_upload_file(sf.file_name)   # delete from R2

    # --- THE FIX: Delete sessions tied to this subject first ---
    sessions = LectureSession.query.filter_by(subject_id=subj.id).all()
    for s in sessions:
        db.session.delete(s)
    # -----------------------------------------------------------

    db.session.delete(subj)
    db.session.commit()
    
    flash(f'Subject "{subj.name}" deleted.', 'success')
    return redirect(url_for('notes.list_notes', tab=tab))

# ── API: file count per unit (for badge display) ─────────────────────────────
@notes_bp.route('/api/unit/<int:unit_id>/count')
def api_unit_count(unit_id):
    count = SubjectFile.query.filter_by(unit_id=unit_id).count()
    return jsonify({'count': count})

# ── RENAME UPLOADED FILE ────────────────────────────────────────────────────
@notes_bp.route('/file/<int:file_id>/rename', methods=['POST'])
def rename_file(file_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    sf = SubjectFile.query.get_or_404(file_id)
    data = request.get_json() or {}
    new_name = data.get('name', '').strip()

    if not new_name:
        return jsonify({'success': False, 'error': 'File name cannot be empty'}), 400

    # Preserve original file extension if the user didn't type one
    if '.' in sf.original_name and '.' not in new_name:
        ext = sf.original_name.rsplit('.', 1)[1]
        new_name = f"{new_name}.{ext}"

    try:
        sf.original_name = new_name
        db.session.commit()
        return jsonify({'success': True, 'name': sf.original_name})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
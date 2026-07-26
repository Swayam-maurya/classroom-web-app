"""
Notes v4 - Subject-based routes
Notes → Subject Tiles → Theory: Modules → Files | Practical: Experiments → Files
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory, abort, session
from app import db
from app.models import Subject, SubjectUnit, SubjectFile, User
from app.utils.files import allowed_file, get_file_type, format_file_size, save_upload_file, delete_upload_file, MAX_FILE_SIZE, get_file_public_url
import os

notes_bp = Blueprint('notes', __name__, url_prefix='/notes')

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'notes')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_PREVIEW = {'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'docx'}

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

# ── UPLOAD FILE TO A MODULE/EXPERIMENT ─────────────────────────────────────
@notes_bp.route('/unit/<int:unit_id>/upload', methods=['POST'])
def upload_file(unit_id):
    if not can_manage():
        return jsonify({'success': False, 'error': 'Permission denied'}), 403

    unit = SubjectUnit.query.get_or_404(unit_id)
    # subject = unit.subject

    if 'file' not in request.files or request.files['file'].filename == '':
        return jsonify({'success': False, 'error': 'No file selected'}), 400

    file = request.files['file']
    category = request.form.get('category', 'note')  # note / lab_writeup / output / other

    if not allowed_file(file.filename):
        return jsonify({'success': False, 'error': 'File type not allowed'}), 400

    if file.content_length and file.content_length > MAX_FILE_SIZE:
        return jsonify({'success': False, 'error': 'File too large (max 50 MB)'}), 400

    try:
        original_name = file.filename
        stored_name, file_size = save_upload_file(file) #, UPLOAD_FOLDER , filename
        file_type = get_file_type(original_name)
        public_url = get_file_public_url(stored_name)  # → R2 public URL

        sf = SubjectFile(
            unit_id=unit_id,
            file_name=stored_name,
            original_name=original_name,
            file_url= public_url,  # full R2 public URL  .... f'/uploads/notes/{filename}',
            file_type=file_type,
            file_size=file_size,
            category=category,
            uploaded_by=session.get('user_id'),
            author_id=session.get('user_id')
        )
        db.session.add(sf)
        db.session.commit()

        return jsonify({
            'success': True,
            'file_id': sf.id,
            'name': original_name,
            'type': file_type,
            'size': format_file_size(file_size),
            'previewable': sf.is_previewable()
        }), 201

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
        return render_template('notes/file_preview.html', sf=sf)
    else:
        # Non-previewable: force download
        return redirect(sf.file_url)
        # return redirect(url_for('notes.download_file', file_id=file_id))


# ── DOWNLOAD FILE ────────────────────────────────────────────────────────────
@notes_bp.route('/file/<int:file_id>/download')
def download_file(file_id):
    if not session.get('user_id'):
        return redirect(url_for('auth.login'))

    sf = SubjectFile.query.get_or_404(file_id)
    sf.downloads = (sf.downloads or 0) + 1
    db.session.commit()

    # return send_from_directory(
    #     UPLOAD_FOLDER, sf.file_name, as_attachment=True,
    #     download_name=sf.original_name or sf.file_name
    # )

    # Redirect to R2 — browser handles download natively
    # (ContentDisposition set to inline in upload; browser still offers download button for PDFs)
    return redirect(sf.file_url)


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

        
# ── DELETE SUBJECT ───────────────────────────────────────────────────────────
@notes_bp.route('/subject/<int:subject_id>/delete', methods=['POST'])
def delete_subject(subject_id):
    if session.get('role') != 'admin':
        flash('Only admin can delete subjects.', 'error')
        return redirect(url_for('notes.list_notes'))

    subj = Subject.query.get_or_404(subject_id)
    tab = subj.subject_type

    for unit in subj.units:
        for sf in unit.files:
            delete_upload_file(sf.file_name)   # delete from R2

    # # Delete all files from disk
    # for unit in subj.units:
    #     for sf in unit.files:
    #         try:
    #             delete_upload_file(sf.file_name, UPLOAD_FOLDER)
    #         except Exception:
    #             pass

    db.session.delete(subj)
    db.session.commit()
    flash(f'Subject "{subj.name}" deleted.', 'success')
    return redirect(url_for('notes.list_notes', tab=tab))


# ── API: file count per unit (for badge display) ─────────────────────────────
@notes_bp.route('/api/unit/<int:unit_id>/count')
def api_unit_count(unit_id):
    count = SubjectFile.query.filter_by(unit_id=unit_id).count()
    return jsonify({'count': count})
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file, flash
import sqlite3, hashlib, json, os, uuid, datetime, random, math
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'acadsubmit_secret_2024_xyz'
app.config['UPLOAD_FOLDER'] = 'uploads/documents'
app.config['BLOCKCHAIN_FOLDER'] = 'blockchain_blocks'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['BLOCKCHAIN_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx'}

def get_db():
    db = sqlite3.connect('acadsubmit.db')
    db.row_factory = sqlite3.Row
    return db

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if role and session.get('role') != role:
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated
    return decorator

# ─── BLOCKCHAIN UTILS ─────────────────────────────────────────────────────────
def create_block(data, previous_hash="0"):
    block = {
        "index": int(datetime.datetime.now().timestamp()),
        "timestamp": datetime.datetime.now().isoformat(),
        "data": data,
        "previous_hash": previous_hash,
        "nonce": random.randint(1000, 9999)
    }
    block_string = json.dumps(block, sort_keys=True).encode()
    block["hash"] = hashlib.sha256(block_string).hexdigest()
    return block

def save_block(block, filename):
    path = os.path.join(app.config['BLOCKCHAIN_FOLDER'], filename)
    with open(path, 'w') as f:
        json.dump(block, f, indent=2)
    return path

def get_last_block_hash():
    blocks = os.listdir(app.config['BLOCKCHAIN_FOLDER'])
    if not blocks:
        return "0"
    blocks.sort()
    latest = blocks[-1]
    with open(os.path.join(app.config['BLOCKCHAIN_FOLDER'], latest)) as f:
        data = json.load(f)
    return data.get("hash", "0")

def calculate_risk(student_id):
    db = get_db()
    docs = db.execute("SELECT * FROM documents WHERE student_id=? ORDER BY submitted_at DESC", (student_id,)).fetchall()
    milestones = db.execute("SELECT * FROM milestones WHERE student_id=?", (student_id,)).fetchall()
    
    score = 0
    risk_factors = []
    
    total_docs = len(docs)
    if total_docs == 0:
        score += 40
        risk_factors.append("No documents submitted")
    elif total_docs < 3:
        score += 20
        risk_factors.append("Low submission frequency")
    
    if docs:
        last_sub = datetime.datetime.fromisoformat(docs[0]['submitted_at'])
        days_since = (datetime.datetime.now() - last_sub).days
        if days_since > 30:
            score += 30
            risk_factors.append(f"Last submission {days_since} days ago")
        elif days_since > 15:
            score += 15
            risk_factors.append(f"Submission gap of {days_since} days")
    else:
        score += 30
    
    missed = sum(1 for m in milestones if m['status'] == 'missed')
    if missed > 0:
        score += missed * 10
        risk_factors.append(f"{missed} missed milestone(s)")
    
    score = min(score, 100)
    
    if score >= 70:
        category = "High"
    elif score >= 40:
        category = "Medium"
    else:
        category = "Low"
    
    delay_prob = min(score / 100 * 1.2, 0.99)
    
    db.close()
    return {"score": score, "category": category, "delay_prob": round(delay_prob * 100, 1), "factors": risk_factors}

# ─── DB INIT ──────────────────────────────────────────────────────────────────
def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            department TEXT,
            phone TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS student_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE,
            project_title TEXT,
            keywords TEXT,
            team_members TEXT,
            guide_id INTEGER,
            progress INTEGER DEFAULT 0,
            status TEXT DEFAULT 'active',
            start_date TEXT,
            end_date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(guide_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS guide_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE,
            expertise_areas TEXT,
            max_capacity INTEGER DEFAULT 5,
            publications TEXT,
            current_students INTEGER DEFAULT 0,
            available INTEGER DEFAULT 1,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS guide_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            guide_id INTEGER,
            status TEXT DEFAULT 'pending',
            message TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(student_id) REFERENCES users(id),
            FOREIGN KEY(guide_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            filename TEXT,
            original_name TEXT,
            doc_type TEXT,
            file_path TEXT,
            block_hash TEXT,
            block_file TEXT,
            status TEXT DEFAULT 'pending',
            review_mark INTEGER,
            review_comment TEXT,
            submitted_at TEXT DEFAULT (datetime('now')),
            reviewed_at TEXT,
            FOREIGN KEY(student_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            guide_id INTEGER,
            scheduled_date TEXT,
            scheduled_time TEXT,
            venue TEXT,
            status TEXT DEFAULT 'scheduled',
            feedback TEXT,
            score INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(student_id) REFERENCES users(id),
            FOREIGN KEY(guide_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS feedbacks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            guide_id INTEGER,
            doc_id INTEGER,
            review_id INTEGER,
            message TEXT,
            type TEXT DEFAULT 'document',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(student_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS conferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guide_id INTEGER,
            title TEXT,
            organizer TEXT,
            venue TEXT,
            date TEXT,
            deadline TEXT,
            description TEXT,
            url TEXT,
            target_students TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(guide_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS milestones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            title TEXT,
            due_date TEXT,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY(student_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            detail TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    ''')
    
    # Seed admin
    admin = db.execute("SELECT id FROM users WHERE email='admin@acadsubmit.edu'").fetchone()
    if not admin:
        db.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                   ('Admin', 'admin@acadsubmit.edu', hash_password('admin123'), 'admin'))
    
    # Seed sample guides
    guides_data = [
        ('Dr. Priya Sharma', 'priya.sharma@college.edu', 'Machine Learning, Deep Learning, Computer Vision, Neural Networks', 6),
        ('Prof. Rajesh Kumar', 'rajesh.kumar@college.edu', 'Web Development, Cloud Computing, Microservices, DevOps', 5),
        ('Dr. Anita Nair', 'anita.nair@college.edu', 'Data Science, Big Data, Analytics, Statistics, Python', 4),
        ('Prof. Suresh Babu', 'suresh.babu@college.edu', 'Cybersecurity, Network Security, Blockchain, Cryptography', 5),
        ('Dr. Meena Iyer', 'meena.iyer@college.edu', 'Mobile Development, Flutter, React Native, UI/UX Design', 6),
    ]
    for gname, gemail, gexp, gcap in guides_data:
        existing = db.execute("SELECT id FROM users WHERE email=?", (gemail,)).fetchone()
        if not existing:
            uid = db.execute("INSERT INTO users (name,email,password,role,department) VALUES (?,?,?,?,?)",
                             (gname, gemail, hash_password('guide123'), 'guide', 'Computer Science')).lastrowid
            db.execute("INSERT INTO guide_profiles (user_id,expertise_areas,max_capacity,publications) VALUES (?,?,?,?)",
                       (uid, gexp, gcap, 'IEEE 2022, Springer 2023, ACM 2023'))
    
    db.commit()
    db.close()

init_db()

def log_activity(user_id, action, detail=""):
    db = get_db()
    db.execute("INSERT INTO activities (user_id,action,detail) VALUES (?,?,?)", (user_id, action, detail))
    db.commit()
    db.close()

def get_guide_match_score(student_keywords, guide_expertise):
    if not student_keywords or not guide_expertise:
        return 0
    sk = [k.strip().lower() for k in student_keywords.split(',')]
    ge = [e.strip().lower() for e in guide_expertise.split(',')]
    matches = 0
    for k in sk:
        for e in ge:
            if k in e or e in k or (len(k)>3 and k[:4] in e):
                matches += 1
                break
    total = max(len(sk), 1)
    return min(int((matches / total) * 100), 100)

# ─── AUTH ROUTES ──────────────────────────────────────────────────────────────
@app.route('/')
def index():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'student': return redirect(url_for('student_dashboard'))
        if role == 'guide': return redirect(url_for('guide_dashboard'))
        if role == 'admin': return redirect(url_for('admin_dashboard'))
    return render_template('auth/login.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email','').strip()
        password = request.form.get('password','')
        role = request.form.get('role','student')
        
        if email == 'admin@acadsubmit.edu' and password == 'admin123':
            db = get_db()
            user = db.execute("SELECT * FROM users WHERE email=? AND role='admin'", (email,)).fetchone()
            db.close()
            if user:
                session['user_id'] = user['id']
                session['role'] = 'admin'
                session['name'] = user['name']
                return redirect(url_for('admin_dashboard'))
        
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=? AND password=? AND role=?",
                          (email, hash_password(password), role)).fetchone()
        db.close()
        if user:
            session['user_id'] = user['id']
            session['role'] = role
            session['name'] = user['name']
            if role == 'student': return redirect(url_for('student_dashboard'))
            if role == 'guide': return redirect(url_for('guide_dashboard'))
        else:
            flash('Invalid credentials. Please try again.', 'error')
    return render_template('auth/login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip()
        password = request.form.get('password','')
        role = request.form.get('role','student')
        department = request.form.get('department','')
        phone = request.form.get('phone','')
        
        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if existing:
            flash('Email already registered.', 'error')
            db.close()
            return render_template('auth/register.html')
        
        uid = db.execute("INSERT INTO users (name,email,password,role,department,phone) VALUES (?,?,?,?,?,?)",
                         (name, email, hash_password(password), role, department, phone)).lastrowid
        
        if role == 'student':
            project_title = request.form.get('project_title','')
            keywords = request.form.get('keywords','')
            team_members = request.form.get('team_members','')
            db.execute("INSERT INTO student_profiles (user_id,project_title,keywords,team_members,start_date) VALUES (?,?,?,?,?)",
                       (uid, project_title, keywords, team_members, datetime.date.today().isoformat()))
            db.execute("INSERT INTO milestones (student_id,title,due_date) VALUES (?,?,?)",
                       (uid, 'Project Proposal', (datetime.date.today() + datetime.timedelta(days=14)).isoformat()))
            db.execute("INSERT INTO milestones (student_id,title,due_date) VALUES (?,?,?)",
                       (uid, 'Literature Review', (datetime.date.today() + datetime.timedelta(days=30)).isoformat()))
            db.execute("INSERT INTO milestones (student_id,title,due_date) VALUES (?,?,?)",
                       (uid, 'Mid-term Submission', (datetime.date.today() + datetime.timedelta(days=60)).isoformat()))
            db.execute("INSERT INTO milestones (student_id,title,due_date) VALUES (?,?,?)",
                       (uid, 'Final Report', (datetime.date.today() + datetime.timedelta(days=90)).isoformat()))
        elif role == 'guide':
            expertise = request.form.get('expertise_areas','')
            max_cap = int(request.form.get('max_capacity', 5))
            publications = request.form.get('publications','')
            db.execute("INSERT INTO guide_profiles (user_id,expertise_areas,max_capacity,publications) VALUES (?,?,?,?)",
                       (uid, expertise, max_cap, publications))
        
        db.commit()
        db.close()
        log_activity(uid, 'Registered', f'New {role} registered')
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('auth/register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── STUDENT ROUTES ───────────────────────────────────────────────────────────
@app.route('/student/dashboard')
@login_required('student')
def student_dashboard():
    db = get_db()
    uid = session['user_id']
    profile = db.execute("SELECT sp.*, u.name, u.email, u.department FROM student_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.user_id=?", (uid,)).fetchone()
    guide = None
    if profile and profile['guide_id']:
        guide = db.execute("SELECT u.name, u.email, gp.expertise_areas FROM users u JOIN guide_profiles gp ON gp.user_id=u.id WHERE u.id=?", (profile['guide_id'],)).fetchone()
    
    next_review = db.execute("SELECT * FROM reviews WHERE student_id=? AND status='scheduled' AND scheduled_date >= date('now') ORDER BY scheduled_date LIMIT 1", (uid,)).fetchone()
    docs = db.execute("SELECT COUNT(*) as c FROM documents WHERE student_id=?", (uid,)).fetchone()
    activities = db.execute("SELECT * FROM activities WHERE user_id=? ORDER BY created_at DESC LIMIT 10", (uid,)).fetchall()
    risk = calculate_risk(uid)
    
    # Risk trend (last 7 simulated days)
    risk_trend = []
    for i in range(7, 0, -1):
        d = datetime.date.today() - datetime.timedelta(days=i)
        risk_trend.append({"date": d.strftime('%b %d'), "score": max(0, risk['score'] + random.randint(-15, 15))})
    
    milestones = db.execute("SELECT * FROM milestones WHERE student_id=? ORDER BY due_date", (uid,)).fetchall()
    db.close()
    return render_template('student/dashboard.html', profile=profile, guide=guide, next_review=next_review,
                           doc_count=docs['c'] if docs else 0, activities=activities, risk=risk,
                           risk_trend=json.dumps(risk_trend), milestones=milestones)

@app.route('/student/project', methods=['GET','POST'])
@login_required('student')
def student_project():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        title = request.form.get('project_title','')
        keywords = request.form.get('keywords','')
        team_members = request.form.get('team_members','')
        end_date = request.form.get('end_date','')
        db.execute("UPDATE student_profiles SET project_title=?,keywords=?,team_members=?,end_date=? WHERE user_id=?",
                   (title, keywords, team_members, end_date, uid))
        db.commit()
        log_activity(uid, 'Updated project details', title)
        flash('Project details updated!', 'success')
    
    profile = db.execute("SELECT sp.*, u.name, u.department, u.phone, u.email FROM student_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.user_id=?", (uid,)).fetchone()
    guide = None
    if profile and profile['guide_id']:
        guide = db.execute("SELECT u.*, gp.expertise_areas, gp.publications FROM users u JOIN guide_profiles gp ON gp.user_id=u.id WHERE u.id=?", (profile['guide_id'],)).fetchone()
    milestones = db.execute("SELECT * FROM milestones WHERE student_id=? ORDER BY due_date", (uid,)).fetchall()
    db.close()
    return render_template('student/project.html', profile=profile, guide=guide, milestones=milestones)

@app.route('/student/guides')
@login_required('student')
def student_guides():
    db = get_db()
    uid = session['user_id']
    profile = db.execute("SELECT * FROM student_profiles WHERE user_id=?", (uid,)).fetchone()
    keywords = profile['keywords'] if profile else ''
    
    guides = db.execute("""
        SELECT u.id, u.name, u.email, u.department, gp.expertise_areas, gp.max_capacity, 
               gp.current_students, gp.publications, gp.available
        FROM users u JOIN guide_profiles gp ON gp.user_id=u.id WHERE u.role='guide'
    """).fetchall()
    
    guide_list = []
    for g in guides:
        score = get_guide_match_score(keywords, g['expertise_areas'])
        req = db.execute("SELECT * FROM guide_requests WHERE student_id=? AND guide_id=?", (uid, g['id'])).fetchone()
        guide_list.append({
            'id': g['id'], 'name': g['name'], 'email': g['email'], 'department': g['department'],
            'expertise_areas': g['expertise_areas'], 'max_capacity': g['max_capacity'],
            'current_students': g['current_students'], 'publications': g['publications'],
            'available': g['available'], 'match_score': score,
            'slots_left': g['max_capacity'] - g['current_students'],
            'request_status': req['status'] if req else None
        })
    
    guide_list.sort(key=lambda x: x['match_score'], reverse=True)
    has_guide = profile and profile['guide_id']
    pending_requests = db.execute("SELECT COUNT(*) as c FROM guide_requests WHERE student_id=? AND status='pending'", (uid,)).fetchone()
    db.close()
    return render_template('student/guides.html', guides=guide_list, has_guide=has_guide,
                           pending_count=pending_requests['c'])

@app.route('/student/request_guide/<int:guide_id>', methods=['POST'])
@login_required('student')
def request_guide(guide_id):
    db = get_db()
    uid = session['user_id']
    message = request.form.get('message','')
    existing = db.execute("SELECT * FROM guide_requests WHERE student_id=? AND guide_id=? AND status='pending'", (uid, guide_id)).fetchone()
    if not existing:
        db.execute("INSERT INTO guide_requests (student_id,guide_id,message) VALUES (?,?,?)", (uid, guide_id, message))
        db.commit()
        log_activity(uid, 'Guide request sent', f'Guide ID {guide_id}')
        flash('Request sent successfully!', 'success')
    else:
        flash('Request already pending.', 'warning')
    db.close()
    return redirect(url_for('student_guides'))

@app.route('/student/documents', methods=['GET','POST'])
@login_required('student')
def student_documents():
    db = get_db()
    uid = session['user_id']
    
    if request.method == 'POST':
        if 'document' not in request.files:
            flash('No file selected.', 'error')
            return redirect(request.url)
        file = request.files['document']
        doc_type = request.form.get('doc_type', 'general')
        if file and allowed_file(file.filename):
            fname = secure_filename(file.filename)
            unique_name = f"{uid}_{uuid.uuid4().hex[:8]}_{fname}"
            fpath = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
            file.save(fpath)
            
            # Create blockchain block
            prev_hash = get_last_block_hash()
            file_content = open(fpath, 'rb').read()
            file_hash = hashlib.sha256(file_content).hexdigest()
            block_data = {
                "student_id": uid,
                "filename": unique_name,
                "original_name": fname,
                "doc_type": doc_type,
                "file_hash": file_hash,
                "file_size": os.path.getsize(fpath)
            }
            block = create_block(block_data, prev_hash)
            block_filename = f"block_{block['index']}_{uid}.json"
            save_block(block, block_filename)
            
            db.execute("""INSERT INTO documents (student_id,filename,original_name,doc_type,file_path,block_hash,block_file)
                          VALUES (?,?,?,?,?,?,?)""",
                       (uid, unique_name, fname, doc_type, fpath, block['hash'], block_filename))
            db.commit()
            log_activity(uid, 'Document submitted', fname)
            flash('Document submitted and secured in blockchain!', 'success')
        else:
            flash('Invalid file type. Allowed: PDF, DOC, DOCX, PPT, PPTX', 'error')
    
    docs = db.execute("""SELECT * FROM documents WHERE student_id=? ORDER BY submitted_at DESC""", (uid,)).fetchall()
    db.close()
    return render_template('student/documents.html', documents=docs)

@app.route('/student/reviews')
@login_required('student')
def student_reviews():
    db = get_db()
    uid = session['user_id']
    reviews = db.execute("""
        SELECT r.*, u.name as guide_name FROM reviews r 
        JOIN users u ON u.id=r.guide_id WHERE r.student_id=? ORDER BY r.scheduled_date
    """, (uid,)).fetchall()
    
    # Build calendar events
    events = []
    for r in reviews:
        events.append({
            "date": r['scheduled_date'],
            "time": r['scheduled_time'],
            "title": f"Review with {r['guide_name']}",
            "venue": r['venue'],
            "status": r['status']
        })
    
    db.close()
    return render_template('student/reviews.html', reviews=reviews, calendar_events=json.dumps(events))

@app.route('/student/feedback')
@login_required('student')
def student_feedback():
    db = get_db()
    uid = session['user_id']
    feedbacks = db.execute("""
        SELECT f.*, u.name as guide_name FROM feedbacks f 
        JOIN users u ON u.id=f.guide_id WHERE f.student_id=? ORDER BY f.created_at DESC
    """, (uid,)).fetchall()
    db.close()
    return render_template('student/feedback.html', feedbacks=feedbacks)

@app.route('/student/conferences')
@login_required('student')
def student_conferences():
    db = get_db()
    uid = session['user_id']
    profile = db.execute("SELECT guide_id FROM student_profiles WHERE user_id=?", (uid,)).fetchone()
    
    conferences = []
    if profile and profile['guide_id']:
        conferences = db.execute("""
            SELECT c.*, u.name as guide_name FROM conferences c 
            JOIN users u ON u.id=c.guide_id WHERE c.guide_id=? ORDER BY c.date DESC
        """, (profile['guide_id'],)).fetchall()
    else:
        conferences = db.execute("""
            SELECT c.*, u.name as guide_name FROM conferences c 
            JOIN users u ON u.id=c.guide_id ORDER BY c.date DESC
        """).fetchall()
    
    db.close()
    return render_template('student/conferences.html', conferences=conferences)

@app.route('/student/profile', methods=['GET','POST'])
@login_required('student')
def student_profile():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        name = request.form.get('name','')
        phone = request.form.get('phone','')
        department = request.form.get('department','')
        db.execute("UPDATE users SET name=?,phone=?,department=? WHERE id=?", (name, phone, department, uid))
        db.commit()
        session['name'] = name
        flash('Profile updated!', 'success')
    user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    profile = db.execute("SELECT * FROM student_profiles WHERE user_id=?", (uid,)).fetchone()
    db.close()
    return render_template('student/profile.html', user=user, profile=profile)

# ─── GUIDE ROUTES ─────────────────────────────────────────────────────────────
@app.route('/guide/dashboard')
@login_required('guide')
def guide_dashboard():
    db = get_db()
    uid = session['user_id']
    
    students = db.execute("""
        SELECT sp.*, u.name, u.email, u.department FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id WHERE sp.guide_id=?
    """, (uid,)).fetchall()
    
    pending_docs = db.execute("""
        SELECT COUNT(*) as c FROM documents d 
        JOIN student_profiles sp ON sp.user_id=d.student_id 
        WHERE sp.guide_id=? AND d.status='pending'
    """, (uid,)).fetchone()
    
    upcoming = db.execute("""
        SELECT r.*, u.name as student_name FROM reviews r 
        JOIN users u ON u.id=r.student_id WHERE r.guide_id=? AND r.status='scheduled' 
        AND r.scheduled_date >= date('now') ORDER BY r.scheduled_date LIMIT 5
    """, (uid,)).fetchall()
    
    pending_reqs = db.execute("SELECT COUNT(*) as c FROM guide_requests WHERE guide_id=? AND status='pending'", (uid,)).fetchone()
    gprofile = db.execute("SELECT * FROM guide_profiles WHERE user_id=?", (uid,)).fetchone()
    
    db.close()
    avg_progress = sum(s['progress'] for s in students) / len(students) if students else 0
    return render_template('guide/dashboard.html', students=students, pending_docs=pending_docs['c'],
                           upcoming=upcoming, pending_reqs=pending_reqs['c'], gprofile=gprofile,
                           avg_progress=round(avg_progress, 1))

@app.route('/guide/students')
@login_required('guide')
def guide_students():
    db = get_db()
    uid = session['user_id']
    
    students = db.execute("""
        SELECT sp.*, u.name, u.email, u.department, u.phone FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id WHERE sp.guide_id=?
    """, (uid,)).fetchall()
    
    pending_reqs = db.execute("""
        SELECT gr.*, u.name as student_name, u.email as student_email, sp.project_title, sp.keywords
        FROM guide_requests gr JOIN users u ON u.id=gr.student_id 
        JOIN student_profiles sp ON sp.user_id=gr.student_id
        WHERE gr.guide_id=? AND gr.status='pending'
    """, (uid,)).fetchall()
    
    db.close()
    return render_template('guide/students.html', students=students, pending_reqs=pending_reqs)

@app.route('/guide/accept_request/<int:req_id>', methods=['POST'])
@login_required('guide')
def accept_request(req_id):
    db = get_db()
    uid = session['user_id']
    req = db.execute("SELECT * FROM guide_requests WHERE id=?", (req_id,)).fetchone()
    gp = db.execute("SELECT * FROM guide_profiles WHERE user_id=?", (uid,)).fetchone()
    
    if req and gp['current_students'] < gp['max_capacity']:
        db.execute("UPDATE guide_requests SET status='accepted' WHERE id=?", (req_id,))
        db.execute("UPDATE student_profiles SET guide_id=? WHERE user_id=?", (uid, req['student_id']))
        db.execute("UPDATE guide_profiles SET current_students=current_students+1 WHERE user_id=?", (uid,))
        db.execute("UPDATE guide_requests SET status='rejected' WHERE student_id=? AND id!=? AND status='pending'", (req['student_id'], req_id))
        db.commit()
        log_activity(uid, 'Accepted student request', f'Student {req["student_id"]}')
        log_activity(req['student_id'], 'Guide assigned', f'Guide {uid}')
        flash('Student request accepted!', 'success')
    db.close()
    return redirect(url_for('guide_students'))

@app.route('/guide/reject_request/<int:req_id>', methods=['POST'])
@login_required('guide')
def reject_request(req_id):
    db = get_db()
    db.execute("UPDATE guide_requests SET status='rejected' WHERE id=?", (req_id,))
    db.commit()
    db.close()
    flash('Request rejected.', 'info')
    return redirect(url_for('guide_students'))

@app.route('/guide/update_progress/<int:student_id>', methods=['POST'])
@login_required('guide')
def update_progress(student_id):
    db = get_db()
    uid = session['user_id']
    progress = int(request.form.get('progress', 0))
    completed = request.form.get('completed', '')
    
    if completed == 'yes':
        final_score = int(request.form.get('final_score', 0))
        db.execute("UPDATE student_profiles SET progress=100, status='completed' WHERE user_id=?", (student_id,))
        db.execute("INSERT INTO feedbacks (student_id,guide_id,message,type) VALUES (?,?,?,?)",
                   (student_id, uid, f'🎉 Congratulations! Your project has been marked as COMPLETED with a final score of {final_score}/100. Excellent work!', 'completion'))
        log_activity(student_id, 'Project Completed', f'Final Score: {final_score}')
    else:
        db.execute("UPDATE student_profiles SET progress=? WHERE user_id=?", (progress, student_id))
    
    db.commit()
    db.close()
    flash('Progress updated!', 'success')
    return redirect(url_for('guide_students'))

@app.route('/guide/documents')
@login_required('guide')
def guide_documents():
    db = get_db()
    uid = session['user_id']
    docs = db.execute("""
        SELECT d.*, u.name as student_name, sp.project_title FROM documents d 
        JOIN users u ON u.id=d.student_id 
        JOIN student_profiles sp ON sp.user_id=d.student_id
        WHERE sp.guide_id=? ORDER BY d.submitted_at DESC
    """, (uid,)).fetchall()
    db.close()
    return render_template('guide/documents.html', documents=docs)

@app.route('/guide/review_document/<int:doc_id>', methods=['POST'])
@login_required('guide')
def review_document(doc_id):
    db = get_db()
    uid = session['user_id']
    status = request.form.get('status','pending')
    mark = request.form.get('mark', 0)
    comment = request.form.get('comment','')
    
    doc = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    db.execute("UPDATE documents SET status=?,review_mark=?,review_comment=?,reviewed_at=datetime('now') WHERE id=?",
               (status, mark, comment, doc_id))
    
    if doc:
        db.execute("INSERT INTO feedbacks (student_id,guide_id,doc_id,message,type) VALUES (?,?,?,?,?)",
                   (doc['student_id'], uid, doc_id, f'Document "{doc["original_name"]}" reviewed. Status: {status.upper()}. Mark: {mark}/100. Comment: {comment}', 'document'))
    
    db.commit()
    db.close()
    flash('Document reviewed!', 'success')
    return redirect(url_for('guide_documents'))

@app.route('/guide/download_document/<int:doc_id>')
@login_required('guide')
def download_document(doc_id):
    db = get_db()
    doc = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    db.close()
    if doc and os.path.exists(doc['file_path']):
        return send_file(doc['file_path'], as_attachment=True, download_name=doc['original_name'])
    flash('File not found.', 'error')
    return redirect(url_for('guide_documents'))

@app.route('/guide/schedule_review', methods=['GET','POST'])
@login_required('guide')
def schedule_review():
    db = get_db()
    uid = session['user_id']
    
    if request.method == 'POST':
        student_id = int(request.form.get('student_id'))
        date = request.form.get('date')
        time = request.form.get('time')
        venue = request.form.get('venue','')
        db.execute("INSERT INTO reviews (student_id,guide_id,scheduled_date,scheduled_time,venue) VALUES (?,?,?,?,?)",
                   (student_id, uid, date, time, venue))
        db.execute("INSERT INTO feedbacks (student_id,guide_id,message,type) VALUES (?,?,?,?)",
                   (student_id, uid, f'📅 Review scheduled on {date} at {time} - Venue: {venue}', 'review'))
        db.commit()
        log_activity(uid, 'Review scheduled', f'Student {student_id} on {date}')
        flash('Review scheduled!', 'success')
    
    students = db.execute("""
        SELECT sp.user_id, u.name, sp.project_title FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id WHERE sp.guide_id=?
    """, (uid,)).fetchall()
    
    reviews = db.execute("""
        SELECT r.*, u.name as student_name FROM reviews r 
        JOIN users u ON u.id=r.student_id WHERE r.guide_id=? ORDER BY r.scheduled_date DESC
    """, (uid,)).fetchall()
    
    db.close()
    return render_template('guide/schedule_review.html', students=students, reviews=reviews)

@app.route('/guide/conferences', methods=['GET','POST'])
@login_required('guide')
def guide_conferences():
    db = get_db()
    uid = session['user_id']
    
    if request.method == 'POST':
        title = request.form.get('title','')
        organizer = request.form.get('organizer','')
        venue = request.form.get('venue','')
        date = request.form.get('date','')
        deadline = request.form.get('deadline','')
        description = request.form.get('description','')
        url = request.form.get('url','')
        db.execute("""INSERT INTO conferences (guide_id,title,organizer,venue,date,deadline,description,url) 
                      VALUES (?,?,?,?,?,?,?,?)""",
                   (uid, title, organizer, venue, date, deadline, description, url))
        db.commit()
        flash('Conference added!', 'success')
    
    conferences = db.execute("SELECT * FROM conferences WHERE guide_id=? ORDER BY date DESC", (uid,)).fetchall()
    db.close()
    return render_template('guide/conferences.html', conferences=conferences)

@app.route('/guide/delete_conference/<int:conf_id>', methods=['POST'])
@login_required('guide')
def delete_conference(conf_id):
    db = get_db()
    db.execute("DELETE FROM conferences WHERE id=? AND guide_id=?", (conf_id, session['user_id']))
    db.commit()
    db.close()
    flash('Conference removed.', 'success')
    return redirect(url_for('guide_conferences'))

@app.route('/guide/analytics')
@login_required('guide')
def guide_analytics():
    db = get_db()
    uid = session['user_id']
    
    students = db.execute("""
        SELECT sp.*, u.name, u.email FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id WHERE sp.guide_id=?
    """, (uid,)).fetchall()
    
    student_analytics = []
    for s in students:
        risk = calculate_risk(s['user_id'])
        doc_count = db.execute("SELECT COUNT(*) as c FROM documents WHERE student_id=?", (s['user_id'],)).fetchone()
        review_count = db.execute("SELECT COUNT(*) as c FROM reviews WHERE student_id=?", (s['user_id'],)).fetchone()
        student_analytics.append({
            'name': s['name'], 'progress': s['progress'], 'risk': risk,
            'doc_count': doc_count['c'], 'review_count': review_count['c'],
            'status': s['status'], 'project_title': s['project_title']
        })
    
    gprofile = db.execute("SELECT * FROM guide_profiles WHERE user_id=?", (uid,)).fetchone()
    db.close()
    return render_template('guide/analytics.html', student_analytics=student_analytics,
                           gprofile=gprofile, students=students)

@app.route('/guide/set_availability', methods=['POST'])
@login_required('guide')
def set_availability():
    db = get_db()
    avail = 1 if request.form.get('available') == '1' else 0
    db.execute("UPDATE guide_profiles SET available=? WHERE user_id=?", (avail, session['user_id']))
    db.commit()
    db.close()
    flash('Availability updated!', 'success')
    return redirect(url_for('guide_analytics'))

@app.route('/guide/profile', methods=['GET','POST'])
@login_required('guide')
def guide_profile():
    db = get_db()
    uid = session['user_id']
    if request.method == 'POST':
        name = request.form.get('name','')
        phone = request.form.get('phone','')
        department = request.form.get('department','')
        expertise = request.form.get('expertise_areas','')
        max_cap = int(request.form.get('max_capacity', 5))
        publications = request.form.get('publications','')
        db.execute("UPDATE users SET name=?,phone=?,department=? WHERE id=?", (name, phone, department, uid))
        db.execute("UPDATE guide_profiles SET expertise_areas=?,max_capacity=?,publications=? WHERE user_id=?",
                   (expertise, max_cap, publications, uid))
        db.commit()
        session['name'] = name
        flash('Profile updated!', 'success')
    user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    gprofile = db.execute("SELECT * FROM guide_profiles WHERE user_id=?", (uid,)).fetchone()
    db.close()
    return render_template('guide/profile.html', user=user, gprofile=gprofile)

# ─── ADMIN ROUTES ─────────────────────────────────────────────────────────────
@app.route('/admin/dashboard')
@login_required('admin')
def admin_dashboard():
    db = get_db()
    total_students = db.execute("SELECT COUNT(*) as c FROM users WHERE role='student'").fetchone()['c']
    total_guides = db.execute("SELECT COUNT(*) as c FROM users WHERE role='guide'").fetchone()['c']
    active_projects = db.execute("SELECT COUNT(*) as c FROM student_profiles WHERE status='active'").fetchone()['c']
    pending_reviews = db.execute("SELECT COUNT(*) as c FROM documents WHERE status='pending'").fetchone()['c']
    total_docs = db.execute("SELECT COUNT(*) as c FROM documents").fetchone()['c']
    total_blocks = len(os.listdir(app.config['BLOCKCHAIN_FOLDER']))
    
    recent_students = db.execute("""
        SELECT u.name, u.email, sp.project_title, u.created_at FROM users u 
        JOIN student_profiles sp ON sp.user_id=u.id ORDER BY u.created_at DESC LIMIT 5
    """).fetchall()
    
    db.close()
    return render_template('admin/dashboard.html', total_students=total_students, total_guides=total_guides,
                           active_projects=active_projects, pending_reviews=pending_reviews,
                           total_docs=total_docs, total_blocks=total_blocks, recent_students=recent_students)

@app.route('/admin/users')
@login_required('admin')
def admin_users():
    db = get_db()
    students = db.execute("""
        SELECT u.*, sp.project_title, sp.progress, sp.status FROM users u 
        LEFT JOIN student_profiles sp ON sp.user_id=u.id WHERE u.role='student' ORDER BY u.created_at DESC
    """).fetchall()
    guides = db.execute("""
        SELECT u.*, gp.expertise_areas, gp.max_capacity, gp.current_students FROM users u 
        LEFT JOIN guide_profiles gp ON gp.user_id=u.id WHERE u.role='guide'
    """).fetchall()
    db.close()
    return render_template('admin/users.html', students=students, guides=guides)

@app.route('/admin/remove_user/<int:user_id>', methods=['POST'])
@login_required('admin')
def remove_user(user_id):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if user and user['role'] != 'admin':
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
        db.execute("DELETE FROM student_profiles WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM guide_profiles WHERE user_id=?", (user_id,))
        db.commit()
        flash(f'User {user["name"]} removed.', 'success')
    db.close()
    return redirect(url_for('admin_users'))

@app.route('/admin/allocation')
@login_required('admin')
def admin_allocation():
    db = get_db()
    unassigned = db.execute("""
        SELECT sp.*, u.name, u.email, u.department FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id WHERE sp.guide_id IS NULL
    """).fetchall()
    
    guides = db.execute("""
        SELECT u.id, u.name, u.email, u.department, gp.expertise_areas, gp.max_capacity, 
               gp.current_students, gp.available FROM users u 
        JOIN guide_profiles gp ON gp.user_id=u.id WHERE u.role='guide'
    """).fetchall()
    
    # Build allocation data with match scores
    allocation_data = []
    for s in unassigned:
        guide_scores = []
        for g in guides:
            score = get_guide_match_score(s['keywords'], g['expertise_areas'])
            slots = g['max_capacity'] - g['current_students']
            guide_scores.append({
                'id': g['id'], 'name': g['name'], 'expertise': g['expertise_areas'],
                'score': score, 'slots': slots, 'available': g['available']
            })
        guide_scores.sort(key=lambda x: x['score'], reverse=True)
        allocation_data.append({
            'student': dict(s), 'guide_scores': guide_scores
        })
    
    db.close()
    return render_template('admin/allocation.html', allocation_data=allocation_data, guides=guides)

@app.route('/admin/assign_guide', methods=['POST'])
@login_required('admin')
def assign_guide():
    db = get_db()
    student_id = int(request.form.get('student_id'))
    guide_id = int(request.form.get('guide_id'))
    db.execute("UPDATE student_profiles SET guide_id=? WHERE user_id=?", (guide_id, student_id))
    db.execute("UPDATE guide_profiles SET current_students=current_students+1 WHERE user_id=?", (guide_id,))
    db.execute("UPDATE guide_requests SET status='rejected' WHERE student_id=? AND status='pending'", (student_id,))
    db.commit()
    log_activity(student_id, 'Guide assigned by admin', f'Guide {guide_id}')
    flash('Guide assigned successfully!', 'success')
    db.close()
    return redirect(url_for('admin_allocation'))

@app.route('/admin/blockchain')
@login_required('admin')
def admin_blockchain():
    blocks = []
    block_dir = app.config['BLOCKCHAIN_FOLDER']
    block_files = sorted(os.listdir(block_dir))
    
    db = get_db()
    for bf in block_files:
        try:
            with open(os.path.join(block_dir, bf)) as f:
                block = json.load(f)
            student_name = None
            if 'data' in block and 'student_id' in block['data']:
                user = db.execute("SELECT name FROM users WHERE id=?", (block['data']['student_id'],)).fetchone()
                student_name = user['name'] if user else 'Unknown'
            blocks.append({'file': bf, 'block': block, 'student_name': student_name})
        except:
            pass
    db.close()
    return render_template('admin/blockchain.html', blocks=blocks)

@app.route('/admin/blockchain/view/<filename>')
@login_required('admin')
def view_block(filename):
    try:
        with open(os.path.join(app.config['BLOCKCHAIN_FOLDER'], filename)) as f:
            block = json.load(f)
        return jsonify(block)
    except:
        return jsonify({'error': 'Block not found'})

@app.route('/admin/blockchain/download/<filename>')
@login_required('admin')
def download_block(filename):
    path = os.path.join(app.config['BLOCKCHAIN_FOLDER'], filename)
    if os.path.exists(path):
        return send_file(path, as_attachment=True, download_name=filename)
    flash('Block not found.', 'error')
    return redirect(url_for('admin_blockchain'))

@app.route('/admin/analytics')
@login_required('admin')
def admin_analytics():
    db = get_db()
    
    students = db.execute("""
        SELECT sp.*, u.name, u.email, u.department FROM student_profiles sp 
        JOIN users u ON u.id=sp.user_id
    """).fetchall()
    
    dept_stats = {}
    for s in students:
        dept = s['department'] or 'Unknown'
        if dept not in dept_stats:
            dept_stats[dept] = {'count': 0, 'avg_progress': 0, 'total_progress': 0}
        dept_stats[dept]['count'] += 1
        dept_stats[dept]['total_progress'] += s['progress']
    for dept in dept_stats:
        c = dept_stats[dept]['count']
        dept_stats[dept]['avg_progress'] = round(dept_stats[dept]['total_progress'] / c, 1) if c else 0
    
    total_docs = db.execute("SELECT COUNT(*) as c FROM documents").fetchone()['c']
    approved_docs = db.execute("SELECT COUNT(*) as c FROM documents WHERE status='approved'").fetchone()['c']
    rejected_docs = db.execute("SELECT COUNT(*) as c FROM documents WHERE status='rejected'").fetchone()['c']
    completed = db.execute("SELECT COUNT(*) as c FROM student_profiles WHERE status='completed'").fetchone()['c']
    
    progress_dist = {'0-25': 0, '26-50': 0, '51-75': 0, '76-100': 0}
    for s in students:
        p = s['progress']
        if p <= 25: progress_dist['0-25'] += 1
        elif p <= 50: progress_dist['26-50'] += 1
        elif p <= 75: progress_dist['51-75'] += 1
        else: progress_dist['76-100'] += 1
    
    db.close()
    return render_template('admin/analytics.html', dept_stats=dept_stats, total_docs=total_docs,
                           approved_docs=approved_docs, rejected_docs=rejected_docs,
                           completed=completed, progress_dist=json.dumps(progress_dist),
                           dept_data=json.dumps([{'dept': k, 'count': v['count'], 'avg': v['avg_progress']} for k,v in dept_stats.items()]))

if __name__ == '__main__':
    app.run(debug=True, port=5000)

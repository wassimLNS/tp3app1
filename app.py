import hashlib
import io
import json
import math
import os
import re
import secrets
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from cryptography.exceptions import InvalidTag
from flask import Flask, g, jsonify, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException

from crypto_service import LocalKMS
from research import simulation, benchmark, security_experiments

BASE = Path(__file__).resolve().parent
PASSWORDS = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
DISEASES = {"E11":"Type 2 diabetes", "I10":"Hypertension", "J45":"Asthma", "J06":"Respiratory infection", "M54":"Back pain", "K21":"Reflux disease"}
DEMO_PASSWORD = "CryptHealth!2026"


def now(): return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def uid(): return str(uuid.uuid4())


def create_app(config=None):
    app = Flask(__name__, static_folder="static")
    app.config.update(DATABASE=str(BASE/"instance"/"crypthealth.sqlite3"), KMS_PATH=str(BASE/"instance"/"kms"/"root.key"), SEED_DEMO=True, COOKIE_SECURE=False, MAX_CONTENT_LENGTH=100_000)
    if config: app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    kms = LocalKMS(app.config["KMS_PATH"], app.config.get("KMS_ROOT"))
    app.extensions["kms"] = kms
    attempts=defaultdict(deque)

    def db():
        if "db" not in g:
            g.db=sqlite3.connect(app.config["DATABASE"], timeout=30)
            g.db.row_factory=sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close_db(error=None):
        if "db" in g: g.db.close()

    def audit(action,target="",hospital=None):
        db().execute("INSERT INTO audit(actor_id,action,target,hospital_id,created_at) VALUES (?,?,?,?,?)", (g.user["id"] if g.get("user") else None,action,target,hospital,now()))

    def fail(message,code=400):
        from werkzeug.exceptions import abort
        abort(code,description=message)

    def data():
        result=request.get_json(silent=True)
        if not isinstance(result,dict): fail("A JSON object is required.")
        return result

    def text(payload,key,limit=200,required=True):
        value=payload.get(key,"")
        if not isinstance(value,str) or len(value)>limit or (required and not value.strip()): fail(f"Provide a valid {key.replace('_',' ')} (up to {limit} characters).")
        return value.strip()

    def account(payload,role,hospital=None):
        name=text(payload,"name",100)
        email=text(payload,"email",150).lower()
        password=text(payload,"password",128)
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email): fail("Enter a valid email address.")
        if len(password)<12: fail("Use a password with at least 12 characters.")
        ident=uid()
        birth=text(payload,"birth_date",10,False)
        if birth:
            try:
                date=datetime.strptime(birth,"%Y-%m-%d").date()
                if date>datetime.now(timezone.utc).date() or date.year<1900: raise ValueError()
            except ValueError: fail("Enter a birth date between 1900 and today.")
        sex=text(payload,"sex",20,False)
        if sex not in ("","Female","Male","Other"): fail("Choose a valid sex.")
        try:
            db().execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(ident,name,email,PASSWORDS.hash(password),role,hospital,None,text(payload,"specialty",100,False),birth,sex,text(payload,"phone",30,False),now()))
        except sqlite3.IntegrityError: fail("An account with that email already exists.",409)
        return ident

    def public_user(row): return {k:v for k,v in dict(row).items() if k!="password_hash"}

    def require(*roles):
        if not g.user or g.user["role"] not in roles: fail("You do not have permission to do this.",403)

    def scope_sql(alias="r"):
        role=g.user["role"]
        if role=="ministry": return "1=1",[]
        if role=="wilaya": return f"{alias}.hospital_id IN (SELECT id FROM hospitals WHERE wilaya_id=?)",[g.user["wilaya_id"]]
        if role=="hospital": return f"{alias}.hospital_id=?",[g.user["hospital_id"]]
        if role=="doctor": return f"{alias}.doctor_id=?",[g.user["id"]]
        return f"{alias}.patient_id=?",[g.user["id"]]

    @app.before_request
    def authenticate():
        g.user=None
        g.csrf=None
        if not request.path.startswith("/api/"): return
        token=request.cookies.get("crypthealth_session","")
        if token:
            row=db().execute("SELECT u.*,s.csrf FROM sessions s JOIN users u ON u.id=s.user_id WHERE token_hash=? AND expires>?",(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
            if row:
                g.user=dict(row)
                g.csrf=g.user.pop("csrf")
        public=request.path in ("/api/login","/api/register","/api/config")
        if not public and not g.user: fail("Please sign in to continue.",401)
        if request.method not in ("GET","HEAD","OPTIONS"):
            origin=request.headers.get("Origin")
            if origin and origin!=request.host_url.rstrip("/"): fail("Request origin is not permitted.",403)
            if not public and not secrets.compare_digest(request.headers.get("X-CSRF-Token",""),g.csrf or ""): fail("Your session needs refreshing. Reload this page.",403)

    @app.after_request
    def headers(response):
        response.headers.update({"X-Content-Type-Options":"nosniff","Referrer-Policy":"same-origin","X-Frame-Options":"DENY","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        if request.path.startswith("/api/"): response.headers["Cache-Control"]="no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error): return jsonify(error=error.description),error.code

    @app.errorhandler(InvalidTag)
    def integrity_error(error):
        db().rollback()
        return jsonify(error="Integrity verification failed. This record cannot be opened."),409

    @app.get("/")
    def index(): return send_from_directory(app.static_folder,"index.html")

    @app.get("/api/config")
    def config_api():
        return jsonify(demo=app.config["SEED_DEMO"],hospitals=[dict(r) for r in db().execute("SELECT h.*,w.name AS wilaya FROM hospitals h JOIN wilayas w ON w.id=h.wilaya_id")],diseases=DISEASES)

    def establish(user):
        token=secrets.token_urlsafe(32)
        csrf=secrets.token_urlsafe(32)
        db().execute("DELETE FROM sessions WHERE expires<?",(time.time(),))
        db().execute("INSERT INTO sessions VALUES (?,?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),user["id"],csrf,time.time()+8*3600))
        db().commit()
        response=jsonify(user=public_user(user),csrf=csrf)
        response.set_cookie("crypthealth_session",token,httponly=True,secure=app.config["COOKIE_SECURE"],samesite="Strict",max_age=8*3600)
        return response

    @app.post("/api/login")
    def login():
        queue=attempts[request.remote_addr]
        while queue and queue[0]<time.time()-60: queue.popleft()
        if len(queue)>=12: fail("Too many sign-in attempts. Try again in a minute.",429)
        queue.append(time.time())
        body=data()
        email=text(body,"email",150).lower()
        password=text(body,"password",128)
        user=db().execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        try: PASSWORDS.verify(user["password_hash"] if user else dummy_hash,password)
        except VerificationError: fail("Email or password is incorrect.",401)
        if user is None: fail("Email or password is incorrect.",401)
        g.user=user
        audit("account.sign_in",user["id"],user["hospital_id"])
        return establish(user)

    @app.post("/api/register")
    def register():
        body=data()
        hospital=text(body,"hospital_id",100)
        if not db().execute("SELECT 1 FROM hospitals WHERE id=?",(hospital,)).fetchone(): fail("Choose an existing hospital.")
        ident=account(body,"doctor",hospital)
        audit("doctor.registered",ident,hospital)
        return establish(db().execute("SELECT * FROM users WHERE id=?",(ident,)).fetchone())

    @app.get("/api/me")
    def me(): return jsonify(user=public_user(g.user),csrf=g.csrf)

    @app.post("/api/logout")
    def logout():
        db().execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(request.cookies.get("crypthealth_session","").encode()).hexdigest(),))
        db().commit()
        response=jsonify(ok=True)
        response.delete_cookie("crypthealth_session")
        return response

    @app.get("/api/overview")
    def overview():
        where,args=scope_sql()
        rows=db().execute(f"SELECT r.id,r.created_at,r.status,r.patient_id,u.name AS patient_name,d.name AS doctor_name FROM records r JOIN users u ON u.id=r.patient_id JOIN users d ON d.id=r.doctor_id WHERE {where} ORDER BY r.created_at DESC LIMIT 6",args).fetchall()
        total=db().execute(f"SELECT COUNT(*) FROM records r WHERE {where}",args).fetchone()[0]
        patients=db().execute(f"SELECT COUNT(DISTINCT patient_id) FROM records r WHERE {where}",args).fetchone()[0]
        providers=db().execute(f"SELECT COUNT(DISTINCT doctor_id) FROM records r WHERE {where}",args).fetchone()[0]
        # Organizational roles receive aggregate metadata only, never patient identities.
        recent=[dict(r) for r in rows] if g.user["role"] in ("doctor","patient") else []
        if g.user["role"]=="doctor": patients=db().execute("SELECT COUNT(*) FROM relationships WHERE doctor_id=?",(g.user["id"],)).fetchone()[0]
        spent=db().execute("SELECT COALESCE(SUM(epsilon),0) FROM releases").fetchone()[0]
        return jsonify(records=total,patients=patients,providers=providers,recent=recent,budget_remaining=round(max(0,5-spent),2),encryption="AES-256-GCM",scope=g.user["role"],demo=app.config["SEED_DEMO"])

    @app.get("/api/patients")
    def patients():
        require("doctor")
        rows=db().execute("SELECT u.*, (SELECT COUNT(*) FROM records r WHERE r.patient_id=u.id AND r.doctor_id=?) AS record_count FROM users u JOIN relationships p ON p.patient_id=u.id WHERE p.doctor_id=? ORDER BY u.name",(g.user["id"],g.user["id"])).fetchall()
        return jsonify(patients=[public_user(r) for r in rows])

    @app.post("/api/patients")
    def create_patient():
        require("doctor")
        ident=account(data(),"patient")
        db().execute("INSERT INTO relationships VALUES (?,?)",(g.user["id"],ident))
        audit("patient.created",ident,g.user["hospital_id"])
        db().commit()
        return jsonify(id=ident),201

    @app.post("/api/patients/link")
    def link_patient():
        require("doctor")
        ident=text(data(),"patient_id",100)
        if not db().execute("SELECT 1 FROM users WHERE id=? AND role='patient'",(ident,)).fetchone(): fail("No patient has that identifier.",404)
        db().execute("INSERT OR IGNORE INTO relationships VALUES (?,?)",(g.user["id"],ident))
        audit("patient.linked",ident,g.user["hospital_id"])
        db().commit()
        return jsonify(ok=True)

    @app.get("/api/records")
    def records():
        require("doctor","patient")
        where,args=scope_sql()
        if request.args.get("patient"):
            where+=" AND r.patient_id=?"
            args.append(request.args["patient"])
        if request.args.get("code"):
            code=request.args["code"].upper()
            if code not in DISEASES: fail("Choose a supported disease code.")
            where+=" AND r.disease_token=?"
            args.append(kms.token("disease",code))
        rows=db().execute(f"SELECT r.id,r.patient_id,r.doctor_id,r.created_at,r.status,r.version,u.name AS patient_name,d.name AS doctor_name,h.name AS hospital_name FROM records r JOIN users u ON u.id=r.patient_id JOIN users d ON d.id=r.doctor_id JOIN hospitals h ON h.id=r.hospital_id WHERE {where} ORDER BY r.created_at DESC",args).fetchall()
        return jsonify(records=[dict(r) for r in rows])

    @app.get("/api/records/<ident>")
    def record(ident):
        require("doctor","patient")
        where,args=scope_sql()
        row=db().execute(f"SELECT r.* FROM records r WHERE r.id=? AND {where}",[ident]+args).fetchone()
        if row is None: fail("Record not found.",404)
        clinical=kms.decrypt(db(),row)
        audit("record.opened",ident,row["hospital_id"])
        db().commit()
        return jsonify(id=ident,clinical=clinical,algorithm="AES-256-GCM",integrity="verified",ciphertext=row["ciphertext"],version=row["version"])

    def save_record(doctor,patient,body,request_id):
        record={"id":uid(),"doctor_id":doctor["id"],"patient_id":patient,"hospital_id":doctor["hospital_id"],"created_at":now(),"version":2,"status":body["status"],"disease_token":kms.token("disease",body["code"]),"medicine_token":kms.token("medicine",body["treatment"])}
        ciphertext,wrapped=kms.encrypt(db(),record,{k:body[k] for k in ("diagnosis","treatment","notes","code")})
        db().execute("INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(record["id"],patient,doctor["id"],doctor["hospital_id"],record["created_at"],body["status"],2,ciphertext,wrapped,record["disease_token"],record["medicine_token"],request_id))
        return record["id"]

    @app.post("/api/records")
    def create_record():
        require("doctor")
        body=data()
        patient=text(body,"patient_id",100)
        request_id=text(body,"request_id",100)
        if not db().execute("SELECT 1 FROM relationships WHERE doctor_id=? AND patient_id=?",(g.user["id"],patient)).fetchone(): fail("Add this patient to your care first.",403)
        previous=db().execute("SELECT id FROM records WHERE doctor_id=? AND request_id=?",(g.user["id"],request_id)).fetchone()
        if previous: return jsonify(id=previous[0],replayed=True),200
        clean={k:text(body,k,4000,k!="notes") for k in ("diagnosis","treatment","notes")}
        clean["code"]=text(body,"code",10).upper()
        clean["status"]=text(body,"status",30)
        if clean["code"] not in DISEASES or clean["status"] not in ("Active","Follow-up","Resolved"): fail("Choose a supported diagnosis code and record status.")
        try:
            db().execute("BEGIN IMMEDIATE")
            ident=save_record(g.user,patient,clean,request_id)
            audit("record.created",ident,g.user["hospital_id"])
            db().commit()
        except sqlite3.IntegrityError:
            db().rollback()
            previous=db().execute("SELECT id FROM records WHERE doctor_id=? AND request_id=?",(g.user["id"],request_id)).fetchone()
            if previous: return jsonify(id=previous[0],replayed=True),200
            raise
        return jsonify(id=ident),201

    @app.get("/api/analytics")
    def analytics():
        require("hospital","wilaya","ministry")
        scope=g.user["role"]+":"+(g.user["hospital_id"] or g.user["wilaya_id"] or "national")
        rows=db().execute("SELECT * FROM releases WHERE scope=? ORDER BY created_at DESC",(scope,)).fetchall()
        spent=db().execute("SELECT COALESCE(SUM(epsilon),0) FROM releases").fetchone()[0]
        return jsonify(releases=[dict(r) for r in rows],budget_total=5,budget_spent=round(spent,3),scope=scope)

    @app.post("/api/analytics/release")
    def release():
        require("hospital","wilaya","ministry")
        body=data()
        code=text(body,"code",10).upper()
        eps=body.get("epsilon")
        if code not in DISEASES or isinstance(eps,bool) or eps not in (.1,.25,.5,1): fail("Choose a supported code and epsilon (0.1, 0.25, 0.5 or 1).")
        scope=g.user["role"]+":"+(g.user["hospital_id"] or g.user["wilaya_id"] or "national")
        where,args=scope_sql()
        # Serialize budget checks, query, and ledger insert across simultaneous requests.
        db().execute("BEGIN IMMEDIATE")
        revision=db().execute("SELECT COUNT(*) FROM records").fetchone()[0]
        cache=f"{scope}|{code}|{eps}|{revision}"
        existing=db().execute("SELECT * FROM releases WHERE cache_key=?",(cache,)).fetchone()
        if existing:
            db().rollback()
            return jsonify(release=dict(existing),cached=True)
        spent=db().execute("SELECT COALESCE(SUM(epsilon),0) FROM releases").fetchone()[0]
        if spent+eps>5+1e-9:
            db().rollback()
            fail("The shared privacy budget is exhausted. No new answer was released.",409)
        count=db().execute(f"SELECT COUNT(DISTINCT patient_id) FROM records r WHERE {where} AND disease_token=?",args+[kms.token("disease",code)]).fetchone()[0]
        # SystemRandom provides independent CSPRNG draws; one person contributes at most one.
        u=(secrets.randbits(53)+.5)/(2**53)-.5
        noise=-math.copysign(1,u)*math.log1p(-2*abs(u))/eps
        noisy=max(0,round(count+noise))
        ident=uid()
        db().execute("INSERT INTO releases VALUES (?,?,?,?,?,?,?)",(ident,cache,scope,code,eps,noisy,now()))
        audit("statistics.released",ident,g.user["hospital_id"])
        db().commit()
        return jsonify(release=dict(db().execute("SELECT * FROM releases WHERE id=?",(ident,)).fetchone()),cached=False),201

    @app.get("/api/security")
    def security():
        require("hospital","wilaya","ministry")
        where,args=scope_sql("a")
        if g.user["role"]=="wilaya": where="a.hospital_id IN (SELECT id FROM hospitals WHERE wilaya_id=?)"
        logs=db().execute(f"SELECT a.id,a.action,a.target,a.created_at,u.name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id WHERE {where} ORDER BY a.id DESC LIMIT 50",args).fetchall()
        zwhere="1=1" if g.user["role"]=="ministry" else "h.wilaya_id=?" if g.user["role"]=="wilaya" else "h.id=?"
        zargs=[] if g.user["role"]=="ministry" else [g.user["wilaya_id"] or g.user["hospital_id"]]
        zones=db().execute(f"SELECT z.id,z.version,h.name,(SELECT COUNT(*) FROM records r WHERE r.hospital_id=h.id) AS records FROM zones z JOIN hospitals h ON h.id=z.id WHERE {zwhere}",zargs).fetchall()
        return jsonify(audit=[dict(r) for r in logs],zones=[dict(r) for r in zones],provider="Local development KMS",root_storage="Separate local file or CRYPTHEALTH_KMS_ROOT environment variable")

    @app.post("/api/security/rotate")
    def rotate():
        require("ministry")
        zone=text(data(),"zone",100)
        if not db().execute("SELECT 1 FROM zones WHERE id=?",(zone,)).fetchone(): fail("Encryption zone not found.",404)
        db().execute("BEGIN IMMEDIATE")
        result=kms.rotate(db(),zone)
        audit("zone.rotated",zone,zone)
        db().commit()
        return jsonify(**result)

    @app.get("/api/lab")
    def lab_history():
        require("doctor","hospital","wilaya","ministry")
        rows=db().execute("SELECT * FROM experiments WHERE user_id=? ORDER BY created_at DESC LIMIT 20",(g.user["id"],)).fetchall()
        return jsonify(experiments=[{**dict(r),"result":json.loads(r["result"])} for r in rows],spark_available=__import__("importlib.util").util.find_spec("pyspark") is not None)

    @app.post("/api/lab/<kind>")
    def lab_run(kind):
        require("doctor","hospital","wilaya","ministry")
        body=data()
        ident=uid()
        if kind=="generate":
            n=body.get("records",10000)
            seed=body.get("seed",42)
            distribution=body.get("distribution","zipf")
            values=body.get("values","lognormal")
            if type(n) is not int or not 100<=n<=100000 or type(seed) is not int or not 0<=seed<2**32 or distribution not in ("zipf","uniform") or values not in ("lognormal","normal","uniform"): fail("Use 100–100,000 records, a valid seed and supported distributions.")
            result,parquet=simulation(n,seed,distribution,values)
            folder=Path(app.config["DATABASE"]).parent/"results"
            folder.mkdir(exist_ok=True)
            (folder/(ident+".parquet")).write_bytes(parquet)
            result["download"]="/api/lab/"+ident+"/parquet"
        elif kind=="benchmark": result=benchmark()
        elif kind=="attacks": result=security_experiments()
        else: fail("Unknown experiment.",404)
        db().execute("INSERT INTO experiments VALUES (?,?,?,?,?)",(ident,g.user["id"],kind,json.dumps(result),now()))
        audit("experiment."+kind,ident,g.user["hospital_id"])
        db().commit()
        return jsonify(id=ident,kind=kind,result=result)

    @app.get("/api/lab/<ident>/<format>")
    def lab_download(ident,format):
        require("doctor","hospital","wilaya","ministry")
        row=db().execute("SELECT * FROM experiments WHERE id=? AND user_id=?",(ident,g.user["id"])).fetchone()
        if not row: fail("Experiment not found.",404)
        if format=="json": return send_file(io.BytesIO(row["result"].encode()),mimetype="application/json",as_attachment=True,download_name=f"crypthealth-{row['kind']}-{ident}.json")
        if format=="parquet" and row["kind"]=="generate": return send_file(Path(app.config["DATABASE"]).parent/"results"/(ident+".parquet"),as_attachment=True,download_name="crypthealth-synthetic.parquet")
        fail("This export format is not available.",404)

    with app.app_context():
        db().executescript((BASE/"schema.sql").read_text())
        # Organizations are operational metadata, not patient data.
        for wid,name in [("16","Algiers"),("31","Oran"),("25","Constantine")]: db().execute("INSERT OR IGNORE INTO wilayas VALUES (?,?)",(wid,name))
        for hid,name,wid in [("chu-mustapha","Mustapha Pacha University Hospital","16"),("chu-oran","Oran University Hospital","31"),("chu-constantine","Ben Badis University Hospital","25")]: db().execute("INSERT OR IGNORE INTO hospitals VALUES (?,?,?)",(hid,name,wid))
        dummy_hash=PASSWORDS.hash(secrets.token_urlsafe(32))
        if app.config["SEED_DEMO"] and not db().execute("SELECT 1 FROM users").fetchone():
            hashed=PASSWORDS.hash(DEMO_PASSWORD)
            users=[("doctor-sara","Dr. Sara Benali","sara@crypthealth.demo","doctor","chu-mustapha",None,"Internal medicine"),("doctor-yacine","Dr. Yacine Amrani","yacine@crypthealth.demo","doctor","chu-oran",None,"Cardiology"),("doctor-lina","Dr. Lina Haddad","lina@crypthealth.demo","doctor","chu-constantine",None,"Pulmonology"),("ministry-demo","Ministry Delegate","ministry@crypthealth.demo","ministry",None,None,""),("hospital-demo","Hospital Director","hospital@crypthealth.demo","hospital","chu-mustapha",None,""),("wilaya-demo","Algiers Health Authority","wilaya@crypthealth.demo","wilaya",None,"16","")]
            for ident,name,email,role,hospital,wilaya,specialty in users:
                db().execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(ident,name,email,hashed,role,hospital,wilaya,specialty,"","","",now()))
            names=["Amina Mansouri","Karim Belkacem","Nadia Saidi","Omar Boudiaf","Yasmine Khelifi","Riad Hamidi","Lamia Ziani","Adel Bouzid","Salima Rahmani","Anis Cherif","Leila Abbassi","Mehdi Touati","Samira Brahimi","Walid Merabet","Ines Djabri","Sofiane Larbi","Meriem Kaci","Nabil Ferhat"]
            for i,name in enumerate(names):
                patient=f"patient-{i+1:03d}"
                email="amina@crypthealth.demo" if i==0 else f"patient{i+1}@crypthealth.demo"
                db().execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(patient,name,email,hashed,"patient",None,None,"",f"{1972+i}-04-12","Female" if i%2==0 else "Male","",now()))
                doctor=db().execute("SELECT * FROM users WHERE id=?",(users[i%3][0],)).fetchone()
                db().execute("INSERT INTO relationships VALUES (?,?)",(doctor["id"],patient))
                for j in range(1+(i%3==0)):
                    code=list(DISEASES)[(i+j)%6]
                    save_record(doctor,patient,{"diagnosis":DISEASES[code]+" — synthetic example", "treatment":"Demonstration care plan; no clinical advice.","notes":"Fictional patient and encounter for project evaluation.","code":code,"status":"Follow-up" if j else "Active"},f"seed-{i}-{j}")
            # One patient, several doctors, distinct record keys and access boundaries.
            doctor=db().execute("SELECT * FROM users WHERE id='doctor-yacine'").fetchone()
            db().execute("INSERT INTO relationships VALUES (?,?)",(doctor["id"],"patient-001"))
            save_record(doctor,"patient-001",{"diagnosis":"Hypertension — synthetic example","treatment":"Demonstration follow-up plan.","notes":"Second doctor example; fictional encounter.","code":"I10","status":"Active"},"seed-multi")
        # Upgrade early development envelopes, authenticating their blind indexes as well.
        for legacy in db().execute("SELECT * FROM records WHERE version=1").fetchall():
            clinical=kms.decrypt(db(),legacy)
            updated={**dict(legacy),"version":2}
            ciphertext,wrapped=kms.encrypt(db(),updated,clinical)
            db().execute("UPDATE records SET version=2,ciphertext=?,wrapped_key=? WHERE id=?",(ciphertext,wrapped,legacy["id"]))
        db().commit()
    return app


if __name__=="__main__":
    app=create_app({"SEED_DEMO":os.environ.get("CRYPTHEALTH_DEMO","1")=="1", "COOKIE_SECURE":os.environ.get("CRYPTHEALTH_HTTPS","0")=="1"})
    print("CryptHealth: http://127.0.0.1:5000 (local development; synthetic data)")
    app.run(host="127.0.0.1",port=5000,debug=False)

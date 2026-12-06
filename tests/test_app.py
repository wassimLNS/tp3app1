import base64
import io
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pyarrow.parquet as pq
import pytest
from app import create_app, DEMO_PASSWORD


@pytest.fixture
def application(tmp_path):
    return create_app({"TESTING":True,"DATABASE":str(tmp_path/"health.db"),"KMS_PATH":str(tmp_path/"kms"/"root.key")})


def login(application, name="sara"):
    client=application.test_client()
    result=client.post('/api/login',json={"email":name+"@crypthealth.demo","password":DEMO_PASSWORD})
    assert result.status_code==200
    return client,{"X-CSRF-Token":result.json['csrf']}


def connect(application):
    db=sqlite3.connect(application.config['DATABASE'])
    db.row_factory=sqlite3.Row
    return db


def record_body(**overrides):
    return {"patient_id":"patient-001","request_id":"test-submit-1","diagnosis":"Private diagnostic finding Ω","treatment":"Private treatment example","notes":"Sensitive test notes","code":"E11","status":"Active",**overrides}


def test_session_csrf_and_login_errors(application):
    c=application.test_client()
    assert c.get('/api/records').status_code==401
    assert c.post('/api/login',json={"email":"unknown@crypthealth.demo","password":"wrong"}).status_code==401
    c,h=login(application)
    assert c.post('/api/records',json=record_body()).status_code==403
    assert c.post('/api/records',json=record_body(),headers={**h,'Origin':'https://evil.invalid'}).status_code==403
    assert 'HttpOnly' in c.post('/api/login',json={"email":"sara@crypthealth.demo","password":DEMO_PASSWORD}).headers['Set-Cookie']
    h={'X-CSRF-Token':c.get('/api/me').json['csrf']}
    assert c.post('/api/logout',json={},headers=h).status_code==200
    assert c.get('/api/records').status_code==401


def test_encryption_at_rest_idempotency_and_same_day(application):
    c,h=login(application)
    result=c.post('/api/records',json=record_body(),headers=h)
    assert result.status_code==201
    ident=result.json['id']
    assert c.get('/api/records/'+ident).json['clinical']['diagnosis']=='Private diagnostic finding Ω'
    with connect(application) as db:
        row=db.execute('SELECT * FROM records WHERE id=?',(ident,)).fetchone()
        assert row['version']==2
        assert len(bytes.fromhex(row['disease_token']))==16
        assert b'Private' not in base64.b64decode(row['ciphertext'])
        assert 'Private' not in json.dumps(dict(row))
        assert '$argon2id$' in db.execute("SELECT password_hash FROM users WHERE id='doctor-sara'").fetchone()[0]
    replay=c.post('/api/records',json=record_body(),headers=h)
    assert replay.status_code==200 and replay.json['id']==ident and replay.json['replayed']
    second=c.post('/api/records',json=record_body(request_id='test-submit-2'),headers=h)
    assert second.status_code==201 and second.json['id']!=ident
    assert len(c.get('/api/records?code=E11').json['records'])>=2


def test_doctor_patient_organizational_boundaries(application):
    doctor,h=login(application)
    patient,_=login(application,'amina')
    ministry,mh=login(application,'ministry')
    patient_records=patient.get('/api/records').json['records']
    assert len({r['doctor_id'] for r in patient_records})==2
    other=next(r for r in patient_records if r['doctor_id']=='doctor-yacine')
    assert doctor.get('/api/records/'+other['id']).status_code==404
    assert patient.get('/api/records/'+other['id']).status_code==200
    assert ministry.get('/api/records').status_code==403
    assert ministry.get('/api/records/'+other['id']).status_code==403
    assert ministry.get('/api/overview').json['recent']==[]
    assert doctor.get('/api/analytics').status_code==403
    assert patient.get('/api/lab').status_code==403
    assert patient.post('/api/records',json=record_body(),headers={'X-CSRF-Token':patient.get('/api/me').json['csrf']}).status_code==403
    assert doctor.post('/api/records',json=record_body(patient_id='patient-002'),headers=h).status_code==403
    # Linking is an explicit enrollment operation; it does not grant old clinical access.
    assert doctor.post('/api/patients/link',json={'patient_id':'patient-001'},headers=h).status_code==200
    assert doctor.get('/api/records/'+other['id']).status_code==404


@pytest.mark.parametrize('column,value',[('status','Resolved'),('patient_id','patient-004'),('doctor_id','doctor-yacine'),('created_at','2000-01-01'),('disease_token','a'*32),('medicine_token','b'*32),('ciphertext','A'*100)])
def test_tampering_rejected_without_plaintext(application,column,value):
    c,h=login(application)
    ident=c.post('/api/records',json=record_body(),headers=h).json['id']
    with connect(application) as db:
        # Column names are controlled by this fixed test parametrization.
        db.execute(f'UPDATE records SET {column}=? WHERE id=?',(value,ident))
    result=c.get('/api/records/'+ident)
    assert result.status_code in (404,409)
    assert 'clinical' not in result.json
    assert 'Private' not in result.get_data(as_text=True)


def test_zone_rotation_preserves_ciphertext_and_decryption(application):
    doctor,_=login(application)
    admin,h=login(application,'ministry')
    record=doctor.get('/api/records').json['records'][0]['id']
    before=doctor.get('/api/records/'+record).json
    with connect(application) as db: wrapped=db.execute('SELECT wrapped_key FROM records WHERE id=?',(record,)).fetchone()[0]
    result=admin.post('/api/security/rotate',json={'zone':'chu-mustapha'},headers=h)
    assert result.status_code==200 and result.json['version']==2
    after=doctor.get('/api/records/'+record).json
    assert before['clinical']==after['clinical'] and before['ciphertext']==after['ciphertext']
    with connect(application) as db: assert wrapped!=db.execute('SELECT wrapped_key FROM records WHERE id=?',(record,)).fetchone()[0]
    hospital,hh=login(application,'hospital')
    assert hospital.post('/api/security/rotate',json={'zone':'chu-mustapha'},headers=hh).status_code==403
    assert all(z['id']=='chu-mustapha' for z in hospital.get('/api/security').json['zones'])


def test_dp_cache_budget_and_person_contribution(application):
    c,h=login(application,'ministry')
    first=c.post('/api/analytics/release',json={'code':'E11','epsilon':1},headers=h)
    second=c.post('/api/analytics/release',json={'code':'E11','epsilon':1},headers=h)
    assert first.status_code==201 and second.json['cached']
    assert first.json['release']['noisy_count']==second.json['release']['noisy_count']
    assert 'true_count' not in first.get_data(as_text=True)
    assert c.get('/api/analytics').json['budget_spent']==1
    for code in ['I10','J45','J06','M54']:
        assert c.post('/api/analytics/release',json={'code':code,'epsilon':1},headers=h).status_code==201
    assert c.post('/api/analytics/release',json={'code':'K21','epsilon':.1},headers=h).status_code==409
    assert c.post('/api/analytics/release',json={'code':'E11','epsilon':1},headers=h).json['cached']
    assert c.post('/api/analytics/release',json={'code':'E11','epsilon':-1},headers=h).status_code==400


def test_concurrent_releases_cannot_overspend(application):
    c,h=login(application,'ministry')
    for code in ['E11','I10','J45','J06']:
        c.post('/api/analytics/release',json={'code':code,'epsilon':1},headers=h)
    c.post('/api/analytics/release',json={'code':'M54','epsilon':.5},headers=h)
    one,oh=login(application,'ministry')
    two,th=login(application,'ministry')
    with ThreadPoolExecutor(max_workers=2) as executor:
        a=executor.submit(one.post,'/api/analytics/release',json={'code':'K21','epsilon':.5},headers=oh)
        b=executor.submit(two.post,'/api/analytics/release',json={'code':'E11','epsilon':.5},headers=th)
        assert sorted([a.result().status_code,b.result().status_code])==[201,409]
    assert c.get('/api/analytics').json['budget_spent']==5


def test_register_patient_link_export_and_validation(application):
    c,h=login(application)
    p=c.post('/api/patients',json={'name':'Fictional Patient','email':'test@example.invalid','password':'long-test-password','birth_date':'1996-03-12','sex':'Other'},headers=h)
    assert p.status_code==201
    patient=application.test_client()
    assert patient.post('/api/login',json={'email':'test@example.invalid','password':'long-test-password'}).status_code==200
    assert patient.get('/api/me').json['user']['id']==p.json['id']
    assert c.post('/api/patients',json={'name':'Invalid','email':'test2@example.invalid','password':'short'},headers=h).status_code==400
    e=c.post('/api/lab/generate',json={'records':1000,'seed':42},headers=h)
    assert e.status_code==200
    ident=e.json['id']
    parquet=c.get('/api/lab/'+ident+'/parquet')
    assert pq.read_table(io.BytesIO(parquet.data)).num_rows==1000
    other,_=login(application,'yacine')
    assert other.get('/api/lab/'+ident+'/parquet').status_code==404
    assert c.post('/api/lab/generate',json={'records':10000000},headers=h).status_code==400
    assert c.get('/').status_code==200
    assert "script-src 'self'" in c.get('/').headers['Content-Security-Policy']


def test_no_demo_mode_contains_no_accounts(tmp_path):
    app=create_app({'TESTING':True,'DATABASE':str(tmp_path/'empty.db'),'KMS_PATH':str(tmp_path/'root.key'),'SEED_DEMO':False})
    with connect(app) as db: assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0]==0
    c=app.test_client()
    response=c.post('/api/register',json={'name':'New Doctor','email':'new@example.invalid','password':'A-long-test-password','hospital_id':'chu-mustapha'})
    assert response.status_code==200 and response.json['user']['role']=='doctor'

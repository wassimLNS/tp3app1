import base64
import io
import json
import secrets
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from app import create_app, DEMO_PASSWORD


@pytest.fixture
def application(tmp_path):
    return create_app({"TESTING":True,"DATABASE":str(tmp_path/"health.db")})


def login(application,name="sara"):
    client=application.test_client()
    result=client.post('/api/login',json={"email":name+"@crypthealth.demo","password":DEMO_PASSWORD})
    assert result.status_code==200
    return client,{"X-CSRF-Token":result.json['csrf']}


def connect(application):
    db=sqlite3.connect(application.config['DATABASE']);db.row_factory=sqlite3.Row
    return db


def client_crypto(**body):
    result=subprocess.run(['node','tests/crypto_driver.mjs'],input=json.dumps(body),text=True,encoding='utf-8',capture_output=True,check=True)
    return json.loads(result.stdout)


def save(c,h,secret,patient='patient-001',request_id='test-submit-1'):
    p=c.post('/api/records/prepare',json={'patient_id':patient,'status':'Active','request_id':request_id},headers=h)
    assert p.status_code==200
    metadata=p.json['record']
    encrypted=client_crypto(action='encrypt',secret=secret,doctorId=metadata['doctor_id'],patientId=patient,metadata=metadata,clinical={'diagnosis':'Private finding Ω','treatment':'Fictional care','notes':'','code':'E11'})
    body={k:encrypted[k] for k in ('id','ciphertext','disease_token','medicine_token')}
    r=c.post('/api/records',json=body,headers=h)
    assert r.status_code==201
    return encrypted,body


def test_browser_crypto():
    r=subprocess.run(['node','tests/test_client_crypto.mjs'],capture_output=True,text=True)
    assert r.returncode==0,r.stderr


def test_session_csrf_origin(application):
    c=application.test_client()
    assert c.get('/api/records').status_code==401
    assert c.post('/api/login',json={'email':'none@example.invalid','password':'wrong'}).status_code==401
    c,h=login(application)
    b={'patient_id':'patient-001','status':'Active','request_id':'one'}
    assert c.post('/api/records/prepare',json=b).status_code==403
    assert c.post('/api/records/prepare',json=b,headers={**h,'Origin':'https://evil.invalid'}).status_code==403
    assert c.post('/api/logout',json={},headers=h).status_code==200
    assert c.get('/api/records').status_code==401


def test_keys_and_plaintext_stay_off_server(application):
    c,h=login(application);secret=secrets.token_hex(32)
    encrypted,body=save(c,h,secret)
    fetched=c.get('/api/records/'+encrypted['id']).json
    assert set(fetched)=={'record'}
    assert not any(k in fetched['record'] for k in ('clinical','key','wrapped_key'))
    assert 'Private finding' not in json.dumps(fetched)
    assert client_crypto(action='decrypt',secret=secret,doctorId='doctor-sara',patientId='patient-001',record=fetched['record'])['diagnosis']=='Private finding Ω'
    with connect(application) as db:
        row=db.execute('SELECT * FROM records WHERE id=?',(encrypted['id'],)).fetchone()
        assert row['wrapped_key']=='' and row['version']==3
        assert len(bytes.fromhex(row['disease_token']))==16
        assert 'Private finding' not in json.dumps(dict(row))
        assert '$argon2id$' in db.execute("SELECT password_hash FROM users WHERE id='doctor-sara'").fetchone()[0]
    assert 'kms' not in application.extensions
    assert not (Path(application.config['DATABASE']).parent/'kms').exists()
    assert c.post('/api/records',json={**body,'key':secret},headers=h).status_code==400
    assert c.post('/api/records',json={'diagnosis':'cleartext'},headers=h).status_code==400
    assert c.post('/api/records/prepare',json={'patient_id':'patient-001','status':'Active','request_id':'secret','doctor_secret':secret},headers=h).status_code==400


def test_only_doctor_creates_and_both_can_decrypt(application):
    sara,sh=login(application);yacine,yh=login(application,'yacine');patient,ph=login(application,'amina')
    one,_=save(sara,sh,secrets.token_hex(32))
    secret=secrets.token_hex(32);two,_=save(yacine,yh,secret)
    assert sara.get('/api/records/'+two['id']).status_code==404
    assert patient.get('/api/records/'+two['id']).status_code==200
    pair=client_crypto(action='share',secret=secret,doctorId='doctor-yacine',patientId='patient-001')['pairKey']
    assert client_crypto(action='decrypt',patientKey=pair,record=patient.get('/api/records/'+two['id']).json['record'])['code']=='E11'
    assert patient.post('/api/records/prepare',json={},headers=ph).status_code==403
    assert patient.post('/api/records',json={},headers=ph).status_code==403
    for role in ('hospital','wilaya','ministry'):
        org,oh=login(application,role)
        assert org.get('/api/records/'+one['id']).status_code==403
        assert org.post('/api/records/prepare',json={},headers=oh).status_code==403
        assert org.get('/api/overview').json['recent']==[]
        assert org.post('/api/security/rotate',json={'zone':'chu-mustapha'},headers=oh).status_code==409
    assert sara.post('/api/records/prepare',json={'patient_id':'patient-002','status':'Active','request_id':'other'},headers=sh).status_code==403


def test_idempotency_and_multiple_same_day_records(application):
    c,h=login(application);secret=secrets.token_hex(32)
    r,body=save(c,h,secret)
    assert c.post('/api/records',json=body,headers=h).json['replayed']
    changed={**body,'medicine_token':'b'*32}
    assert c.post('/api/records',json=changed,headers=h).status_code==409
    second,_=save(c,h,secret,request_id='second')
    assert r['id']!=second['id']
    assert len(c.get('/api/records').json['records'])==2
    assert c.get('/api/records?code=E11').status_code==400
    assert c.get('/api/records?token='+r['disease_token']).json['records'][0]['id'] in (r['id'],second['id'])


def test_metadata_and_client_ciphertext_not_rewritten(application):
    c,h=login(application);r,body=save(c,h,secrets.token_hex(32))
    with connect(application) as db:
        before=dict(db.execute('SELECT * FROM records WHERE id=?',(r['id'],)).fetchone())
    after=c.get('/api/records/'+r['id']).json['record']
    for k in after:assert after[k]==before[k]
    assert after['ciphertext']==body['ciphertext']


def test_preparation_binding_and_expiration(application):
    c,h=login(application)
    b={'patient_id':'patient-001','status':'Active','request_id':'one'}
    ident=c.post('/api/records/prepare',json=b,headers=h).json['record']['id']
    assert c.post('/api/records/prepare',json=b,headers=h).json['record']['id']==ident
    assert c.post('/api/records/prepare',json={**b,'status':'Resolved'},headers=h).status_code==409
    with connect(application) as db:db.execute('UPDATE preparations SET expires=0 WHERE id=?',(ident,))
    assert c.post('/api/records',json={'id':ident,'ciphertext':base64.b64encode(b'x'*40).decode(),'disease_token':'a'*32,'medicine_token':'b'*32},headers=h).status_code==409


def test_privacy_cache_exhaustion_and_disease_queries_disabled(application):
    c,h=login(application,'ministry')
    assert c.post('/api/analytics/release',json={'code':'E11','epsilon':1},headers=h).status_code==400
    for eps in (1,.5,.25,.1):
        first=c.post('/api/analytics/release',json={'code':'ALL','epsilon':eps},headers=h)
        second=c.post('/api/analytics/release',json={'code':'ALL','epsilon':eps},headers=h)
        assert first.status_code==201 and second.json['cached']
        assert first.json['release']['noisy_count']==second.json['release']['noisy_count']
    assert c.get('/api/analytics').json['budget_spent']==1.85
    with connect(application) as db:db.execute("INSERT INTO releases VALUES ('spent','spent','other','ALL',3.15,0,'2026')")
    hospital,hh=login(application,'hospital')
    assert hospital.post('/api/analytics/release',json={'code':'ALL','epsilon':.1},headers=hh).status_code==409


def test_concurrent_releases_share_budget(application):
    c,h=login(application,'ministry')
    with connect(application) as db:db.execute("INSERT INTO releases VALUES ('spent','spent','other','ALL',4.5,0,'2026')")
    other,oh=login(application,'hospital')
    with ThreadPoolExecutor(max_workers=2) as ex:
        a=ex.submit(c.post,'/api/analytics/release',json={'code':'ALL','epsilon':.5},headers=h)
        b=ex.submit(other.post,'/api/analytics/release',json={'code':'ALL','epsilon':.5},headers=oh)
        assert sorted([a.result().status_code,b.result().status_code])==[201,409]


def test_patient_registration_lab_export_and_access(application):
    c,h=login(application)
    p=c.post('/api/patients',json={'name':'Fictional Patient','email':'test@example.invalid','password':'long-test-password'},headers=h)
    assert p.status_code==201
    e=c.post('/api/lab/generate',json={'records':1000,'seed':42},headers=h)
    assert e.status_code==200
    ident=e.json['id'];parquet=c.get('/api/lab/'+ident+'/parquet')
    assert pq.read_table(io.BytesIO(parquet.data)).num_rows==1000
    other,_=login(application,'yacine')
    assert other.get('/api/lab/'+ident+'/parquet').status_code==404
    assert c.get('/').status_code==200
    assert "script-src 'self'" in c.get('/').headers['Content-Security-Policy']


def test_legacy_records_preserved_without_loading_old_keys(application):
    with connect(application) as db:
        db.execute("INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",('legacy','patient-001','doctor-sara','chu-mustapha','2026','Active',2,'old-ciphertext','old-wrapped-material','a'*32,'b'*32,'old-request'))
    c,_=login(application)
    r=c.get('/api/records/legacy')
    assert r.status_code==409 and 'migration' in r.json['error']
    create_app({'TESTING':True,'DATABASE':application.config['DATABASE']})
    with connect(application) as db:assert db.execute("SELECT ciphertext FROM records WHERE id='legacy'").fetchone()[0]=='old-ciphertext'


def test_no_demo_accounts_and_doctor_registration(tmp_path):
    app=create_app({'TESTING':True,'DATABASE':str(tmp_path/'empty.db'),'SEED_DEMO':False})
    with connect(app) as db:assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0]==0
    c=app.test_client();r=c.post('/api/register',json={'name':'New Doctor','email':'new@example.invalid','password':'A-long-test-password','hospital_id':'chu-mustapha'})
    assert r.status_code==200 and r.json['user']['role']=='doctor'


def test_concurrent_preparations_are_idempotent(application):
    first,h=login(application)
    second,other=login(application)
    body={'patient_id':'patient-001','status':'Active','request_id':'concurrent'}
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(first.post,'/api/records/prepare',json=body,headers=h)
        b=pool.submit(second.post,'/api/records/prepare',json=body,headers=other)
        one,two=a.result(),b.result()
    assert one.status_code==two.status_code==200
    assert one.json['record']['id']==two.json['record']['id']


def test_valid_long_unicode_envelope(application):
    c,h=login(application)
    metadata=c.post('/api/records/prepare',json={'patient_id':'patient-001','status':'Active','request_id':'unicode'},headers=h).json['record']
    encrypted=client_crypto(action='encrypt',secret=secrets.token_hex(32),doctorId='doctor-sara',patientId='patient-001',metadata=metadata,clinical={'diagnosis':'字'*4000,'treatment':'字'*4000,'notes':'字'*4000,'code':'E11'})
    result=c.post('/api/records',json={k:encrypted[k] for k in ('id','ciphertext','disease_token','medicine_token')},headers=h)
    assert result.status_code==201

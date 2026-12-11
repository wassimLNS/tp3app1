PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS wilayas (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hospitals (id TEXT PRIMARY KEY, name TEXT NOT NULL, wilaya_id TEXT NOT NULL REFERENCES wilayas(id));
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('doctor','patient','hospital','wilaya','ministry')),
 hospital_id TEXT REFERENCES hospitals(id), wilaya_id TEXT REFERENCES wilayas(id),
 specialty TEXT, birth_date TEXT, sex TEXT, phone TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS relationships (doctor_id TEXT REFERENCES users(id), patient_id TEXT REFERENCES users(id), PRIMARY KEY(doctor_id,patient_id));
CREATE TABLE IF NOT EXISTS records (
 id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES users(id), doctor_id TEXT NOT NULL REFERENCES users(id),
 hospital_id TEXT NOT NULL REFERENCES hospitals(id), created_at TEXT NOT NULL, status TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, ciphertext TEXT NOT NULL, wrapped_key TEXT NOT NULL,
 disease_token TEXT NOT NULL, medicine_token TEXT NOT NULL, request_id TEXT NOT NULL,
 UNIQUE(doctor_id,request_id)
);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), csrf TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT, action TEXT NOT NULL, target TEXT NOT NULL, hospital_id TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS releases (id TEXT PRIMARY KEY, cache_key TEXT UNIQUE NOT NULL, scope TEXT NOT NULL, code TEXT NOT NULL, epsilon REAL NOT NULL, noisy_count INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS experiments (id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), kind TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_patient ON records(patient_id);
CREATE INDEX IF NOT EXISTS records_doctor ON records(doctor_id);
CREATE TABLE IF NOT EXISTS preparations (
 id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES users(id), doctor_id TEXT NOT NULL REFERENCES users(id),
 hospital_id TEXT NOT NULL REFERENCES hospitals(id), created_at TEXT NOT NULL, status TEXT NOT NULL,
 version INTEGER NOT NULL, request_id TEXT NOT NULL, expires REAL NOT NULL, state TEXT NOT NULL,
 UNIQUE(doctor_id,request_id)
);

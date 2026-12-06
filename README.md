# CryptHealth

**Guide en français : [Guide d’utilisation de CryptHealth](GUIDE_UTILISATION.md)** — installation, comptes de test, parcours par rôle, laboratoire et dépannage.

A working local medical-record application and encryption research lab built from `CryptHealth_Project.md` and **`report (2).pdf`**, with the PDF taking priority. Python / Flask, SQLite, a buildless JavaScript interface, cryptography, Argon2id, NumPy, and PyArrow.

## Start the app

From this folder:

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**. No Node build, cloud account, external assets, or API credentials are required. `start.ps1` also starts the app. Python 3.11 or newer is recommended; verified here on Python 3.14. SQLite and the local KMS root are created on first launch under the local `instance/` directory. Keep both when restarting.

**Work snapshot in `wassimLNS/tp3app1`:** this public repository includes generated results, synthetic Parquet files, temporary research artifacts, the PDF extraction library and accessible Python caches, as requested. There is no `.gitignore`. Automatic publication review rejected uploading the local KMS root key and the encrypted database together; those two files remain local and are not committed. The unreadable pytest cache is also omitted. A fresh clone generates its own demo database and private development key on first launch. Without a gitignore, inspect the staged file list before subsequent commits.

## Try the workflows

Use the Doctor, Patient, and Ministry buttons on the welcome screen, or sign in with these **fictional demo accounts**. All use `CryptHealth!2026`:

- Doctor: `sara@crypthealth.demo` (Mustapha Pacha, Algiers).
- Second doctor: `yacine@crypthealth.demo` (Oran).
- Third doctor: `lina@crypthealth.demo` (Constantine).
- Patient: `amina@crypthealth.demo`.
- Hospital director: `hospital@crypthealth.demo` (Mustapha Pacha).
- Wilaya authority: `wilaya@crypthealth.demo` (Algiers).
- Ministry delegate: `ministry@crypthealth.demo` (national).

The initial demo contains 18 fictional patients and 25 records. Amina has records from two doctors. Sara sees only her own encounters; Amina sees both doctors' encounters. Organizational users receive scoped operational metadata and noisy statistics, with no clinical-record access.

As a doctor, register a patient, retain the initial password for private handover, or link an existing patient using their account identifier (`patient-001` is Amina in the demo). Create a record, filter by disease code, then open it to verify and decrypt its content. Multiple records for the same doctor and patient on the same day are supported.

As the Ministry, open Health analytics and publish a distinct-patient disease count. Change ε to explore the privacy/accuracy trade-off. A global, persistent ε budget of 5 covers fresh answers across every organizational account and scope; duplicate queries on the same dataset reuse their previous noisy answer. Open Security & keys to rotate a hospital KEK and inspect audit activity. Rotation rewraps data-key material without changing clinical ciphertext.

The Research lab generates seeded synthetic datasets, exports real Snappy Parquet, measures five symmetric ciphers plus hashing / HKDF / X25519 / Argon2id, estimates encryption cost from those local measurements, and runs integrity, frequency-inference, toy nonce-collision, and Laplace-error experiments. Results persist per account and can be downloaded as JSON. Browser generation is capped at 100,000 records to keep the local app responsive.

## PDF precedence and implementation decisions

- **Key management:** PDF sections 3.8 and 4.6 and the General Conclusion override the Markdown's manual-secret/no-KMS design. A development KMS adapter wraps per-hospital KEKs; KEKs wrap random per-record material; HKDF-SHA256 derives a record key. No doctor or patient must type a clinical key. Account authentication controls authorized key use.
- **Trust boundary:** This implementation uses a trusted application service to encrypt and decrypt. It is not end-to-end or zero-knowledge encryption: authorized application memory sees clinical plaintext. The report explicitly discusses this processing-node risk. The earlier Markdown's client-only assertion does not describe this implementation.
- **Granularity:** Clinical encounters have independent access permissions, so each encounter is one authenticated encrypted object. Large synthetic datasets use Parquet row groups. The benchmark compares bulk blocks with individual records, reflecting section 4.6's recommendation to prefer pages/blocks where permissions permit. The generator's Parquet export contains synthetic plaintext; it is not represented as Parquet Modular Encryption.
- **Algorithms:** Stored clinical content uses AES-256-GCM, a random 96-bit nonce, a 128-bit tag, and fresh per-record key material. HKDF context and salt are versioned in `crypto_service.py`. AAD binds record ID, doctor, patient, hospital, UTC timestamp, status, format version, and both blind-index tokens. Decryption releases nothing when authentication fails. Wrapped key material is bound to the same AAD. JSON is canonical UTF-8 with sorted keys and compact separators; Base64 envelopes contain nonce followed by ciphertext and tag.
- **Search:** Disease and treatment tokens use domain-separated national HMAC-SHA256 keys, normalized by trimming and uppercasing, truncated to 128 bits. The single national compatibility domain allows cross-hospital counts, but leaks equality and frequencies across hospitals. Clients cannot request arbitrary token generation. Treatment tokens are stored for the model; the current UI exposes disease equality search only. Clinical keys and index keys remain separate.
- **Identifiers:** UUID record IDs replace the Markdown's `(patient, doctor, date)` primary key to allow multiple same-day records. A unique `(doctor, request_id)` constraint handles repeated submissions idempotently. This is replay protection for duplicate writes, not general proof against database deletion or rollback.
- **Statistics:** Restricted disease-count queries use distinct patients (contribution bound 1), CSPRNG Laplace noise with sensitivity 1, nonnegative rounded outputs, and transactional cumulative ε accounting. No exact disease counts or arbitrary patient-exclusion filters are returned to organizational users. Generalizing quasi-identifiers or claiming k-anonymity is not a substitute for this budget.
- **Permissions:** Doctors own their encounters; patients own their history; hospital / Wilaya / Ministry roles see successively wider analytics scopes. Organizational rank does not grant clinical access. Audit metadata includes record references, not clinical text or secrets.

## Reproduce local experiments

These programs reconstruct useful experiments from the supplied report; they are new implementations, not the report authors' missing original scripts. Numerical results will differ. They never embed the report's performance numbers as local measurements.

```powershell
python simulate.py --records 10000 --seed 42
python simulate.py --records 1000000 --output results/medium.parquet
python simulate.py --records 10000000 --output results/large.parquet
python bench.py --mib 64
python attacks.py --records 100000 --seed 42
python integrity.py
```

The CLI generator writes in chunks of one million records and supports Zipf/uniform codes and log-normal/normal/uniform values. Its chunk seed is `seed + chunk_index`, modulo 2³². Within a given generator/version, arguments reproduce data. The web generator uses a single chunk; byte-for-byte Parquet files may differ across library versions even when logical records agree.

`integrity.py` measures detection of deletion, replacement, and reordering with an Ed25519-signed Merkle manifest. This is a dataset experiment, not an assertion that the clinical audit table is immutable.

Actual Spark local mode is an optional extension requiring Java 21 and PySpark:

```powershell
python -m pip install pyspark
python spark_local.py --input results/medium.parquet --workers 2 --partitions 1 2 4 8 16
```

The Spark job performs real partitioned category counts and means with warm-up and three timed runs. Repartition/cache preparation is measured separately. Without Java/PySpark, it exits clearly rather than manufacturing cluster timings. No Spark cluster, HDFS, Kafka, production KMS, homomorphic Paillier/CKKS evaluation, RSA comparison, or Parquet Modular Encryption is provisioned by this local app. These are discussed in the report, and remain extensions rather than functioning app features.

## Verification

```powershell
python -m pytest -q
node --check static/app.js
```

The tests cover sign-in, CSRF/origin checks, doctor/patient/organizational boundaries, encrypted storage, AAD/ciphertext tampering, replay handling, same-day records, key rotation, budget exhaustion and concurrency, Parquet exports, seeded generation, measured benchmarks, and controlled attack checks. Browser checks exercise sign-in, record encryption/decryption, lab generation, analytics release, and key-management screens.

## Deployment boundary

This is a local academic prototype for **synthetic data**, not a production medical system or compliance certification. The server binds to loopback and serves HTTP for development. Replace `LocalKMS` with an isolated audited provider/HSM, isolate secrets from the application account, configure TLS at the reverse proxy and mutual TLS between separated services, and run a production WSGI server before deployment. Setting `CRYPTHEALTH_HTTPS=1` only sets secure cookies; it does not create TLS certificates or enable HTTPS.

The default KMS root is `instance/kms/root.key`, separate from the relational database but under the same local OS trust boundary. An alternative is `CRYPTHEALTH_KMS_ROOT`, a Base64-encoded 32-byte random root. Preserve the root: replacing or losing it makes existing wrapped keys and records unreadable. Backups containing historical keys and ciphertext retain their access; KEK rewrapping cannot revoke an already stolen old KEK and old wrapped keys. Back up operational data and keys under separate, restricted procedures.

Set `CRYPTHEALTH_DEMO=0` **on a fresh instance** to skip demo accounts. It does not remove accounts from an existing database. Demo credentials are never suitable for deployment. Public doctor registration currently trusts a selected hospital, and patient linking trusts a supplied patient identifier; a real service needs verified practitioner enrollment and a patient consent workflow. Profiles and relationship metadata are not encrypted. Session tokens are random, hashed at rest, HttpOnly, SameSite Strict, and expire after eight hours. The local sign-in rate limiter is per process and resets on restart.

The application checks roles on every protected request, authenticates record metadata, and logs successful access and key rotation. It does not detect a privileged attacker rolling back the entire database, guarantee audit immutability, provide key expiry/revocation/crypto-shredding workflows, or protect a compromised application host. Browser plaintext is discarded on dialog close/sign-out; JavaScript cannot guarantee physical memory erasure. Production needs identity lifecycle, consent, incident response, backup restore tests, key lifecycle policy, and an independent security review.

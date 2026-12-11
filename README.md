# CryptHealth

**Guide en français : [Guide d’utilisation](GUIDE_UTILISATION.md).**

A local medical-record app and synthetic encryption research lab. The latest user requirement takes precedence over the earlier PDF-based KMS implementation: **only doctors and patients retain clinical keys; only doctors create and encrypt records; both can decrypt locally.**

## Start

Python 3.11+ and a recent browser with Web Crypto are required (tested with Python 3.14 and Node for the crypto tests).

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**. Outside localhost, use HTTPS so Web Crypto and transport protection work. No cloud account, Node build, external assets or API credentials are needed to run the app. Node is needed for the client-crypto tests.

## Demo accounts

All use `CryptHealth!2026`:

- Doctor: `sara@crypthealth.demo` (Algiers).
- Other doctors: `yacine@crypthealth.demo` (Oran), `lina@crypthealth.demo` (Constantine).
- Patient: `amina@crypthealth.demo` (`patient-001`).
- Hospital: `hospital@crypthealth.demo`.
- Wilaya: `wilaya@crypthealth.demo`.
- Ministry: `ministry@crypthealth.demo`.

A fresh instance creates 18 fictional patient profiles and their doctor relationships, with **no pre-encrypted clinical records**: creating those requires the doctor's privately retained key. Existing accounts and records are preserved.

## Doctor/patient key workflow

1. As Sara, open **My clinical keys**, generate a random doctor secret, and retain it privately outside the app. The secret is displayed only on this device and is not saved by the application.
2. In the same screen, select Amina, enter your doctor secret, and derive her patient key. Share that pair key privately with Amina. Keep the doctor secret to yourself.
3. Open **New medical record**, select Amina, enter your doctor secret and fictional clinical fields, then **Encrypt & save record**. Only metadata, ciphertext and keyed blind indexes are submitted.
4. As Sara, open the record and enter the same doctor secret to decrypt locally.
5. As Amina, open **My records** and enter the pair key supplied by Sara. Use a different doctor's pair key for that doctor's records.

Account passwords and clinical keys have separate roles. The app offers no server-side clinical-key recovery. Keys are not stored in localStorage, sessionStorage or IndexedDB. Input fields are cleared after use; JavaScript cannot guarantee physical memory erasure. Losing all copies of a doctor secret and its usable pair keys can make records unreadable.

## Architecture and record format

- `static/client-crypto.mjs` performs clinical encryption and decryption with browser Web Crypto. A 32-byte doctor secret derives a doctor–patient key with HKDF-SHA256. The patient retains that pair key. Each record's AES-256-GCM key is derived from the pair key and the record UUID/version.
- HKDF uses SHA-256, a public salt `CryptHealth/HKDF/v1`, and explicit versioned context strings. Pair context is `pair:v1:` followed by the JSON array `[doctor_id, patient_id]`. Record context is `clinical:<id>:v3`.
- AES-GCM envelopes are Base64 of a 12-byte random nonce followed by ciphertext and a 16-byte tag. AAD is sorted, compact UTF-8 JSON containing record/patient/doctor/hospital identifiers, UTC timestamp, status, version and both blind-index tokens. AAD is authenticated, not encrypted. Wrong keys or changed AAD/ciphertext cause local rejection before displaying plaintext.
- Blind indexes are per pair, with separate HKDF contexts for disease and treatment HMAC-SHA256 keys, truncated to 16 bytes. Values are trimmed and uppercased. Compatible tokens reveal equality/frequencies within that pair; they are not compatible across doctors/patients.
- `POST /api/records/prepare` is doctor-only and creates immutable nonsecret metadata. `POST /api/records` accepts exactly `id`, `ciphertext`, `disease_token`, `medicine_token`; it rejects clinical fields and keys. Submission IDs are idempotent and conflicting replacements are rejected. `GET /api/records/<id>` returns ciphertext/metadata only, after checking doctor ownership or patient identity.
- `crypto_service.py` now contains only stateless Python crypto helpers for synthetic research and interoperability checks. **LocalKMS was removed, and app.py never imports these helpers for clinical processing.** No root/zone keys are generated or loaded by the current server.
- The patient UI has no encryption/record-creation workflow and patient API writes are forbidden. Because AES is symmetric, possession of a pair key technically allows offline encryption of arbitrary bytes; it does not authorize saving records. Doctor-only creation is enforced by authenticated API permissions, not by a digital-signature scheme.
- Hospital/Wilaya/Ministry roles cannot retrieve clinical ciphertext via record endpoints or decrypt content. They retain scoped operational oversight and access to synthetic research. Key-rotation endpoints are disabled.

## Analytics

The live statistics interface publishes **total distinct-patient counts** within the user's organizational scope, with sensitivity 1, CSPRNG Laplace noise, cached answers and a transactionally enforced shared epsilon budget of 5. Every patient represented in the scoped records contributes once. Historical releases remain visible and retain their original privacy cost.

Disease-specific server lookup/publication is disabled: the server no longer has a national index secret, and per-pair indexes cannot honestly be grouped by clinical category across hospitals. No clinical code is sent in plaintext to restore that functionality. The synthetic research lab still demonstrates disease/category distributions, benchmarks and privacy mechanisms.

## Existing installations

Records with legacy versions 1/2 remain intact in SQLite but return a clear migration-required response. The current server will not decrypt or automatically re-encrypt them. Migration requires an explicit owner-assisted procedure selecting new doctor/patient keys. Create a new v3 encounter to test the current workflow.

Old `zones` rows or `instance/kms/root.key` files from the discontinued design may remain in an existing installation to preserve recovery options for old records. They are not loaded or used by the current app and must not be copied into a new deployment. Do not delete them casually: this could destroy the only recovery path for legacy ciphertext. No new clinical key material is written to disk.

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
python -m pytest -q -p no:cacheprovider
node --check static/app.js
node tests/test_client_crypto.mjs
```

The tests execute the actual client module with Web Crypto, including doctor/patient round trips, pair separation, Unicode, wrong keys and altered AAD/ciphertext. API tests verify ciphertext-only storage, doctor-only writes, patient/organizational access, immutable metadata, idempotency, expiration, legacy preservation, privacy-budget concurrency and synthetic exports. An encrypted envelope accepted by the server is only shape-validated: authenticity is checked on the client, where the key exists.

## Local prototype and repository

Use fictional data only. This is not a security audit or a production clinical service. The application host delivers the JavaScript and remains a trust boundary: malicious client code, a compromised browser or an attacker with code-delivery access can capture secrets. HTTPS, trusted client delivery, verified practitioner enrollment, patient consent, session/identity lifecycle, and independent review are required for a real service. Profiles, dates, relationships and operational metadata remain visible to the application. Session tokens are hashed, HttpOnly, SameSite Strict and expire after eight hours.

`CRYPTHEALTH_DEMO=0` skips demo accounts on a fresh database. `CRYPTHEALTH_HTTPS=1` marks cookies Secure; it does not configure HTTPS itself. `start.ps1` uses the default Python interpreter. The browser lab supports up to 100,000 synthetic records; larger seeded datasets are available through the CLI generator.

The public `wassimLNS/tp3app1` repository includes research outputs and extraction artifacts at the user's request, without a `.gitignore`. The local database and old root key were excluded from publication. Inspect staged files before future pushes, especially generated test files and any privately retained keys. Newly generated keys must remain outside version control.

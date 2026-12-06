# CryptHealth

## Project overview

CryptHealth is a proposed electronic medical record and public health analytics platform for Algeria. It connects patients, doctors, hospitals, Wilaya authorities, and the Ministry of Health.

The project aims to provide access to medical records and useful health statistics while protecting sensitive medical information. Medical encryption and decryption take place on the user's device. Servers store encrypted medical fields and support selected statistical operations through blind-index tokens.

This document describes the agreed project design. It does not claim that the platform has been implemented, benchmarked, or independently audited.

## Objectives

- Allow doctors to create patient accounts and medical records.
- Allow patients to view their profiles and their medical records.
- Protect diagnoses and treatments before sending them to the application server.
- Keep clinical encryption keys outside server storage.
- Produce selected disease and treatment statistics without directly reading encrypted medical fields.
- Limit disclosure about individuals in published statistics.

## Core design decisions

- Use a **relational database** for operational data.
- Support **several doctors for the same patient**.
- Derive a separate clinical key for each **doctor–patient pair**.
- Generate and derive clinical keys on the client device.
- Require users to retain their secrets themselves and enter them manually when needed.
- Never persist clinical keys in the application, database, browser storage, logs, or backups.
- Use clinical keys temporarily in memory during local cryptographic operations.
- Include **no clinical key manager, application KMS, or server-side clinical key recovery**.

Account passwords and clinical encryption keys have different roles. A successful login grants application access; it does not supply the clinical key needed to decrypt a medical record.

## Application architecture

The architecture contains four main layers.

### Client tier

The application on the user's device handles key generation, key derivation, medical encryption, and medical decryption. Plaintext medical fields are entered or displayed here.

The doctor enters their own secret when a derivation is required. The patient enters the key supplied by the relevant doctor when opening that doctor's records.

### Application tier

The application server handles authentication, role-based authorization, profile operations, patient identifiers, and routing of encrypted medical records. It must check access permissions for every request.

It receives encrypted medical fields rather than the clinical plaintext or clinical keys. User profiles and operational metadata are separate from encrypted medical content.

### Data tier

The operational relational database stores organizational information, profiles, encrypted medical fields, cryptographic metadata, and blind-index tokens.

Identifiers, dates, organizational relationships, and some profile fields remain available to the application. Encrypting clinical fields does not make the entire database anonymous.

### Analytics tier

The proposed analytics pipeline exports selected data to Parquet and uses Apache Spark to group and count compatible tokens. Differential privacy protects statistical outputs before publication.

The analytics tier does not need clinical decryption keys to count compatible blind-index tokens. Token compatibility and the protection of index secrets require a defined design, as noted below.

### Communications

TLS protects data moving between systems. HTTPS applies to HTTP interfaces; other connections need their appropriate TLS-enabled protocols. The presentation proposes TLS 1.3 and mutual TLS for service communication.

Transport encryption complements local medical encryption. TLS endpoints and clinical decryption capabilities are distinct.

## User roles

### Doctor

A doctor can:

1. Generate a random doctor key locally before completing account creation.
2. Create a patient profile when the patient has no account.
3. Derive a clinical key for a patient using the doctor's key and the patient's identifier.
4. Give that derived key to the patient to retain personally.
5. Create medical records, encrypting their medical content locally before submission.
6. Retrieve authorized encrypted records and decrypt records for which the doctor can derive the corresponding key.
7. View their own profile.

### Patient

A patient can:

1. View their own profile.
2. Request their encrypted medical records.
3. Enter the key supplied by a particular doctor to decrypt that doctor's records locally.

A patient seeing multiple doctors retains multiple keys. For example, the patient uses the key from their diabetes specialist for records protected with that specialist's derived key.

### Organizational users

The data model represents Ministry delegates, Wilaya authorities, and hospital directors. Their detailed permissions still need to be specified. Organizational rank alone must not imply access to clinical plaintext.

## Clinical key lifecycle

### Doctor registration

1. The doctor's device generates a random secret, called `K_D`.
2. The doctor retains this secret outside application storage.
3. The application creates the account using the doctor's profile and authentication information.
4. The clinical key is not sent to or saved by the server.

### First patient registration

1. The doctor fills in the patient's profile.
2. The application creates the patient account and returns its identifier.
3. The doctor's device derives a key for the doctor–patient pair.
4. The doctor provides that key to the patient through a suitable private procedure.
5. The patient retains the key independently of the application.

The conceptual derivation is:

```text
K_pair = HKDF(K_D, patient_identifier, application_context)
```

This notation describes the required relationship, not a complete HKDF parameter specification. Salt handling, context encoding, output length, and versioning must be defined before implementation.

### Existing patient visiting another doctor

The next doctor reuses the patient's existing identifier. Their device derives another pair key from their own doctor key and that identifier.

The patient account stays the same, but each doctor–patient relationship has a different key. Deriving a new key does not give a doctor access to records encrypted under a different doctor's key.

### Retention and loss

Users are responsible for retaining their secrets outside the system. The application does not automatically save them. Any personal retention method must account for theft, loss, and accidental disclosure.

If a doctor still has their doctor key and the derivation parameters, they can derive the same pair key again. If all usable copies and derivation paths are lost, the server cannot recover the encrypted medical content.

## Medical record workflow

### Creating a record

1. The doctor selects the patient.
2. The device derives the corresponding pair key.
3. The device encrypts the diagnosis and treatment using AES-256-GCM.
4. The device submits ciphertext and the required nonsecret cryptographic metadata, alongside record identifiers and permitted tokens.
5. The application checks authorization and stores the record.

AES-GCM requires nonce uniqueness under each key. The ciphertext must be accompanied by its authentication tag and nonce. Associated data can bind the ciphertext to identifiers and record context, provided the encoding is specified consistently.

### Reading a record

1. The user authenticates and requests an authorized record.
2. The server returns the encrypted fields and required metadata.
3. The doctor derives the relevant pair key, or the patient enters it manually.
4. The device verifies the authentication tag and decrypts locally.
5. If verification fails, the device rejects the record rather than displaying unverified plaintext.

## Cryptographic techniques

### AES-256-GCM

Protects the confidentiality of medical fields and provides authentication tags to detect tampering. Nonce allocation, key separation, and verification are part of the design requirements.

### HKDF

Derives context-specific keys from the doctor's random secret. HKDF does not turn a weak password into a strong random key.

### HMAC-SHA-256 and blind indexing

Creates keyed tokens from normalized values, such as disease codes. Compatible tokens support equality matching, grouping, and counts without directly exposing the source medical field.

Blind indexes reveal repeated values and frequency patterns. They do not provide arbitrary computation over encrypted data or guarantee anonymity.

Clinical encryption keys and blind-index secrets serve different purposes. How authorized clients obtain compatible index secrets, how those secrets are scoped, and how national statistics combine domains remain design questions. This document does not introduce a key manager to resolve them.

### Argon2id

Protects account passwords through salted password hashing. The server stores password verification data rather than plaintext passwords. Password hashing remains separate from clinical encryption and key derivation.

### TLS

Protects communications and authenticates endpoints according to the configured certificates. Mutual TLS additionally authenticates clients at the transport layer where deployed.

### Differential privacy

Adds calibrated random noise to published statistics to limit what the output reveals about an individual. It complements encryption and does not encrypt medical records.

The mechanism needs defined contribution bounds, sensitivity, a privacy budget, and accounting for repeated releases. A slide example in which a count changes from three to four is illustrative, not a fixed rule or a complete privacy mechanism.

## Relational data model

The supplied `MedicalCare` model contains six entities:

- **Minister:** Ministry delegate details.
- **Wilaya:** Wilaya details and a reference to a Ministry delegate.
- **Hospital:** Hospital details and a reference to a Wilaya.
- **Doctor:** Doctor details and a reference to a hospital.
- **Patient:** Patient profile and account details.
- **Medical_record:** Links a doctor and patient, with medical fields, disease and medicine tokens, status, and date.

```text
Minister  1 ----- N  Wilaya
Wilaya    1 ----- N  Hospital
Hospital  1 ----- N  Doctor

Doctor    1 ----- N  Medical_record  N ----- 1  Patient
```

The supplied primary key for `Medical_record` is:

```text
(Id_patient, Id_Doc, Date)
```

This permits several doctors per patient and several dated records per pair. With a `DATE` value, it permits only one record for a given doctor–patient pair on a given day. Supporting several same-day records would require a revised identifier strategy.

Fields named `Disease_Description` and `Medical_Treatment` must hold encrypted representations under the proposed design. The final storage specification must also accommodate nonces, tags, algorithm versions, and any associated-data context. Password fields in the original SQL must hold password hashes.

## Analytics workflow

1. Prepare selected operational data and tokens for analytics.
2. Export the permitted dataset to Parquet.
3. Use Spark to compute supported aggregates over compatible tokens.
4. Apply the defined differential privacy mechanism.
5. Release statistics only through authorized interfaces.

Different index keys produce different tokens for the same disease. Cross-Wilaya or national aggregation therefore requires an explicit compatibility strategy. Patient counts must also distinguish distinct patients from visits or records.

## Limitations and open design decisions

- **Secret loss:** no server-side clinical key recovery exists.
- **Secret compromise:** a stolen doctor key can expose keys derived from it.
- **Client compromise:** an infected device can expose entered secrets and readable medical content.
- **Metadata leakage:** identifiers, relationships, dates, and token frequencies can reveal information.
- **Index design:** provisioning, normalization, scope, rotation, and cross-domain compatibility need specification.
- **Key replacement:** changing a derivation root does not automatically update existing ciphertext. Migration and versioning need a defined procedure.
- **Access rules:** detailed permissions and any cross-doctor sharing workflow remain to be specified.
- **Record format:** nonce, tag, associated data, and multiple-record handling need a complete storage specification.
- **Performance:** encryption, exports, and analytics introduce overhead that requires measurement.
- **Privacy releases:** privacy parameters and repeated-query controls need definition and validation.

## Project materials

This overview consolidates the project decisions discussed in the conversation and the supplied architecture, SQL model, and presentation content. Relevant materials include:

- `CryptHealth_Project_Description.pdf`
- `CryptHealth_Architecture_Visual.pdf`
- `Hybird_archi.png`
- `Chapitre3_Conception_architecture_CryptHealth (1).pdf`
- `Étude environnement.pdf`
- The CryptHealth presentation, particularly slides 21–31.

Later explicit corrections take priority over earlier drafts, especially the requirement that clinical keys are retained manually by users and are never stored by the system.

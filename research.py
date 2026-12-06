"""Reproducible synthetic-data experiments. Timings are measured, never report constants."""
import base64
import hashlib
import hmac
import io
import math
import os
import platform
import statistics
import time
import tracemalloc
from collections import Counter

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding as asymmetric_padding, x25519
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from crypto_service import derive

CODES = [f"{chr(65+i//10)}{i%10:02d}" for i in range(100)]
OPENINGS = ["Patient stable", "Follow-up visit", "Routine assessment", "Review completed", "Observation", "Clinical check", "Patient resting", "Outpatient visit", "Monitoring", "Lab review", "Progress check", "Screening", "Consultation", "Reassessment", "Annual review", "Care review", "Check-up", "Initial visit", "Return visit", "Examination"]
FINDINGS = ["normal findings", "elevated glucose", "no acute symptoms", "improving condition", "further tests planned", "stable blood pressure", "review in one month", "mild discomfort", "treatment continued", "results pending"]


def generate(n=10000, seed=42, distribution="zipf", values="lognormal"):
    rng = np.random.default_rng(seed)
    weights = np.arange(1, 101, dtype=float) ** -1.1
    weights /= weights.sum()
    ranks = rng.choice(100, n, p=weights if distribution == "zipf" else None)
    measurements = {"lognormal": lambda: rng.lognormal(math.log(100), .25, n), "normal": lambda: rng.normal(100, 20, n), "uniform": lambda: rng.uniform(40, 240, n)}[values]()
    table = pa.table({"identifier": np.arange(1, n+1, dtype=np.int64), "category": np.array(CODES)[ranks], "timestamp": pa.array(np.datetime64("2024-01-01T00:00:00") + rng.integers(0, 366*86400, n).astype("timedelta64[s]")).cast(pa.timestamp("s")), "value": np.round(measurements, 1), "text": [f"{OPENINGS[a]}, {FINDINGS[b]}." for a, b in zip(rng.integers(0, 20, n), rng.integers(0, 10, n))]})
    return table


def simulation(n, seed, distribution, values):
    start = time.perf_counter()
    table = generate(n, seed, distribution, values)
    sink = io.BytesIO()
    pq.write_table(table, sink, compression="snappy")
    counts = Counter(table["category"].to_pylist())
    sample = table.slice(0, 5).to_pylist()
    for row in sample:
        row["timestamp"] = row["timestamp"].isoformat()
    summary = {"records": n, "seed": seed, "distribution": distribution, "values": values, "parquet_bytes": sink.tell(), "raw_arrow_bytes": table.nbytes, "elapsed_ms": round((time.perf_counter()-start)*1000, 2), "categories": [{"label": k, "value": v} for k, v in counts.most_common()], "sample": sample, "mean": round(float(np.mean(table["value"].to_numpy())), 2), "scope": "Synthetic data only; one machine, no network or cluster."}
    return summary, sink.getvalue()


def benchmark(megabytes=4):
    payload = os.urandom(megabytes * 1024 * 1024)
    rows = []
    for name, keylen in [("AES-128-GCM",16), ("AES-256-GCM",32), ("ChaCha20-Poly1305",32), ("AES-256-CTR",32), ("AES-256-CBC",32)]:
        key = os.urandom(keylen)
        cipher = ChaCha20Poly1305(key) if name.startswith("ChaCha") else AESGCM(key) if "GCM" in name else None
        def encrypt(data):
            nonce = os.urandom(12 if cipher else 16)
            if cipher:
                return nonce + cipher.encrypt(nonce, data, b"benchmark-v1")
            if "CBC" in name:
                padder = padding.PKCS7(128).padder()
                data = padder.update(data) + padder.finalize()
            ctx = Cipher(algorithms.AES(key), modes.CBC(nonce) if "CBC" in name else modes.CTR(nonce)).encryptor()
            return nonce + ctx.update(data) + ctx.finalize()
        def decrypt(packed):
            width = 12 if cipher else 16
            if cipher:
                return cipher.decrypt(packed[:width], packed[width:], b"benchmark-v1")
            ctx = Cipher(algorithms.AES(key), modes.CBC(packed[:width]) if "CBC" in name else modes.CTR(packed[:width])).decryptor()
            data = ctx.update(packed[width:]) + ctx.finalize()
            if "CBC" in name:
                unpadder = padding.PKCS7(128).unpadder()
                data = unpadder.update(data) + unpadder.finalize()
            return data
        # A full warm-up includes both operations and verifies round-trip correctness.
        assert decrypt(encrypt(payload[:1048576])) == payload[:1048576]
        enc_times, dec_times, cpu_times = [], [], []
        for _ in range(3):
            cpu, start = time.process_time(), time.perf_counter()
            blocks = [encrypt(payload[i:i+1048576]) for i in range(0, len(payload), 1048576)]
            elapsed = time.perf_counter()-start
            enc_times.append(elapsed)
            cpu_times.append(time.process_time()-cpu)
            start = time.perf_counter()
            recovered = b"".join(decrypt(block) for block in blocks)
            dec_times.append(time.perf_counter()-start)
            assert recovered == payload
        record = payload[:70]
        record_times = []
        for _ in range(3):
            start = time.perf_counter()
            for _ in range(10000):
                encrypt(record)
            record_times.append(time.perf_counter()-start)
        tracemalloc.start()
        retained = [encrypt(record) for _ in range(10000)]
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rows.append({"algorithm": name, "encrypt_mbps": round(len(payload)/statistics.median(enc_times)/1e6,2), "decrypt_mbps": round(len(payload)/statistics.median(dec_times)/1e6,2), "records_per_second": round(10000/statistics.median(record_times)), "record_bytes": len(retained[0]), "overhead_bytes": len(retained[0])-70, "cpu_ratio": round(statistics.median(cpu_times)/statistics.median(enc_times),2), "python_peak_kib": round(peak/1024), "authenticated": cipher is not None})
    micro = []
    for label, fn in [("SHA-256 (1 MiB)", lambda: hashlib.sha256(payload[:1048576]).digest()), ("HMAC-SHA256 (1 MiB)", lambda: hmac.new(key, payload[:1048576], hashlib.sha256).digest()), ("HKDF-SHA256", lambda: derive(key, "research:example:v1")), ("X25519 agreement", lambda: private.exchange(peer))]:
        if label.startswith("X25519"):
            private = x25519.X25519PrivateKey.generate()
            peer = x25519.X25519PrivateKey.generate().public_key()
        samples=[]
        for _ in range(5):
            start=time.perf_counter()
            for _ in range(100): fn()
            samples.append((time.perf_counter()-start)*1e6/100)
        micro.append({"algorithm":label,"latency_us":round(statistics.median(samples),2)})
    from argon2 import PasswordHasher
    hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
    start=time.perf_counter()
    hasher.hash(os.urandom(32))
    micro.append({"algorithm":"Argon2id (64 MiB, t=3)","latency_us":round((time.perf_counter()-start)*1e6,2)})
    return {"rows":rows,"operations":micro,"environment":{"python":platform.python_version(),"platform":platform.platform(),"logical_cpus":os.cpu_count(),"bulk_mib":megabytes,"chunk_bytes":1048576,"record_bytes":70,"repetitions":3,"memory_metric":"Peak Python-traced allocations for 10,000 retained ciphertexts; not process RSS."},"note":"Local measurements include random nonce generation. CTR and CBC are comparison baselines without authentication; never used for stored medical records."}


def security_experiments(seed=42, n=10000):
    rng = np.random.default_rng(seed)
    key = os.urandom(32)
    aead = AESGCM(key)
    nonce = os.urandom(12)
    aad = b"record:1|patient:1|version:1"
    plain = b"Synthetic clinical text"
    ct = aead.encrypt(nonce, plain, aad)
    checks=[]
    for label, nn, cc, aa in [("Ciphertext modification",nonce,bytes([ct[0]^1])+ct[1:],aad), ("Wrong patient / AAD",nonce,ct,b"record:1|patient:2|version:1"), ("Nonce modification",bytes([nonce[0]^1])+nonce[1:],ct,aad)]:
        try:
            aead.decrypt(nn,cc,aa)
            rejected=False
        except InvalidTag:
            rejected=True
        checks.append({"test":label,"passed":rejected,"detail":"Rejected before plaintext release" if rejected else "Unexpected acceptance"})
    checks.append({"test":"Replay protection","passed":aead.decrypt(nonce,ct,aad)==plain,"detail":"AEAD accepts a valid replay. The record API separately enforces unique submission IDs."})
    weights=np.arange(1,101,dtype=float)**-1.1
    weights/=weights.sum()
    ranking=[]
    for distribution in ["zipf","uniform"]:
        cats=rng.choice(100,n,p=weights if distribution=="zipf" else None)
        tokens=[hmac.new(key,str(c).encode(),hashlib.sha256).digest()[:16] for c in range(100)]
        frequencies=Counter(tokens[c] for c in cats)
        guesses={token:rank for rank,(token,_) in enumerate(frequencies.most_common())}
        recovered=sum(guesses[tokens[c]]==c for c in cats)/n*100
        ranking.append({"label":distribution,"recovered_percent":round(recovered,2),"blind_guess_percent":round(float(max(np.bincount(cats,minlength=100)))/n*100,2)})
    birthday=[{"bits":bits,"draws":5000,"collisions":5000-len(set(rng.integers(0,2**bits,5000).tolist())),"expected_probability":round(1-math.exp(-5000*4999/(2*2**bits)),6)} for bits in [16,24,32]]
    privacy=[]
    for eps in [.1,.5,1,2]:
        noise=rng.laplace(0,1/eps,100000)
        privacy.append({"epsilon":eps,"mean_absolute_error":round(float(np.abs(noise).mean()),3),"theory":1/eps,"rmse":round(float(np.sqrt(np.mean(noise**2))),3)})
    return {"seed":seed,"records":n,"integrity":checks,"frequency":ranking,"nonce":birthday,"privacy":privacy,"note":"Seeded synthetic attack simulations. Toy 16/24/32-bit nonces illustrate the birthday effect; production uses 96-bit nonces and a fresh per-record key. Attack percentages are not real-world risk estimates."}

"""Signed Merkle manifest experiment; AEAD alone cannot detect a missing record."""
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature


def merkle_root(records):
    nodes=[hashlib.sha256(b'leaf:'+r).digest() for r in records]
    if not nodes: return hashlib.sha256(b'empty').digest()
    while len(nodes)>1:
        if len(nodes)%2: nodes.append(nodes[-1])
        nodes=[hashlib.sha256(b'node:'+nodes[i]+nodes[i+1]).digest() for i in range(0,len(nodes),2)]
    return nodes[0]


def experiment():
    records=[f'synthetic-record:{i}'.encode() for i in range(10000)]
    root=merkle_root(records)
    # Commit the length as well as the root, disambiguating duplicate final leaves.
    manifest=b'CryptHealth-manifest:v1|count:10000|root:'+root
    signing=Ed25519PrivateKey.generate()
    signature=signing.sign(manifest)
    signing.public_key().verify(signature,manifest)
    changed=b'CryptHealth-manifest:v1|count:9999|root:'+merkle_root(records[:-1])
    try:
        signing.public_key().verify(signature,changed)
        forged_rejected=False
    except InvalidSignature: forged_rejected=True
    return {'records':len(records),'root':root.hex(),'deletion_detected':root!=merkle_root(records[:-1]),'replacement_detected':root!=merkle_root([b'altered']+records[1:]),'reordering_detected':root!=merkle_root(list(reversed(records))),'forged_manifest_rejected':forged_rejected,'scope':'Synthetic dataset manifest demonstration. The clinical database audit log is not a signed append-only ledger.'}


if __name__=='__main__':
    path=Path('results/integrity.json')
    path.parent.mkdir(exist_ok=True)
    result=experiment()
    path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))

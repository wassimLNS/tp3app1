import {readFileSync} from 'node:fs';
import {pairKey,keyBytes,encryptRecord,decryptRecord,keyHex} from '../static/client-crypto.mjs';
const input=JSON.parse(readFileSync(0,'utf8'));
let pair=input.patientKey?keyBytes(input.patientKey):await pairKey(input.secret,input.doctorId,input.patientId);
try {
  if(input.action==='encrypt')console.log(JSON.stringify(await encryptRecord(pair,input.metadata,input.clinical)));
  else if(input.action==='share')console.log(JSON.stringify({pairKey:keyHex(pair)}));
  else console.log(JSON.stringify(await decryptRecord(pair,input.record)));
} finally {pair.fill(0);}

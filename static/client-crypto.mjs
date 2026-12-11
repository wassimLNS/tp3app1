// Clinical cryptography runs only on the doctor's/patient's device.
// Never persist keys or send them to the API. Python helpers are for synthetic research only.
const utf8 = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal:true});
const subtle = () => {
  if (!globalThis.crypto?.subtle) throw new Error('Local encryption requires HTTPS or localhost.');
  return globalThis.crypto.subtle;
};
export function canonical(value) {
  const ordered = v => Array.isArray(v) ? v.map(ordered) : v && typeof v === 'object'
    ? Object.fromEntries(Object.keys(v).sort().map(k => [k, ordered(v[k])])) : v;
  return utf8.encode(JSON.stringify(ordered(value)));
}
export function keyBytes(value) {
  if (typeof value !== 'string' || !/^[0-9a-fA-F]{64}$/.test(value.trim()))
    throw new Error('Enter a 64-character hexadecimal key (32 random bytes), not your account password.');
  return Uint8Array.from(value.trim().match(/../g), h => parseInt(h,16));
}
export const keyHex = bytes => [...bytes].map(b=>b.toString(16).padStart(2,'0')).join('');
export function generateDoctorSecret() {
  const bytes = new Uint8Array(32);
  globalThis.crypto.getRandomValues(bytes);
  return keyHex(bytes);
}
export async function derive(secret, context) {
  const base = await subtle().importKey('raw',secret,'HKDF',false,['deriveBits']);
  return new Uint8Array(await subtle().deriveBits({name:'HKDF',hash:'SHA-256',salt:utf8.encode('CryptHealth/HKDF/v1'),info:utf8.encode(context)},base,256));
}
export async function pairKey(secret, doctorId, patientId) {
  const bytes = keyBytes(secret);
  try { return await derive(bytes, 'pair:v1:'+JSON.stringify([doctorId,patientId])); }
  finally { bytes.fill(0); }
}
export function recordContext(record) {
  return canonical(Object.fromEntries(['id','patient_id','doctor_id','hospital_id','created_at','version','status','disease_token','medicine_token'].map(k=>[k,record[k]])));
}
function encode(bytes) { let s=''; for(const b of bytes)s+=String.fromCharCode(b); return btoa(s); }
function decode(value) { return Uint8Array.from(atob(value),c=>c.charCodeAt(0)); }
export async function seal(key, plain, context) {
  const nonce = globalThis.crypto.getRandomValues(new Uint8Array(12));
  const aes = await subtle().importKey('raw',key,'AES-GCM',false,['encrypt']);
  const encrypted = new Uint8Array(await subtle().encrypt({name:'AES-GCM',iv:nonce,additionalData:context,tagLength:128},aes,plain));
  const packed = new Uint8Array(nonce.length+encrypted.length);
  packed.set(nonce); packed.set(encrypted,nonce.length);
  return encode(packed);
}
export async function openSeal(key, envelope, context) {
  const packed = decode(envelope);
  if(packed.length<28)throw new Error('Invalid encrypted envelope.');
  const aes = await subtle().importKey('raw',key,'AES-GCM',false,['decrypt']);
  return new Uint8Array(await subtle().decrypt({name:'AES-GCM',iv:packed.slice(0,12),additionalData:context,tagLength:128},aes,packed.slice(12)));
}
async function token(pair, kind, value) {
  const key = await derive(pair,'index:'+kind+':v3');
  try {
    const hmac = await subtle().importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
    return keyHex(new Uint8Array(await subtle().sign('HMAC',hmac,utf8.encode(value.trim().toUpperCase()))).slice(0,16));
  } finally {key.fill(0);}
}
export async function encryptRecord(pair, metadata, clinical) {
  const record = {...metadata, disease_token:await token(pair,'disease',clinical.code),medicine_token:await token(pair,'medicine',clinical.treatment)};
  const key = await derive(pair,`clinical:${record.id}:v3`);
  try { return {...record,ciphertext:await seal(key,canonical(clinical),recordContext(record))}; }
  finally {key.fill(0);}
}
export async function decryptRecord(pair, record) {
  if(record.version!==3)throw new Error('Legacy record requires owner-assisted migration.');
  const key = await derive(pair,`clinical:${record.id}:v3`);
  let plain;
  try {
    plain=await openSeal(key,record.ciphertext,recordContext(record));
    const result=JSON.parse(decoder.decode(plain));
    if(!result || !['code','diagnosis','treatment','notes'].every(k=>typeof result[k]==='string'))throw new Error('Invalid clinical content.');
    return result;
  } catch {throw new Error('Decryption failed: wrong key or altered record. No verified plaintext was released.');}
  finally {key.fill(0); if(plain)plain.fill(0);}
}

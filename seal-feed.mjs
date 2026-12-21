// One-way delivery. Only the private site has the decryption key.
import {readFileSync} from 'node:fs';
import {randomBytes,createCipheriv,publicEncrypt,constants} from 'node:crypto';
const publicKey=readFileSync(new URL('./desk-public.spki',import.meta.url));
const key=randomBytes(32), iv=randomBytes(12);
const cipher=createCipheriv("aes-256-gcm",key,iv);
const encrypted=Buffer.concat([cipher.update(readFileSync(0)),cipher.final(),cipher.getAuthTag()]);
const wrapped=publicEncrypt({key:publicKey,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},key);
console.log(JSON.stringify([wrapped,iv,encrypted].map(b=>b.toString('base64'))));

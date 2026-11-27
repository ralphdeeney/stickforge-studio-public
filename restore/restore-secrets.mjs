import {createDecipheriv, scryptSync} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, writeFileSync, chmodSync} from 'node:fs';
import {dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const restore = dirname(fileURLToPath(import.meta.url));
if (process.argv.length !== 3) {
  console.error('Usage: node restore/restore-secrets.mjs /path/to/stickforge-recovery-key.txt');
  process.exit(2);
}

const passphrase = readFileSync(process.argv[2], 'utf8').trim();
const packet = JSON.parse(readFileSync(resolve(restore, 'project-credentials.enc.json'), 'utf8'));
const from64 = (name) => Buffer.from(packet[name], 'base64');
if (packet.version !== 1 || packet.encryption !== 'aes-256-gcm' || packet.kdf !== 'scrypt') {
  throw new Error('Unsupported encrypted credentials format');
}
const decipher = createDecipheriv('aes-256-gcm', scryptSync(passphrase, from64('salt'), 32), from64('iv'));
decipher.setAuthTag(from64('tag'));
let files;
try {
  const bytes = Buffer.concat([decipher.update(from64('ciphertext')), decipher.final()]);
  files = JSON.parse(bytes.toString('utf8'));
} catch {
  console.error('The recovery key could not authenticate this credentials file.');
  process.exit(1);
}

const destinations = ['.env', 'storage/dashboard/cloudflare-tunnel.token'];
for (const name of destinations) {
  const path = resolve(restore, '..', name);
  if (typeof files[name] !== 'string' || !files[name]) {
    throw new Error('The encrypted archive is missing an expected credential file.');
  }
  if (existsSync(path) && !readFileSync(path).equals(Buffer.from(files[name], 'base64'))) {
    throw new Error(`An existing ${name} contains different credentials. Move it before restoring this backup.`);
  }
}
for (const name of destinations) {
  const path = resolve(restore, '..', name);
  mkdirSync(dirname(path), {recursive: true});
  if (!existsSync(path)) writeFileSync(path, Buffer.from(files[name], 'base64'), {mode: 0o600, flag: 'wx'});
  chmodSync(path, 0o600);
}
console.log('Restored the Deepgram environment file and Cloudflare connector token.');

# GitHub backup

The source history is in this repository. The private GitHub release includes the verified full restore archive, checksum, and an encrypted credentials file. The full archive contains the SQLite job store, frames, original kit, and finished media.

For a complete restore, download and extract the archive, then follow [RESTORE.md](RESTORE.md). For the credential files alone, download the release asset named `stickforge-credentials.enc.json`, place it at `restore/project-credentials.enc.json`, and run `node restore/restore-secrets.mjs /path/to/stickforge-recovery-key.txt` from the checkout. Keep the recovery key in your private workspace or password manager.

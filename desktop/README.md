# JobPilot Desktop Application (Windows, Linux, macOS)

Wraps the exact same JobPilot Django backend and Next.js frontend inside a secure Electron shell (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, single-instance lock, dynamic localhost ports, and graceful shutdown of JobPilot-owned child processes).

Persistent user data (`db.sqlite3`, `media/`, `exports/`, `browser_profiles/`, `logs/`) is stored outside the install directory via `JOBPILOT_DATA_DIR`:

- **Windows 10/11:** `%LOCALAPPDATA%\JobPilot`
- **Linux:** `~/.local/share/JobPilot`
- **macOS:** `~/Library/Application Support/JobPilot`

Updates and ordinary uninstalls preserve all user data (`deleteAppDataOnUninstall: false`).

## Prerequisites Before Building

1. Build the Next.js standalone frontend first:
   ```bash
   cd ../frontend && npm install && npm run build
   ```
2. Install desktop packaging dependencies:
   ```bash
   cd ../desktop && npm install
   ```

## Build Installers (Run On Each Target OS)

- **Windows NSIS Installer (`.exe` + Desktop & Start Menu shortcuts):**
  ```powershell
  npm.cmd run dist:win
  ```
- **Linux Packages (`AppImage` + `.deb`):**
  ```bash
  npm run dist:linux
  ```
- **macOS Disk Image (`.dmg`):**
  ```bash
  npm run dist:mac
  ```

Generated installers appear under `desktop/dist/`.

## Backup & Restore User Data

```bash
python scripts/backup-data.py backup
python scripts/backup-data.py restore <path-to-backup.zip>
```

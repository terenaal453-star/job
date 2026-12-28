/**
 * JobPilot Cross-Platform Desktop Shell (Windows 10/11, Linux, macOS).
 *
 * Security defaults:
 * - contextIsolation: true
 * - nodeIntegration: false
 * - sandbox: true
 * - Single-instance lock
 * - Validated IPC & strict http(s): external URL allowlist
 * - Persistent user data stored in OS app-data dir (never inside install dir):
 *     Windows: %LOCALAPPDATA%\JobPilot
 *     Linux:   ~/.local/share/JobPilot
 *     macOS:   ~/Library/Application Support/JobPilot
 * - Graceful shutdown terminates ONLY JobPilot-owned child processes.
 */
const { app, BrowserWindow, dialog, ipcMain, shell } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

const isDev = !app.isPackaged;
let mainWindow = null;
let backendProc = null;
let frontendProc = null;
let shuttingDown = false;
let backendPort = 8000;
let frontendPort = 3000;

function getOsDataDir() {
  if (process.platform === "win32") {
    return path.join(process.env.LOCALAPPDATA || app.getPath("appData"), "JobPilot");
  }
  if (process.platform === "darwin") {
    return path.join(app.getPath("home"), "Library", "Application Support", "JobPilot");
  }
  return path.join(
    process.env.XDG_DATA_HOME || path.join(app.getPath("home"), ".local", "share"),
    "JobPilot"
  );
}

function getRepoRoot() {
  return path.resolve(__dirname, "..");
}

function getBackendDir() {
  return isDev ? path.join(getRepoRoot(), "backend") : path.join(process.resourcesPath, "backend");
}

function getFrontendDir() {
  return isDev
    ? path.join(getRepoRoot(), "frontend")
    : path.join(process.resourcesPath, "frontend");
}

function getPythonExecutable(backendDir) {
  const winPy = path.join(backendDir, ".venv", "Scripts", "python.exe");
  const unixPy = path.join(backendDir, ".venv", "bin", "python");
  if (process.platform === "win32" && fs.existsSync(winPy)) return winPy;
  if (process.platform !== "win32" && fs.existsSync(unixPy)) return unixPy;
  return process.platform === "win32" ? "python.exe" : "python3";
}

function findFreePort(preferred) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.unref();
    server.on("error", () => {
      const fallback = net.createServer();
      fallback.unref();
      fallback.listen(0, "127.0.0.1", () => {
        const addr = fallback.address();
        fallback.close(() => resolve(addr.port));
      });
    });
    server.listen(preferred, "127.0.0.1", () => {
      server.close(() => resolve(preferred));
    });
  });
}

function waitForUrl(url, timeoutMs = 45000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const poll = () => {
      if (shuttingDown) return reject(new Error("Shutting down"));
      const req = http.get(url, (res) => {
        res.resume();
        if (res.statusCode && res.statusCode < 500) {
          return resolve(true);
        }
        retry();
      });
      req.setTimeout(2500, () => {
        req.destroy();
        retry();
      });
      req.on("error", () => retry());
    };
    const retry = () => {
      if (Date.now() - start > timeoutMs) {
        return reject(new Error(`Timed out waiting for ${url}`));
      }
      setTimeout(poll, 500);
    };
    poll();
  });
}

function killChildTree(proc) {
  if (!proc || !proc.pid) return;
  try {
    if (process.platform === "win32") {
      spawn("taskkill.exe", ["/PID", String(proc.pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      proc.kill("SIGTERM");
    }
  } catch {
    // ignore already exited
  }
}

function shutdownServices() {
  shuttingDown = true;
  killChildTree(frontendProc);
  killChildTree(backendProc);
  frontendProc = null;
  backendProc = null;
}

async function startServices() {
  const dataDir = getOsDataDir();
  fs.mkdirSync(dataDir, { recursive: true });

  const backendDir = getBackendDir();
  const frontendDir = getFrontendDir();
  const pythonExe = getPythonExecutable(backendDir);

  backendPort = await findFreePort(8000);
  frontendPort = await findFreePort(3000);

  const backendEnv = {
    ...process.env,
    JOBPILOT_DATA_DIR: dataDir,
    DJANGO_ALLOWED_HOSTS: "127.0.0.1,localhost",
    DJANGO_CORS_ALLOWED_ORIGINS: `http://127.0.0.1:${frontendPort},http://localhost:${frontendPort}`,
    CSRF_TRUSTED_ORIGINS: `http://127.0.0.1:${frontendPort},http://localhost:${frontendPort}`,
    FRONTEND_BASE_URL: `http://127.0.0.1:${frontendPort}`,
  };

  // Run migrations safely before launching backend (preserves existing user data)
  await new Promise((resolve) => {
    const mig = spawn(pythonExe, ["manage.py", "migrate", "--noinput"], {
      cwd: backendDir,
      env: backendEnv,
      stdio: "ignore",
      shell: false,
    });
    mig.on("close", () => resolve());
    mig.on("error", () => resolve());
  });

  backendProc = spawn(
    pythonExe,
    ["manage.py", "runserver", `127.0.0.1:${backendPort}`, "--noreload"],
    { cwd: backendDir, env: backendEnv, stdio: "ignore", shell: false }
  );

  await waitForUrl(`http://127.0.0.1:${backendPort}/api/v1/health/`, 60000);

  const frontendEnv = {
    ...process.env,
    PORT: String(frontendPort),
    HOSTNAME: "127.0.0.1",
    INTERNAL_API_URL: `http://127.0.0.1:${backendPort}/api/v1`,
  };

  const standaloneServer = path.join(frontendDir, "server.js");
  if (!isDev && fs.existsSync(standaloneServer)) {
    frontendProc = spawn(process.execPath, [standaloneServer], {
      cwd: frontendDir,
      env: { ...frontendEnv, ELECTRON_RUN_AS_NODE: "1" },
      stdio: "ignore",
      shell: false,
    });
  } else {
    const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";
    const hasBuild = fs.existsSync(path.join(frontendDir, ".next", "BUILD_ID"));
    frontendProc = spawn(npmCmd, ["run", hasBuild ? "start" : "dev"], {
      cwd: frontendDir,
      env: frontendEnv,
      stdio: "ignore",
      shell: false,
    });
  }

  await waitForUrl(`http://127.0.0.1:${frontendPort}/signin`, 60000);
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 960,
    minHeight: 640,
    title: "JobPilot",
    backgroundColor: "#f8fafc",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  // Security: restrict navigation and open external links safely in default browser
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) {
      shell.openExternal(url);
    }
    return { action: "deny" };
  });

  mainWindow.loadURL(`http://127.0.0.1:${frontendPort}`);
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// Restrict IPC strictly to validated safe operations
ipcMain.handle("jobpilot:get-runtime-info", () => ({
  isDesktop: true,
  platform: process.platform,
  backendUrl: `http://127.0.0.1:${backendPort}/api/v1`,
  frontendUrl: `http://127.0.0.1:${frontendPort}`,
  dataDir: getOsDataDir(),
}));

ipcMain.handle("jobpilot:open-external", (_evt, url) => {
  if (typeof url === "string" && /^https?:\/\//i.test(url)) {
    return shell.openExternal(url);
  }
  return false;
});

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    try {
      await startServices();
      createWindow();
    } catch (err) {
      dialog.showErrorBox(
        "JobPilot Startup Failed",
        `Could not start JobPilot services.\n\n${err.message}\n\nData directory: ${getOsDataDir()}`
      );
      shutdownServices();
      app.quit();
    }
  });

  app.on("window-all-closed", () => {
    shutdownServices();
    if (process.platform !== "darwin") {
      app.quit();
    }
  });

  app.on("before-quit", () => {
    shutdownServices();
  });
}

#!/usr/bin/env node
// Syncs accounts created via the bash menu (real system users, xray
// config.json, zivpn) into the web panel's SQLite DB, so they show up
// in the panel even though they weren't created through it.
// Read-only towards the system: never touches passwd/xray/zivpn.
const fs = require('fs');
const { execSync } = require('child_process');
const path = require('path');
const Database = require('better-sqlite3');

const DB_DIR = process.env.CT_DB_DIR || '/etc/ct/webpanel-data';
const db = new Database(path.join(DB_DIR, 'ct.db'));

function upsert(username, protocol, expires_at) {
  const existing = db.prepare('SELECT id FROM clients WHERE username = ? AND protocol = ?').get(username, protocol);
  if (existing) {
    db.prepare("UPDATE clients SET expires_at = ?, status = 'active', updated_at = datetime('now') WHERE id = ?")
      .run(expires_at, existing.id);
  } else {
    const { v4: uuidv4 } = require('uuid');
    db.prepare(`INSERT INTO clients (id, username, password, protocol, status, expires_at, created_by, created_at, updated_at)
                VALUES (?, ?, '-', ?, 'active', ?, 'menu-sync', datetime('now'), datetime('now'))`)
      .run(uuidv4(), username, protocol, expires_at);
  }
}

// --- SSH / SlowDNS / UDPCustom: real system users, shell /bin/false ---
try {
  const passwd = fs.readFileSync('/etc/passwd', 'utf8').split('\n');
  for (const line of passwd) {
    const parts = line.split(':');
    if (parts.length < 7 || parts[6].trim() !== '/bin/false') continue;
    const username = parts[0];
    try {
      const out = execSync(`chage -l ${username}`, { encoding: 'utf8' });
      const m = out.match(/Account expires\s*:\s*(.+)/);
      const expiry = m && m[1].trim() !== 'never' ? new Date(m[1].trim()).toISOString().slice(0, 10) : null;
      if (expiry) upsert(username, 'ssh', expiry);
    } catch {}
  }
} catch {}

// --- Xray (vless/vmess/trojan/socks): "#& user expiry" marker lines ---
try {
  const cfg = fs.readFileSync('/etc/xray/config.json', 'utf8');
  const re = /^#&\s+(\S+)\s+(\S+)\s+(\S+)/gm; // #& protocol user expiry (see menu/*.sh)
  let m;
  while ((m = re.exec(cfg))) {
    upsert(m[2], m[1], m[3]);
  }
} catch {}

// --- ZIVPN: user pass expiry per line ---
try {
  const lines = fs.readFileSync('/etc/zivpn/user.txt', 'utf8').split('\n');
  for (const l of lines) {
    const p = l.trim().split(/\s+/);
    if (p.length >= 3) upsert(p[0], 'zipvpn', p[2]);
  }
} catch {}

console.log('[SYNC] Menu-created accounts synced into the web panel DB.');

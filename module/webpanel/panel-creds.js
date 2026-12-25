#!/usr/bin/env node
// CLI used by menu/webpanel-users.sh to change any panel account's
// username/password directly in the DB — works even if the panel API
// or the admin's own login is unreachable (lost/leaked credentials).
// Usage: node panel-creds.js list
//        node panel-creds.js set <current_username> [<new_username>] [<new_password>]
const path = require('path');
const DB_DIR = process.env.CT_DB_DIR || '/etc/ct/webpanel-data';
const Database = require(path.join(__dirname, 'node_modules', 'better-sqlite3'));
const bcrypt = require(path.join(__dirname, 'node_modules', 'bcryptjs'));
const db = new Database(path.join(DB_DIR, 'ct.db'));

const [, , cmd, ...args] = process.argv;

if (cmd === 'list') {
  const rows = db.prepare('SELECT username, role, status FROM admins ORDER BY role DESC, username').all();
  for (const r of rows) console.log(`${r.username}\t${r.role}\t${r.status}`);
  process.exit(0);
}

if (cmd === 'set') {
  const [currentUsername, newUsername, newPassword] = args;
  if (!currentUsername) {
    console.error('Usage: panel-creds.js set <current_username> [<new_username>] [<new_password>]');
    process.exit(1);
  }
  const admin = db.prepare('SELECT id FROM admins WHERE username = ?').get(currentUsername);
  if (!admin) {
    console.error(`No panel account named '${currentUsername}'.`);
    process.exit(1);
  }
  const updates = [];
  const params = [];
  if (newUsername) {
    const clash = db.prepare('SELECT id FROM admins WHERE username = ? AND id != ?').get(newUsername, admin.id);
    if (clash) { console.error(`Username '${newUsername}' is already taken.`); process.exit(1); }
    updates.push('username = ?'); params.push(newUsername);
  }
  if (newPassword) {
    updates.push('password_hash = ?'); params.push(bcrypt.hashSync(newPassword, 12));
  }
  if (!updates.length) { console.error('Nothing to update.'); process.exit(1); }
  updates.push("updated_at = datetime('now')");
  params.push(admin.id);
  db.prepare(`UPDATE admins SET ${updates.join(', ')} WHERE id = ?`).run(...params);
  console.log('Updated successfully.');
  process.exit(0);
}

console.error('Usage: panel-creds.js list | set <current_username> [<new_username>] [<new_password>]');
process.exit(1);

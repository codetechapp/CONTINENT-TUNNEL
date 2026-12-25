import { spawnSync } from 'child_process';
import crypto from 'crypto';
import fs from 'fs';

const XRAY_CONFIG = process.env.XRAY_CONFIG || '/etc/xray/config.json';

// ─── Input validation ─────────────────────────────────────────────────────────
/** Only allow safe alphanumeric + hyphen + underscore usernames (no shell metacharacters) */
const SAFE_USERNAME_RE = /^[a-zA-Z0-9_-]{1,32}$/;

function validateUsername(username: string): void {
  if (!SAFE_USERNAME_RE.test(username)) {
    throw new Error(
      `Invalid username '${username}': only letters, digits, hyphens and underscores allowed (max 32 chars)`
    );
  }
}

function validateDays(days: number): void {
  if (!Number.isInteger(days) || days < 1 || days > 3650) {
    throw new Error('days must be an integer between 1 and 3650');
  }
}
// ─────────────────────────────────────────────────────────────────────────────

export interface AccountResult {
  success: boolean;
  data?: Record<string, string | number>;
  error?: string;
  raw?: string;
}

// Cache IP to avoid repeated network calls
let _cachedIp = '';
function getServerIp(): string {
  if (_cachedIp) return _cachedIp;
  // Use spawnSync with safe argument list — no shell interpolation
  const result = spawnSync('curl', ['-s4', '--max-time', '5', 'https://ipv4.icanhazip.com'], {
    encoding: 'utf8',
    timeout: 6000
  });
  _cachedIp = result.stdout?.trim() || 'unknown';
  return _cachedIp;
}

function getDomain(): string {
  try {
    if (fs.existsSync('/etc/xray/domain')) {
      return fs.readFileSync('/etc/xray/domain', 'utf8').trim();
    }
    if (fs.existsSync('/root/domain')) {
      return fs.readFileSync('/root/domain', 'utf8').trim();
    }
  } catch {}
  return getServerIp();
}

function getSlowDnsPub(): string {
  try {
    if (fs.existsSync('/etc/slowdns/server.pub')) {
      return fs.readFileSync('/etc/slowdns/server.pub', 'utf8').trim();
    }
  } catch {}
  return 'N/A';
}

function getSlowDnsNsDomain(): string {
  try {
    if (fs.existsSync('/etc/slowdns/nsdomain')) {
      return fs.readFileSync('/etc/slowdns/nsdomain', 'utf8').trim();
    }
  } catch {}
  return 'N/A';
}

export function createSshAccount(username: string, password: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    // Check if user exists (safe: username is validated above)
    const check = spawnSync('id', [username], { encoding: 'utf8' });
    if (check.status === 0) {
      return { success: false, error: `User '${username}' already exists` };
    }

    // Create the user — use spawnSync for all external commands to avoid shell injection
    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();

    spawnSync('useradd', ['-e', expiry, '-s', '/bin/false', '-M', username], { encoding: 'utf8' });
    // Use chpasswd via stdin to avoid embedding credentials in command line
    spawnSync('chpasswd', [], { input: `${username}:${password}`, encoding: 'utf8' });

    const domain = getDomain();
    const myip = getServerIp();
    const pub = getSlowDnsPub();
    const dns = getSlowDnsNsDomain();
    const chageResult = spawnSync('chage', ['-l', username], { encoding: 'utf8' });
    const actualExpiry = chageResult.stdout
      .split('\n')
      .find(l => l.includes('Account expires'))
      ?.split(':')[1]?.trim() || expiry;

    return {
      success: true,
      data: {
        username,
        password,
        expiry: actualExpiry,
        host: myip,
        domain,
        ns_domain: dns,
        pub_key: pub,
        openssh_port: 22,
        dropbear_ports: '109, 143',
        stunnel_ports: '447, 777',
        ws_ntls_ports: '80, 8880',
        ws_tls_port: 443,
        udpgw_ports: '7100-7900',
        squid_ports: '3128, 8880',
        openvpn_ports: 'TCP 1194, SSL 2200, OHP 8000',
        slowdns_ports: '22,53,5300,80,443',
        udp_custom_link: `${domain}:1-65535@${username}:${password}`,
        openvpn_download: `https://${domain}:2081`,
        payload: `GET / HTTP/1.1[crlf]Host: ${domain}[crlf]Upgrade: websocket[crlf][crlf]`
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function renewSshAccount(username: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    const check = spawnSync('id', [username], { encoding: 'utf8' });
    if (check.status !== 0) {
      return { success: false, error: `User '${username}' not found` };
    }

    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();
    spawnSync('chage', ['-E', expiry, username], { encoding: 'utf8' });
    const chageResult = spawnSync('chage', ['-l', username], { encoding: 'utf8' });
    const actualExpiry = chageResult.stdout
      .split('\n')
      .find(l => l.includes('Account expires'))
      ?.split(':')[1]?.trim() || expiry;

    return { success: true, data: { username, expiry: actualExpiry } };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function deleteSshAccount(username: string): AccountResult {
  try {
    validateUsername(username);
    const check = spawnSync('id', [username], { encoding: 'utf8' });
    if (check.status !== 0) {
      return { success: false, error: `User '${username}' not found` };
    }
    spawnSync('userdel', ['--force', username], { encoding: 'utf8' });
    return { success: true, data: { username } };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function setSshAccountExpiry(username: string, date: string): AccountResult {
  try {
    validateUsername(username);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      throw new Error('Invalid date format, expected YYYY-MM-DD');
    }
    const check = spawnSync('id', [username], { encoding: 'utf8' });
    if (check.status !== 0) {
      return { success: false, error: `User '${username}' not found` };
    }
    const result = spawnSync('chage', ['-E', date, username], { encoding: 'utf8' });
    if (result.status !== 0) {
      return { success: false, error: `chage failed: ${result.stderr?.trim() || 'unknown error'}` };
    }
    return { success: true, data: { username, expiry: date } };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function suspendSshAccount(username: string): AccountResult {
  try {
    validateUsername(username);
    spawnSync('chage', ['-E', '0', username], { encoding: 'utf8' });
    return { success: true, data: { username, status: 'suspended' } };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

// ---------- Xray helpers ----------

function readXrayConfig(): Record<string, unknown> {
  if (!fs.existsSync(XRAY_CONFIG)) return {};
  try {
    const raw = fs.readFileSync(XRAY_CONFIG, 'utf8');
    try {
      return JSON.parse(raw);
    } catch {
      // Compatibility: some legacy configs contain marker lines like "#vless" or "### user date"
      const cleaned = raw
        .split('\n')
        .filter(line => !line.trim().startsWith('#'))
        .join('\n');
      return JSON.parse(cleaned);
    }
  } catch {
    return {};
  }
}

function writeXrayConfig(cfg: Record<string, unknown>): void {
  fs.writeFileSync(XRAY_CONFIG, JSON.stringify(cfg, null, 2));
  spawnSync('systemctl', ['restart', 'xray'], { encoding: 'utf8' });
}

function generateUUID(): string {
  return crypto.randomUUID();
}

type XrayInbound = {
  protocol?: string;
  tag?: string;
  streamSettings?: {
    network?: string;
    wsSettings?: { path?: string };
    grpcSettings?: { serviceName?: string };
  };
  settings?: {
    clients?: Array<{ id?: string; email?: string; flow?: string; password?: string }>;
    users?: Array<{ password?: string; email?: string }>;
    accounts?: Array<{ user?: string; pass?: string; email?: string }>;
  };
};

function findInbounds(cfg: Record<string, unknown>, protocol: string): XrayInbound[] {
  const inbounds = cfg['inbounds'] as XrayInbound[] | undefined;
  if (!inbounds) return [];
  return inbounds.filter(i => i.protocol === protocol);
}

function saveAndRestartXray(cfg: Record<string, unknown>): void {
  fs.writeFileSync(XRAY_CONFIG, JSON.stringify(cfg, null, 2));
  spawnSync('systemctl', ['restart', 'xray'], { encoding: 'utf8' });
}

function ensureEmailClient(inbound: XrayInbound, client: { id?: string; password?: string; email: string; flow?: string; alterId?: number }): void {
  inbound.settings = inbound.settings || {};
  inbound.settings.clients = inbound.settings.clients || [];
  const exists = inbound.settings.clients.some(c => c.email === client.email);
  if (!exists) {
    const toInsert: { id?: string; email?: string; flow?: string; password?: string; alterId?: number } = { email: client.email };
    if (client.id) toInsert.id = client.id;
    if (client.flow) toInsert.flow = client.flow;
    if (client.password) toInsert.password = client.password;
    if (client.alterId !== undefined) toInsert.alterId = client.alterId;
    (inbound.settings.clients as any).push(toInsert);
  }
}

function ensureShadowsocksClient(inbound: XrayInbound, username: string, password: string, method: string): void {
  inbound.settings = inbound.settings || {};
  inbound.settings.clients = inbound.settings.clients || [];
  const exists = inbound.settings.clients.some(c => c.email === username);
  if (!exists) {
    // Must match menu/socks.sh exactly: {password, method, email} — NOT
    // {user, pass, email} (that's a plain SOCKS-proxy schema, wrong here).
    (inbound.settings.clients as any).push({ password, method, email: username });
  }
}

export function createXrayVmessAccount(username: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    const cfg = readXrayConfig();
    const inbounds = findInbounds(cfg, 'vmess');
    if (!inbounds.length) return { success: false, error: 'VMess inbound not found in xray config' };

    const uuid = generateUUID();
    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();

    for (const inbound of inbounds) {
      ensureEmailClient(inbound, { id: uuid, email: username, alterId: 0 });
    }

    saveAndRestartXray(cfg);

    const domain = getDomain();
    const myip = getServerIp();

    return {
      success: true,
      data: {
        username,
        uuid,
        expiry,
        domain,
        host: myip,
        protocol: 'vmess',
        port: 443,
        network: 'ws',
        path: '/vmess',
        tls: 'tls'
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createXrayVlessAccount(username: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    const cfg = readXrayConfig();
    const inbounds = findInbounds(cfg, 'vless');
    if (!inbounds.length) return { success: false, error: 'VLESS inbound not found in xray config' };

    const uuid = generateUUID();
    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();

    for (const inbound of inbounds) {
      // No "flow" field: xtls-rprx-vision only applies to raw TCP+XTLS/REALITY
      // inbounds. This config only uses WS/gRPC transports, so setting flow
      // here made every panel-created VLESS client fail to authenticate
      // (the same bug did not exist in the menu scripts, which never set
      // flow at all — see menu/vless.sh).
      ensureEmailClient(inbound, { id: uuid, email: username });
    }

    saveAndRestartXray(cfg);

    const domain = getDomain();
    const myip = getServerIp();

    return {
      success: true,
      data: {
        username,
        uuid,
        expiry,
        domain,
        host: myip,
        protocol: 'vless',
        port: 443,
        network: 'ws',
        path: '/vless',
        tls: 'tls'
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createXrayTrojanAccount(username: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    const cfg = readXrayConfig();
    const inbounds = findInbounds(cfg, 'trojan');
    if (!inbounds.length) return { success: false, error: 'Trojan inbound not found in xray config' };

    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();
    // Same as menu/trojan.sh: the password is a random UUID generated
    // server-side, never typed by the operator.
    const password = generateUUID();

    for (const inbound of inbounds) {
      ensureEmailClient(inbound, { password, email: username });
    }

    saveAndRestartXray(cfg);

    const domain = getDomain();
    const myip = getServerIp();

    return {
      success: true,
      data: {
        username,
        password,
        expiry,
        domain,
        host: myip,
        protocol: 'trojan',
        port: 443
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createXraySocksAccount(username: string, password: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    const cfg = readXrayConfig();
    const inbounds = findInbounds(cfg, 'shadowsocks');
    if (!inbounds.length) return { success: false, error: 'SOCKS/Shadowsocks inbound not found in xray config' };

    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();
    const method = 'aes-128-gcm'; // same default cipher as menu/socks.sh
    const uuid = generateUUID(); // used as the shadowsocks password, like menu/socks.sh

    for (const inbound of inbounds) {
      ensureShadowsocksClient(inbound, username, uuid, method);
    }

    saveAndRestartXray(cfg);

    const domain = getDomain();
    const myip = getServerIp();
    return {
      success: true,
      data: {
        username,
        password: uuid,
        method,
        expiry,
        domain,
        host: myip,
        protocol: 'socks',
        port: 443
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createZipVpnAccount(username: string, password: string, days: number): AccountResult {
  try {
    validateUsername(username);
    validateDays(days);

    // Must match menu/zivpn.sh exactly: the daemon only reads passwords
    // from config.json's auth.config array. user.txt is just a local
    // username/expiry index — writing to it alone (or to non-existent
    // files like users.db/zvpn.json) never actually registers the
    // account with zivpn, which is why panel-created accounts couldn't
    // authenticate before this fix.
    const zivpnUserTxt = '/etc/zivpn/user.txt';
    const zivpnConfig = '/etc/zivpn/config.json';

    if (!fs.existsSync('/etc/zivpn') || !fs.existsSync(zivpnConfig)) {
      return { success: false, error: 'ZipVPN not installed' };
    }

    const expiryResult = spawnSync('date', ['-d', `${days} days`, '+%Y-%m-%d'], { encoding: 'utf8' });
    const expiry = expiryResult.stdout.trim();

    const cfg = JSON.parse(fs.readFileSync(zivpnConfig, 'utf8'));
    cfg.auth = cfg.auth || {};
    cfg.auth.config = cfg.auth.config || [];
    if (!cfg.auth.config.includes(password)) cfg.auth.config.push(password);
    fs.writeFileSync(zivpnConfig, JSON.stringify(cfg, null, 2));

    fs.appendFileSync(zivpnUserTxt, `${username} ${password} ${expiry}\n`);

    spawnSync('systemctl', ['restart', 'zivpn'], { encoding: 'utf8' });

    const domain = getDomain();

    return {
      success: true,
      data: {
        username,
        password,
        expiry,
        domain,
        protocol: 'zipvpn'
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createSlowDnsAccount(username: string, password: string, days: number): AccountResult {
  try {
    // SlowDNS shares SSH credentials
    const result = createSshAccount(username, password, days);
    if (!result.success) return result;

    const pub = getSlowDnsPub();
    const dns = getSlowDnsNsDomain();

    return {
      success: true,
      data: {
        ...(result.data || {}),
        protocol: 'slowdns',
        pub_key: pub,
        ns_domain: dns,
        ports: '22,53,5300,80,443'
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

export function createUdpCustomAccount(username: string, password: string, days: number): AccountResult {
  try {
    // UDPCustom uses SSH accounts
    const result = createSshAccount(username, password, days);
    if (!result.success) return result;

    const domain = getDomain();

    return {
      success: true,
      data: {
        ...(result.data || {}),
        protocol: 'udpcustom',
        udp_link: `${domain}:1-65535@${username}:${password}`
      }
    };
  } catch (err) {
    return { success: false, error: String(err) };
  }
}

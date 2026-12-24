import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { ShieldCheck, ShieldAlert, RefreshCw, Activity } from 'lucide-react';

interface LogRow {
  id: string;
  admin_username: string | null;
  action: string;
  ip_address: string | null;
  created_at: string;
  details: unknown;
}

function actionMeta(action: string): { label: string; tone: 'success' | 'destructive' | 'default' } {
  if (action === 'LOGIN') return { label: 'Login succeeded', tone: 'success' };
  if (action === 'LOGIN_FAILED') return { label: 'Login failed', tone: 'destructive' };
  if (action === 'LOGOUT') return { label: 'Logged out', tone: 'default' };
  if (action === 'CHANGE_CREDENTIALS') return { label: 'Credentials changed', tone: 'default' };
  return { label: action, tone: 'default' };
}

export default function AdminActivity() {
  const [logs, setLogs] = useState<LogRow[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.getLogs({ limit: 200 });
      setLogs(data.logs || []);
    } catch {
      setLogs([]);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const failedCount = logs.filter(l => l.action === 'LOGIN_FAILED').length;
  const successCount = logs.filter(l => l.action === 'LOGIN').length;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight flex items-center gap-2">
            <Activity className="w-6 h-6 text-primary" />
            Activity
          </h1>
          <p className="text-muted-foreground text-sm mt-1">
            Every login attempt to this panel — successful or not — with the source IP.
          </p>
        </div>
        <button onClick={load} className="btn-outline flex items-center gap-2 text-sm">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="glass-card p-5 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-success/10 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-success" />
          </div>
          <div>
            <p className="stat-value">{successCount}</p>
            <p className="text-xs text-muted-foreground">Successful logins (last 200 events)</p>
          </div>
        </div>
        <div className="glass-card p-5 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-destructive/10 flex items-center justify-center">
            <ShieldAlert className="w-5 h-5 text-destructive" />
          </div>
          <div>
            <p className="stat-value">{failedCount}</p>
            <p className="text-xs text-muted-foreground">Failed login attempts (last 200 events)</p>
          </div>
        </div>
      </div>

      <div className="glass-card overflow-hidden">
        <div className="grid grid-cols-12 gap-2 px-5 py-2 text-[11px] uppercase tracking-wide text-muted-foreground bg-secondary/20">
          <span className="col-span-3">Event</span>
          <span className="col-span-3">Username attempted</span>
          <span className="col-span-3">Source IP</span>
          <span className="col-span-3">Time</span>
        </div>
        {loading && logs.length === 0 && (
          <div className="p-8 text-center text-muted-foreground text-sm">Loading...</div>
        )}
        {!loading && logs.length === 0 && (
          <div className="p-8 text-center text-muted-foreground text-sm">No activity recorded yet.</div>
        )}
        {logs.map(log => {
          const meta = actionMeta(log.action);
          return (
            <div key={log.id} className="grid grid-cols-12 gap-2 px-5 py-3 items-center text-sm border-t border-border">
              <span className="col-span-3">
                <span className={`protocol-badge ${
                  meta.tone === 'success' ? 'border-success/30 text-success bg-success/10' :
                  meta.tone === 'destructive' ? 'border-destructive/30 text-destructive bg-destructive/10' :
                  'border-border text-muted-foreground'
                }`}>
                  {meta.label}
                </span>
              </span>
              <span className="col-span-3 font-mono truncate">{log.admin_username || '—'}</span>
              <span className="col-span-3 font-mono text-xs text-muted-foreground">{log.ip_address || '—'}</span>
              <span className="col-span-3 text-xs text-muted-foreground">{log.created_at}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

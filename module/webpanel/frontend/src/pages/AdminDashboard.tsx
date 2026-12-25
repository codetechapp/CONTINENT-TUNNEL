import { useState, useEffect } from 'react';
import { useAuth } from '@/lib/auth-context';
import { api } from '@/lib/api';
import { Users, Zap, CreditCard, Activity, ArrowUpRight, CircleDot } from 'lucide-react';

export default function AdminDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getStats()
      .then(setStats)
      .catch(() => setStats(null))
      .finally(() => setLoading(false));
  }, []);

  const metrics = [
    { label: 'Resellers', value: loading ? '—' : (stats?.resellers?.total ?? stats?.admins?.total ?? 0), icon: Users },
    { label: 'Active resellers', value: loading ? '—' : (stats?.resellers?.active ?? stats?.admins?.total ?? 0), icon: CircleDot },
    { label: 'Accounts created', value: loading ? '—' : (stats?.clients?.total ?? 0), icon: CreditCard },
    { label: 'Protocols in use', value: loading ? '—' : (stats?.protocol_stats?.length ?? 0), icon: Zap },
  ];

  const recentActions: Array<{ action: string; cnt: number }> = stats?.recent_actions ?? [];

  const summaryRows = [
    { label: 'Admins', value: stats?.admins?.total ?? '—' },
    { label: 'Active resellers', value: stats?.resellers?.active ?? '—' },
    { label: 'Inactive resellers', value: stats?.resellers?.suspended ?? '—' },
    { label: 'Active accounts', value: stats?.clients?.active ?? '—' },
    { label: 'Expired accounts', value: stats?.clients?.expired ?? '—' },
    { label: 'Distinct protocols', value: stats?.protocol_stats?.length ?? '—' },
  ];

  return (
    <div className="space-y-6">
      {/* Top bar: title + identity, no card wrapper — flat like a page header */}
      <div className="flex items-center justify-between border-b border-border pb-5">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight">Overview</h1>
          <p className="text-muted-foreground text-sm mt-1">
            Signed in as <span className="text-foreground font-mono">{user?.username}</span>
            {user?.role === 'super_admin' && <span className="ml-2 text-warning text-xs uppercase tracking-wide">Super Admin</span>}
          </p>
        </div>
      </div>

      {/* Metric strip: one bordered row split by dividers, not separate cards */}
      <div className="glass-card grid grid-cols-2 md:grid-cols-4 divide-x divide-border">
        {metrics.map(m => (
          <div key={m.label} className="p-5">
            <div className="flex items-center gap-2 text-muted-foreground mb-2">
              <m.icon className="w-3.5 h-3.5" />
              <span className="text-[11px] uppercase tracking-wide font-medium">{m.label}</span>
            </div>
            <p className="stat-value">{m.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Recent activity — list rows, no icon-blob decoration */}
        <div className="lg:col-span-3 glass-card">
          <div className="flex items-center justify-between px-5 py-4 border-b border-border">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Recent activity</h2>
            <ArrowUpRight className="w-4 h-4 text-muted-foreground" />
          </div>
          <div>
            {recentActions.length > 0 ? (
              recentActions.slice(0, 8).map((item, i) => (
                <div key={i} className="flex items-center justify-between px-5 py-3 border-b border-border last:border-0 text-sm">
                  <span className="text-foreground">{item.action}</span>
                  <span className="text-muted-foreground font-mono text-xs">{item.cnt}×</span>
                </div>
              ))
            ) : (
              <div className="px-5 py-8 text-center text-sm text-muted-foreground">No recent activity.</div>
            )}
          </div>
        </div>

        {/* System summary — plain key/value list */}
        <div className="lg:col-span-2 glass-card">
          <div className="px-5 py-4 border-b border-border">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">System summary</h2>
          </div>
          <div>
            {summaryRows.map(row => (
              <div key={row.label} className="flex justify-between items-center px-5 py-3 border-b border-border last:border-0 text-sm">
                <span className="text-muted-foreground">{row.label}</span>
                <span className="font-mono font-semibold text-foreground">{row.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

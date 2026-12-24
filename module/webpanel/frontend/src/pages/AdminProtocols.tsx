import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { Search, Trash2, RefreshCw, ChevronDown, ChevronRight, Copy, Check } from 'lucide-react';

interface ClientRow {
  id: string;
  username: string;
  protocol: string;
  status: string;
  expires_at: string;
  created_by: string;
  created_at: string;
}

const SOURCE_LABEL: Record<string, string> = {
  'menu-sync': 'Terminal menu',
};

function sourceLabel(createdBy: string): string {
  if (createdBy === 'menu-sync') return 'Terminal menu';
  if (createdBy && createdBy.toLowerCase().includes('bot')) return 'Telegram bot';
  return 'Web panel';
}

export default function AdminProtocols() {
  const [clients, setClients] = useState<ClientRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.listClients();
      setClients(data as ClientRow[]);
    } catch {
      setClients([]);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = q
      ? clients.filter(c => c.username.toLowerCase().includes(q) || c.protocol.toLowerCase().includes(q))
      : clients;
    const groups: Record<string, ClientRow[]> = {};
    for (const c of filtered) {
      const key = (c.protocol || 'other').toLowerCase();
      groups[key] = groups[key] || [];
      groups[key].push(c);
    }
    return groups;
  }, [clients, search]);

  const toggleGroup = (key: string) => setOpenGroups(prev => ({ ...prev, [key]: !prev[key] }));

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this account? This removes it from the server too.')) return;
    try {
      await api.deleteClient(id);
      load();
    } catch (e: any) {
      alert(e.message || 'Delete failed');
    }
  };

  const copyUsername = (row: ClientRow) => {
    navigator.clipboard.writeText(row.username);
    setCopiedId(row.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const totalAccounts = clients.length;
  const protocolKeys = Object.keys(grouped).sort();

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-display font-semibold tracking-tight">Protocols &amp; Accounts</h1>
          <p className="text-muted-foreground text-sm mt-1">
            {totalAccounts} account{totalAccounts !== 1 ? 's' : ''} across every protocol — created from this
            panel, the terminal menu, or the Telegram bot.
          </p>
        </div>
        <button onClick={load} className="btn-outline flex items-center gap-2 text-sm">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
        <input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search by username or protocol..."
          className="input-dark w-full pl-9"
        />
      </div>

      {loading && clients.length === 0 && (
        <div className="glass-card p-8 text-center text-muted-foreground text-sm">Loading accounts...</div>
      )}

      {!loading && protocolKeys.length === 0 && (
        <div className="glass-card p-8 text-center text-muted-foreground text-sm">No accounts found.</div>
      )}

      <div className="space-y-3">
        {protocolKeys.map(key => {
          const rows = grouped[key];
          const isOpen = openGroups[key] !== false; // default open
          return (
            <div key={key} className="glass-card overflow-hidden">
              <button
                onClick={() => toggleGroup(key)}
                className="w-full flex items-center justify-between px-5 py-4 hover:bg-secondary/40 transition-colors"
              >
                <div className="flex items-center gap-3">
                  {isOpen ? <ChevronDown className="w-4 h-4 text-muted-foreground" /> : <ChevronRight className="w-4 h-4 text-muted-foreground" />}
                  <span className="font-mono uppercase text-sm font-semibold text-primary">{key}</span>
                  <span className="protocol-badge border-border text-muted-foreground">{rows.length}</span>
                </div>
              </button>

              {isOpen && (
                <div className="border-t border-border">
                  <div className="grid grid-cols-12 gap-2 px-5 py-2 text-[11px] uppercase tracking-wide text-muted-foreground bg-secondary/20">
                    <span className="col-span-3">Username</span>
                    <span className="col-span-2">Status</span>
                    <span className="col-span-2">Expires</span>
                    <span className="col-span-3">Source</span>
                    <span className="col-span-2 text-right">Actions</span>
                  </div>
                  {rows.map(row => (
                    <div key={row.id} className="grid grid-cols-12 gap-2 px-5 py-3 items-center text-sm border-t border-border">
                      <span className="col-span-3 font-mono truncate">{row.username}</span>
                      <span className="col-span-2">
                        <span className={`protocol-badge ${row.status === 'active' ? 'border-success/30 text-success bg-success/10' : 'border-destructive/30 text-destructive bg-destructive/10'}`}>
                          {row.status}
                        </span>
                      </span>
                      <span className="col-span-2 text-muted-foreground font-mono text-xs">{row.expires_at}</span>
                      <span className="col-span-3 text-muted-foreground text-xs">{sourceLabel(row.created_by)}</span>
                      <span className="col-span-2 flex justify-end gap-2">
                        <button onClick={() => copyUsername(row)} className="p-1.5 rounded-md hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors" title="Copy username">
                          {copiedId === row.id ? <Check className="w-4 h-4 text-success" /> : <Copy className="w-4 h-4" />}
                        </button>
                        <button onClick={() => handleDelete(row.id)} className="p-1.5 rounded-md hover:bg-destructive/10 text-muted-foreground hover:text-destructive transition-colors" title="Delete account">
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

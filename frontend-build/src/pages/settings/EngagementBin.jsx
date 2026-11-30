import { useCallback, useEffect, useState } from 'react';
import { ArchiveRestore, Search, Trash2, RefreshCw } from 'lucide-react';
import toast from 'react-hot-toast';
import SettingsShell from '../../components/settings/SettingsShell';
import { engApi, settingsApi } from '../../api';
import { formatDateTime, formatBytes, getErrorMessage } from '../../utils';

export default function EngagementBin() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [retentionDays, setRetentionDays] = useState(30);
  const [savingRetention, setSavingRetention] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [binRes, retentionRes] = await Promise.all([
        engApi.binList(search ? { search } : undefined),
        settingsApi.getBinRetention(),
      ]);
      setItems(binRes.data?.data || []);
      setRetentionDays(Number(retentionRes.data?.data?.days || 30));
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => { load(); }, [load]);

  const saveRetention = async () => {
    setSavingRetention(true);
    try {
      await settingsApi.updateBinRetention(retentionDays);
      toast.success('Bin retention updated');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSavingRetention(false);
    }
  };

  const restore = async (item) => {
    try {
      await engApi.restoreFromBin(item.engagement_id);
      toast.success('Engagement restored');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const purge = async (item) => {
    const typed = prompt(`Type exactly: ${item.client_name}`);
    if (!typed) return;
    try {
      await engApi.purgeFromBin(item.engagement_id, { confirm_client_name: typed });
      toast.success('Engagement permanently deleted');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const runPurge = async (dryRun) => {
    try {
      const res = await engApi.runBinPurge(dryRun);
      const count = res.data?.data?.count || 0;
      toast.success(dryRun ? `Dry-run complete (${count} item(s))` : `Purge run complete (${count} item(s))`);
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <SettingsShell
      title="Engagement Bin"
      description="Soft-deleted engagements stay here for a retention window and can be restored by Admin."
      note="Bin is a safety net, not an archive. Use finalisation/archive policies for long-term retention obligations."
    >
      <div className="card">
        <div className="card-header"><div className="card-title">Retention policy</div></div>
        <div className="card-body" style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <label className="form-label" htmlFor="bin-retention-days" style={{ margin: 0 }}>Delete permanently after</label>
          <input
            id="bin-retention-days"
            className="input"
            style={{ width: 90 }}
            type="number"
            min={7}
            max={90}
            value={retentionDays}
            onChange={(event) => setRetentionDays(Math.max(7, Math.min(90, Number(event.target.value) || 30)))}
          />
          <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>days</span>
          <button className="btn btn-primary btn-sm" onClick={saveRetention} disabled={savingRetention}>{savingRetention ? 'Saving...' : 'Save retention'}</button>
          <button className="btn btn-outline btn-sm" onClick={() => runPurge(true)}>Dry-run purge</button>
          <button className="btn btn-outline btn-sm" onClick={() => runPurge(false)}>Run purge now</button>
        </div>
      </div>

      <div className="card">
        <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div className="card-title">Deleted engagements</div>
          <div style={{ display: 'flex', gap: 8 }}>
            <div className="searchbar" style={{ width: 260 }}>
              <Search size={14} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
              <input placeholder="Search client or FY" value={search} onChange={(event) => setSearch(event.target.value)} />
            </div>
            <button className="btn btn-outline btn-sm" onClick={load}><RefreshCw size={13} /> Refresh</button>
          </div>
        </div>

        {loading ? (
          <div className="card-body" style={{ color: 'var(--text-muted)' }}>Loading Bin...</div>
        ) : items.length === 0 ? (
          <div className="empty-state" style={{ padding: 30 }}>
            <div className="empty-state-title">Bin is empty</div>
            <div className="empty-state-sub">Deleted engagements stay here for 30 days.</div>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Client</th>
                  <th>FY</th>
                  <th>Deleted on</th>
                  <th>Deleted by</th>
                  <th>Reason</th>
                  <th>Days left</th>
                  <th>Files</th>
                  <th>Size</th>
                  <th aria-label="Actions"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.engagement_id}>
                    <td><b>{item.client_name}</b></td>
                    <td>{item.financial_year}</td>
                    <td>{formatDateTime(item.deleted_at)}</td>
                    <td>{item.deleted_by || '—'}</td>
                    <td>{item.delete_reason || '—'}</td>
                    <td>{item.days_remaining ?? '—'}</td>
                    <td>{item.file_count ?? 0}</td>
                    <td>{formatBytes(item.size_bytes || 0)}</td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }}>
                        <button className="btn btn-outline btn-sm" onClick={() => restore(item)}><ArchiveRestore size={13} /> Restore</button>
                        <button className="btn btn-outline btn-sm" onClick={() => purge(item)}><Trash2 size={13} /> Delete permanently</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </SettingsShell>
  );
}

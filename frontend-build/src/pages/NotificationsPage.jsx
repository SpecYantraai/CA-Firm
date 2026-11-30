import { useEffect, useMemo, useState } from 'react';
import { Bell, CheckCheck } from 'lucide-react';
import { notificationApi } from '../api';
import { usePersistentState } from '../preferences';
import { formatDateTime, timeAgo } from '../utils';
import toast from 'react-hot-toast';

export default function NotificationsPage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const prefScope = useMemo(() => ({ type: 'page', page: 'notifications' }), []);
  const [page, setPage] = usePersistentState('page', 1, {
    scope: prefScope,
    session: true,
    sync: false,
    validate: (value) => Number.isInteger(value) && value > 0,
  });
  const [filter, setFilter] = usePersistentState('filter', 'all', {
    scope: prefScope,
    sync: true,
    enum: ['all', 'unread', 'needs_action'],
  });
  const [meta, setMeta] = useState({ total: 0, page: 1, page_size: 25 });

  const load = async (nextPage = page, nextFilter = filter) => {
    setLoading(true);
    try {
      const res = await notificationApi.list({ page: nextPage, page_size: 25, filter: nextFilter });
      setItems(res.data?.data || []);
      setMeta(res.data?.meta || { total: 0, page: nextPage, page_size: 25 });
      setPage(nextPage);
    } catch {
      toast.error('Could not load notifications');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(page, filter); }, [page, filter]);

  const markAllRead = async () => {
    try {
      await notificationApi.markAllRead(false);
      await load(page, filter);
      toast.success('Notifications marked as read');
    } catch {
      toast.error('Could not update notifications');
    }
  };

  const totalPages = Math.max(1, Math.ceil((meta.total || 0) / (meta.page_size || 25)));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      <div className="page-header">
        <div className="page-header-left">
          <h1 className="page-title">Notifications</h1>
          <p className="page-subtitle">Updates that may need your attention.</p>
        </div>
        <div className="page-actions">
          <select className="select" value={filter} onChange={(event) => { setFilter(event.target.value); setPage(1); }}>
            <option value="all">All</option>
            <option value="unread">Unread</option>
            <option value="needs_action">Needs action</option>
          </select>
          <button className="btn btn-outline" onClick={markAllRead}><CheckCheck size={14} /> Mark all read</button>
        </div>
      </div>

      <div className="page-body">
        {loading ? (
          <div style={{ color: 'var(--text-muted)' }}>Loading notifications...</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon"><Bell size={22} /></div>
            <div className="empty-state-title">No new notifications</div>
            <div className="empty-state-sub">You're all caught up.</div>
          </div>
        ) : (
          <div className="card">
            <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {items.map(item => (
                <div key={item.notification_id} className="activity-item" style={{ borderBottom: '1px solid var(--border)', paddingBottom: 8 }}>
                  <div className="activity-body">
                    <div className="activity-label">{item.title}</div>
                    {item.message && <div className="activity-sub">{item.message}</div>}
                    <div className="activity-sub">
                      <span>{timeAgo(item.created_at)}</span>
                      <span className="activity-dot">·</span>
                      <span>{formatDateTime(item.created_at)}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="card-foot" style={{ display: 'flex', justifyContent: 'space-between' }}>
              <button className="btn btn-outline btn-sm" disabled={page <= 1} onClick={() => load(page - 1)}>Previous</button>
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Page {page} of {totalPages}</span>
              <button className="btn btn-outline btn-sm" disabled={page >= totalPages} onClick={() => load(page + 1)}>Next</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

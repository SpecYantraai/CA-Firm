import { useEffect, useMemo, useState } from 'react';
import { Inbox } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { notificationApi } from '../api';
import { usePersistentState } from '../preferences';
import { timeAgo } from '../utils';
import toast from 'react-hot-toast';

export default function ReviewsQueuePage() {
  const [allItems, setAllItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const prefScope = useMemo(() => ({ type: 'page', page: 'reviews' }), []);
  const [showUnreadOnly, setShowUnreadOnly] = usePersistentState('showUnreadOnly', true, { scope: prefScope, sync: true });
  const [sort, setSort] = usePersistentState('sort', 'newest', { scope: prefScope, sync: true, enum: ['newest', 'oldest'] });

  const load = async () => {
    setLoading(true);
    try {
      const res = await notificationApi.list({ filter: 'needs_action', page: 1, page_size: 50 });
      const all = res.data?.data || [];
      setAllItems(all.filter(item => item.category === 'review'));
    } catch {
      toast.error('Could not load review queue');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const items = useMemo(() => {
    const next = showUnreadOnly ? allItems.filter((item) => !item.is_read) : allItems;
    return [...next].sort((a, b) => {
      const left = new Date(a.created_at || 0).getTime();
      const right = new Date(b.created_at || 0).getTime();
      return sort === 'newest' ? right - left : left - right;
    });
  }, [allItems, showUnreadOnly, sort]);

  const openItem = async (item) => {
    try {
      if (!item.is_read) await notificationApi.markRead(item.notification_id);
    } catch {
      // Continue navigation even if mark-read fails.
    }
    navigate(item.action_url || '/engagements');
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      <div className="page-header">
        <div className="page-header-left">
          <h1 className="page-title">Review Queue</h1>
          <p className="page-subtitle">Items awaiting your review action.</p>
        </div>
        <div className="page-actions">
          <label className="check-control" style={{ marginRight: 8 }}>
            <input type="checkbox" checked={showUnreadOnly} onChange={(event) => setShowUnreadOnly(event.target.checked)} />
            <span><strong>Unread only</strong></span>
          </label>
          <select className="select" value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
        </div>
      </div>

      <div className="page-body">
        {loading ? (
          <div style={{ color: 'var(--text-muted)' }}>Loading review queue...</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon"><Inbox size={22} /></div>
            <div className="empty-state-title">No reviews pending</div>
            <div className="empty-state-sub">You're all caught up.</div>
          </div>
        ) : (
          <div className="card">
            <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {items.map(item => (
                <button key={item.notification_id} className="dash-row" onClick={() => openItem(item)}>
                  <span className="mini-mark"><Inbox size={14} /></span>
                  <div className="dash-row-main">
                    <b>{item.title}</b>
                    <span>{item.message || 'Open review item'}</span>
                  </div>
                  <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{timeAgo(item.created_at)}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

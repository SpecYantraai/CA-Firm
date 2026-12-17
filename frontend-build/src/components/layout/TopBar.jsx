import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { notificationApi } from '../../api';
import { useAppStore, useUIStore } from '../../store';
import { Menu, PanelLeft, Search, Bell, Inbox, ChevronRight, CheckCheck } from 'lucide-react';
import { timeAgo } from '../../utils';

const TITLES = {
  '/': 'Dashboard',
  '/engagements': 'Engagements',
  '/search': 'Search',
  '/notifications': 'Notifications',
  '/reviews': 'Review Queue',
  '/users': 'Users',
  '/settings': 'Settings',
  '/settings/ai-agents': 'AI Agents',
  '/design-system': 'Design System',
};

const ACCOUNT_LABELS = {
  profile: 'Profile',
  'sign-off': 'Sign-off identity',
  work: 'My work',
  preferences: 'Appearance & preferences',
  security: 'Security',
  notifications: 'Notifications',
  shortcuts: 'Keyboard shortcuts',
};

const SETTINGS_LABELS = {
  firm: 'Firm profile',
  roles: 'Roles & permissions',
  templates: 'Engagement templates',
  retention: 'Retention & data handling',
  bin: 'Engagement Bin',
  'documents/editor': 'Document Editor',
  'documents/storage': 'Storage',
  'documents/numbering': 'File naming & numbering',
  'ai-status': 'Model & provider status',
  'security/sessions': 'Sessions policy',
  'security/audit': 'Audit trail export',
  'security/signoff': 'Sign-off rules',
};

export default function TopBar({ onToggleMobileNav }) {
  const location = useLocation();
  const navigate = useNavigate();
  const currentEngagement = useAppStore((s) => s.currentEngagement);
  const toggleSidebar = useUIStore((s) => s.toggleSidebar);
  const setCommandOpen = useUIStore((s) => s.setCommandOpen);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifFilter, setNotifFilter] = useState('all');
  const [notifications, setNotifications] = useState([]);
  const [counts, setCounts] = useState({ unread_count: 0, needs_action_count: 0, review_count: 0 });
  const panelRef = useRef(null);

  const path = location.pathname;
  const crumbs = [];
  if (path.startsWith('/engagements/')) {
    crumbs.push({ label: 'Engagements', to: '/engagements' });
    if (currentEngagement) {
      crumbs.push({ label: currentEngagement.client_name, to: `/engagements/${currentEngagement.engagement_id}` });
      crumbs.push({ label: `FY ${currentEngagement.financial_year}` });
    } else {
      crumbs.push({ label: 'Engagement' });
    }
  } else if (path.startsWith('/account')) {
    crumbs.push({ label: 'Account', to: '/account' });
    const sub = path.replace('/account/', '').replace('/account', '');
    if (sub && ACCOUNT_LABELS[sub]) crumbs.push({ label: ACCOUNT_LABELS[sub] });
  } else if (path === '/settings/ai-agents') {
    crumbs.push({ label: 'Settings', to: '/settings' }, { label: 'AI Agents' });
  } else if (path.startsWith('/settings')) {
    crumbs.push({ label: 'Settings', to: '/settings' });
    const sub = path.replace('/settings/', '').replace('/settings', '');
    if (sub && SETTINGS_LABELS[sub]) crumbs.push({ label: SETTINGS_LABELS[sub] });
  } else {
    crumbs.push({ label: TITLES[path] || 'Specentra' });
  }

  const pendingReviews = counts.review_count || 0;
  const isMac = typeof navigator !== 'undefined' && /Mac|iP(hone|ad|od)/.test(navigator.platform || '');

  const loadCounts = async () => {
    try {
      const res = await notificationApi.counts();
      setCounts(res.data || { unread_count: 0, needs_action_count: 0, review_count: 0 });
    } catch {
      // Keep top bar resilient if notifications are unavailable.
    }
  };

  const loadNotifications = async (activeFilter = notifFilter) => {
    try {
      const res = await notificationApi.list({ filter: activeFilter, page: 1, page_size: 20 });
      setNotifications(res.data?.data || []);
      const meta = res.data?.meta || {};
      setCounts(prev => ({
        ...prev,
        unread_count: Number(meta.unread_count ?? prev.unread_count ?? 0),
        needs_action_count: Number(meta.needs_action_count ?? prev.needs_action_count ?? 0),
      }));
    } catch {
      setNotifications([]);
    }
  };

  useEffect(() => {
    let timer;
    const tick = () => {
      if (typeof document !== 'undefined' && document.hidden) return;
      loadCounts();
      if (notifOpen) loadNotifications();
    };
    tick();
    timer = window.setInterval(tick, 30000);
    return () => window.clearInterval(timer);
  }, [notifOpen]);

  useEffect(() => {
    if (!notifOpen) return;
    loadNotifications(notifFilter);
  }, [notifOpen, notifFilter]);

  useEffect(() => {
    const onDocClick = (event) => {
      if (!panelRef.current) return;
      if (!panelRef.current.contains(event.target)) setNotifOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const groupedNotifications = useMemo(() => {
    const today = [];
    const earlier = [];
    const startOfToday = new Date();
    startOfToday.setHours(0, 0, 0, 0);
    for (const row of notifications) {
      const created = row.created_at ? new Date(row.created_at) : null;
      if (created && created >= startOfToday) today.push(row);
      else earlier.push(row);
    }
    return { today, earlier };
  }, [notifications]);

  const openNotification = async (item) => {
    if (!item.is_read) {
      try { await notificationApi.markRead(item.notification_id); } catch { /* no-op */ }
    }
    setNotifOpen(false);
    loadCounts();
    if (item.action_url) navigate(item.action_url);
  };

  const markAllRead = async () => {
    try {
      await notificationApi.markAllRead(false);
      await loadCounts();
      await loadNotifications();
    } catch {
      // Keep panel usable on transient failures.
    }
  };

  return (
    <header className="app-topbar">
      <div className="topbar-left">
        <button className="topbar-toggle mobile-only" onClick={onToggleMobileNav} aria-label="Open navigation"><Menu size={18} /></button>
        <button className="topbar-toggle desktop-only" onClick={toggleSidebar} aria-label="Toggle sidebar"><PanelLeft size={18} /></button>
        <nav className="breadcrumbs" aria-label="Breadcrumb">
          {crumbs.map((c, i) => (
            <Fragment key={i}>
              {i > 0 && <ChevronRight size={13} className="crumb-sep" />}
              {c.to && i < crumbs.length - 1
                ? <button onClick={() => navigate(c.to)}>{c.label}</button>
                : <span className="crumb-current">{c.label}</span>}
            </Fragment>
          ))}
        </nav>
      </div>
      <div className="topbar-right">
        <button className="cmdk-trigger" onClick={() => setCommandOpen(true)} aria-label="Open command palette">
          <Search size={15} />
          <span className="cmdk-trigger-label">Search…</span>
          <span className="kbd">{isMac ? '⌘' : 'Ctrl'}</span><span className="kbd">K</span>
        </button>
        <button
          className={`topbar-pending ${pendingReviews === 0 ? 'is-zero' : ''} tip`}
          data-tip="Awaiting your review"
          onClick={() => navigate('/reviews')}
        >
          <Inbox size={15} /><span className="lbl">Reviews</span><span className="cnt">{pendingReviews}</span>
        </button>
        <div style={{ position: 'relative' }} ref={panelRef}>
          <button className="topbar-icon tip" data-tip="Notifications" aria-label="Notifications" onClick={() => setNotifOpen(v => !v)}>
            <Bell size={17} />
            {counts.unread_count > 0 && <span className="dot" />}
          </button>
          {notifOpen && (
            <div className="menu" style={{ position: 'absolute', right: 0, top: 'calc(100% + 8px)', width: 360, maxHeight: 520, overflow: 'auto', zIndex: 40 }}>
              <div className="menu-label" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span>Notifications</span>
                <button className="btn btn-ghost btn-xs" onClick={markAllRead}><CheckCheck size={13} /> Mark all read</button>
              </div>
              <div style={{ display: 'flex', gap: 6, padding: '0 10px 8px' }}>
                {[['all', 'All'], ['unread', 'Unread'], ['needs_action', 'Needs my action']].map(([value, label]) => (
                  <button
                    key={value}
                    className={`btn btn-xs ${notifFilter === value ? 'btn-navy' : 'btn-outline'}`}
                    onClick={() => setNotifFilter(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {notifications.length === 0 ? (
                <div style={{ padding: 16 }}>
                  <div className="empty-state-title" style={{ fontSize: 14 }}>No new notifications</div>
                  <div className="empty-state-sub" style={{ fontSize: 12 }}>You're all caught up.</div>
                </div>
              ) : (
                <>
                  {groupedNotifications.today.length > 0 && (
                    <>
                      <div className="menu-label">Today</div>
                      {groupedNotifications.today.map(item => (
                        <button key={item.notification_id} className="menu-item" onClick={() => openNotification(item)}>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: 2, alignItems: 'flex-start' }}>
                            <strong style={{ color: item.is_read ? 'var(--text-secondary)' : 'var(--text-primary)' }}>{item.title}</strong>
                            {item.message && <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{item.message}</span>}
                            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{timeAgo(item.created_at)}</span>
                          </div>
                        </button>
                      ))}
                    </>
                  )}
                  {groupedNotifications.earlier.length > 0 && (
                    <>
                      <div className="menu-label">Earlier</div>
                      {groupedNotifications.earlier.map(item => (
                        <button key={item.notification_id} className="menu-item" onClick={() => openNotification(item)}>
                          <div style={{ display: 'flex', flexDirection: 'column', gap: 2, alignItems: 'flex-start' }}>
                            <strong style={{ color: item.is_read ? 'var(--text-secondary)' : 'var(--text-primary)' }}>{item.title}</strong>
                            {item.message && <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{item.message}</span>}
                            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{timeAgo(item.created_at)}</span>
                          </div>
                        </button>
                      ))}
                    </>
                  )}
                </>
              )}
              <div className="menu-sep" />
              <button className="menu-item" onClick={() => { setNotifOpen(false); navigate('/notifications'); }}>View all</button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

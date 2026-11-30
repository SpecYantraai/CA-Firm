import { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { engApi, settingsApi, riskAgentApi, userApi } from '../api';
import { useAuthStore, useAppStore } from '../store';
import { usePersistentState } from '../preferences';
import { statusBadgeClass, engagementTypeName } from '../utils';
import {
  FolderOpen, CheckCircle2, Plus, Building2, ArrowRight,
  ShieldCheck, Sparkles, Inbox, EyeOff, ChevronDown, ChevronRight, Circle,
} from 'lucide-react';

export default function DashboardPage() {
  const user = useAuthStore(s => s.user);
  const { setCurrentEngagement } = useAppStore();
  const navigate = useNavigate();
  const [engagements, setEngagements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [setup, setSetup] = useState({
    firmProfile: false,
    usersRoles: false,
    kbUpload: false,
    aiProvider: false,
    documentEditor: false,
  });
  const prefScope = useMemo(() => ({ type: 'page', page: 'dashboard' }), []);
  const [hiddenCards, setHiddenCards] = usePersistentState('hiddenCards', [], {
    scope: prefScope,
    sync: true,
    validate: (value) => Array.isArray(value) && value.every((item) => typeof item === 'string'),
  });
  const [collapsedCards, setCollapsedCards] = usePersistentState('collapsedCards', [], {
    scope: prefScope,
    sync: true,
    validate: (value) => Array.isArray(value) && value.every((item) => typeof item === 'string'),
  });

  useEffect(() => {
    engApi.list()
      .then(r => setEngagements(r.data || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    Promise.all([
      settingsApi.firmProfile().catch(() => ({ data: {} })),
      userApi.list().catch(() => ({ data: [] })),
      riskAgentApi.configuration().catch(() => ({ data: {} })),
      settingsApi.agentModel().catch(() => ({ data: {} })),
      settingsApi.editor().catch(() => ({ data: {} })),
    ]).then(([firmRes, usersRes, riskCfgRes, agentRes, editorRes]) => {
      const firm = firmRes.data || {};
      const users = usersRes.data || [];
      const risk = riskCfgRes.data || {};
      const agent = agentRes.data || {};
      const editor = editorRes.data || {};
      setSetup({
        firmProfile: Boolean((firm.firm_name || '').trim() && firm.frn),
        usersRoles: users.length >= 2,
        kbUpload: Boolean(risk.knowledge_base?.loaded),
        aiProvider: Boolean(agent.enabled && (agent.model || '').trim()),
        documentEditor: Boolean(editor.provider && editor.provider !== 'none'),
      });
    });
  }, []);

  const canCreate = ['Audit Manager', 'Partner', 'Admin'].includes(user?.role);
  const count = (status) => engagements.filter(e => e.status === status).length;
  const total = engagements.length;

  const phases = [
    { key: 'Active', label: 'Active', color: 'var(--green)' },
    { key: 'Under Review', label: 'Under review', color: 'var(--amber)' },
    { key: 'Finalised', label: 'Finalised', color: 'var(--blue)' },
    { key: 'Archived', label: 'Archived', color: 'var(--text-muted)' },
  ];

  const recent = useMemo(
    () => [...engagements].sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0)).slice(0, 6),
    [engagements]
  );

  const openEngagement = (eng) => {
    setCurrentEngagement(eng);
    navigate(`/engagements/${eng.engagement_id}`);
  };

  const firstName = (user?.full_name || '').split(' ')[0] || 'there';
  const setupItems = [
    { key: 'firmProfile', label: 'Complete firm profile', route: '/settings/firm' },
    { key: 'usersRoles', label: 'Set users and roles', route: '/users' },
    { key: 'kbUpload', label: 'Upload knowledge base', route: '/settings/ai-agents' },
    { key: 'aiProvider', label: 'Test AI provider', route: '/settings/ai-agents' },
    { key: 'documentEditor', label: 'Configure document editor', route: '/settings/documents/editor' },
  ];
  const setupComplete = setupItems.every((item) => setup[item.key]);
  const isHidden = (key) => hiddenCards.includes(key);
  const isCollapsed = (key) => collapsedCards.includes(key);
  const toggleHidden = (key) => {
    setHiddenCards((prev) => prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]);
  };
  const toggleCollapsed = (key) => {
    setCollapsedCards((prev) => prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]);
  };
  const resetCards = () => {
    setHiddenCards([]);
    setCollapsedCards([]);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      <div className="page-header">
        <div className="page-header-left">
          <h1 className="page-title">Welcome back, {firstName}</h1>
          <p className="page-subtitle">{user?.role} · Here is where your attention is needed today.</p>
        </div>
        <div className="page-actions">
          {canCreate && (
            <button className="btn btn-primary" onClick={() => navigate('/engagements?create=1')}>
              <Plus size={15} /> New engagement
            </button>
          )}
          {(hiddenCards.length > 0 || collapsedCards.length > 0) && (
            <button className="btn btn-outline" onClick={resetCards}>Reset dashboard layout</button>
          )}
        </div>
      </div>

      <div className="page-body">
        <div className="stats-grid">
          <StatCard label="Total engagements" value={total} loading={loading} />
          <StatCard label="Active" value={count('Active')} loading={loading} tone="green" />
          <StatCard label="Under review" value={count('Under Review')} loading={loading} tone="amber" />
          <StatCard label="Archived" value={count('Archived')} loading={loading} tone="muted" />
        </div>

        <div className="dash-grid">
          <div className="dash-stack">
            {!isHidden('phase') && <section className="card">
              <div className="card-header">
                <div className="card-title">Engagements by phase</div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleCollapsed('phase')}>
                    {isCollapsed('phase') ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                  </button>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleHidden('phase')}><EyeOff size={12} /></button>
                  <button className="btn btn-ghost btn-xs" onClick={() => navigate('/engagements')}>View all <ArrowRight size={12} /></button>
                </div>
              </div>
              {!isCollapsed('phase') && (loading ? (
                <div style={{ padding: 16 }}>
                  {[0, 1, 2, 3].map(i => <div className="skeleton skeleton-line" key={i} style={{ margin: '12px 0' }} />)}
                </div>
              ) : total === 0 ? (
                <div className="dash-note">No engagements yet — phases will populate as audit files are created.</div>
              ) : (
                <div className="phase-list">
                  {phases.map(p => {
                    const n = count(p.key);
                    const pct = total ? Math.round((n / total) * 100) : 0;
                    return (
                      <div className="phase-row" key={p.key}>
                        <span className="phase-name"><span className="phase-dot" style={{ background: p.color }} />{p.label}</span>
                        <div className="progress"><span style={{ width: `${pct}%`, background: p.color }} /></div>
                        <span className="phase-count">{n}</span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </section>}

            {!isHidden('recent') && <section className="card">
              <div className="card-header">
                <div className="card-title">Recent engagements</div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleCollapsed('recent')}>
                    {isCollapsed('recent') ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                  </button>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleHidden('recent')}><EyeOff size={12} /></button>
                </div>
              </div>
              {!isCollapsed('recent') && (loading ? (
                <div style={{ padding: 16 }}>
                  {[0, 1, 2].map(i => (
                    <div style={{ display: 'flex', gap: 12, alignItems: 'center', padding: '8px 0' }} key={i}>
                      <div className="skeleton skeleton-circle" style={{ width: 28, height: 28 }} />
                      <div style={{ flex: 1 }}><div className="skeleton skeleton-text" style={{ width: '50%' }} /></div>
                    </div>
                  ))}
                </div>
              ) : recent.length === 0 ? (
                <div className="empty-state" style={{ padding: 30 }}>
                  <div className="empty-state-icon"><FolderOpen size={22} /></div>
                  <div className="empty-state-title">No engagements yet</div>
                  <div className="empty-state-sub">Create your first audit engagement to get started.</div>
                </div>
              ) : (
                <div className="dash-list">
                  {recent.map(eng => (
                    <button className="dash-row" key={eng.engagement_id} onClick={() => openEngagement(eng)}>
                      <span className="mini-mark"><Building2 size={15} /></span>
                      <div className="dash-row-main">
                        <b>{eng.client_name}</b>
                        <span>{engagementTypeName(eng.engagement_type)} · FY {eng.financial_year}</span>
                      </div>
                      <span className={statusBadgeClass(eng.status)}>{eng.status}</span>
                      <ArrowRight size={15} style={{ color: 'var(--text-muted)' }} />
                    </button>
                  ))}
                </div>
              ))}
            </section>}
          </div>

          <aside className="dash-stack">
            {!setupComplete && <section className="card">
              <div className="card-header">
                <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 7 }}><Sparkles size={15} /> First-run setup checklist</div>
              </div>
              <div className="dash-list">
                {setupItems.map((item) => {
                  const done = setup[item.key];
                  return (
                    <button className="dash-row" key={item.key} onClick={() => navigate(item.route)}>
                      <span className="mini-mark" style={{ background: done ? 'var(--approved-bg)' : 'var(--bg-subtle)' }}>
                        {done ? <CheckCircle2 size={14} /> : <Circle size={14} />}
                      </span>
                      <div className="dash-row-main">
                        <b>{item.label}</b>
                        <span>{done ? 'Completed' : 'Pending'}</span>
                      </div>
                      <ArrowRight size={15} style={{ color: 'var(--text-muted)' }} />
                    </button>
                  );
                })}
              </div>
            </section>}

            {!isHidden('review') && <section className="card">
              <div className="card-header">
                <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 7 }}><Inbox size={15} /> Awaiting your review</div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleCollapsed('review')}>
                    {isCollapsed('review') ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                  </button>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleHidden('review')}><EyeOff size={12} /></button>
                </div>
              </div>
              {!isCollapsed('review') && <div className="caught-up">
                <div className="caught-up-icon"><CheckCircle2 size={22} /></div>
                <div className="empty-state-title" style={{ fontSize: 14 }}>You&rsquo;re all caught up</div>
                <div className="empty-state-sub" style={{ fontSize: 12.5 }}>Gate reviews (G0&ndash;G3) awaiting your approval will appear here once the agent pipeline is active.</div>
              </div>}
            </section>}

            {!isHidden('insights') && <section className="ai-surface">
              <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 6 }}>
                <button className="btn btn-ghost btn-xs" onClick={() => toggleHidden('insights')}><EyeOff size={12} /></button>
              </div>
              <div className="ai-label"><Sparkles size={12} /> AI insights</div>
              <p style={{ fontSize: 13, color: 'var(--text-primary)', margin: '8px 0 6px', lineHeight: 1.5 }}>
                Agent-generated highlights will surface here — risk flags, missing evidence and planning suggestions.
              </p>
              <p style={{ fontSize: 11.5, color: 'var(--text-muted)', lineHeight: 1.5 }}>
                Agents prepare and recommend. You evaluate, challenge and approve.
              </p>
            </section>}

            {!isHidden('quality') && <section className="card">
              <div className="card-header">
                <div className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 7 }}><ShieldCheck size={15} /> Firm quality</div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleCollapsed('quality')}>
                    {isCollapsed('quality') ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                  </button>
                  <button className="btn btn-ghost btn-xs" onClick={() => toggleHidden('quality')}><EyeOff size={12} /></button>
                </div>
              </div>
              {!isCollapsed('quality') && <div className="af-compliance-grid">
                <div><CheckCircle2 size={16} /><span>Soft-delete retention</span></div>
                <div><CheckCircle2 size={16} /><span>Permanent attribution</span></div>
                <div><CheckCircle2 size={16} /><span>Review notes tracked</span></div>
                <div><CheckCircle2 size={16} /><span>Version history active</span></div>
              </div>}
            </section>}
          </aside>
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value, loading, tone }) {
  const toneColor = tone === 'green' ? 'var(--green)' : tone === 'amber' ? 'var(--amber)' : tone === 'muted' ? 'var(--text-muted)' : 'var(--brand)';
  return (
    <div className="stat-card" style={{ borderTop: `2px solid ${toneColor}` }}>
      <div className="stat-label">{label}</div>
      {loading ? <div className="skeleton skeleton-line" style={{ width: 40, height: 26, marginTop: 4 }} /> : <div className="stat-value">{value}</div>}
    </div>
  );
}

/* eslint-disable react-hooks/set-state-in-effect, react-hooks/exhaustive-deps */
import { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { engApi, folderApi, userApi, wpApi, riskAgentApi } from '../api';
import { useAuthStore, useAppStore } from '../store';
import { usePersistentState } from '../preferences';
import { statusBadgeClass, getErrorMessage, formatDate, formatDateTime, formatBytes, downloadBlob, humanizeSlug } from '../utils';
import {
  ChevronDown, ChevronRight, Folder, FolderOpen, FileText, FileSpreadsheet,
  FileImage, File as FileIcon, FolderPlus, Sparkles,
  Upload, Plus, RotateCcw, Archive, CheckSquare, Activity,
  Lock, Unlock, Trash2, Send, ShieldAlert, AlertTriangle, CheckCircle2,
  PackageCheck, Download, PenLine, X, ClipboardList, Bell, MessageCircle,
  Paperclip, CalendarClock, UserRound, Search
} from 'lucide-react';
import toast from 'react-hot-toast';
import WPDetailPanel from '../components/wps/WPDetailPanel';
import { ScrollArea } from '../components/common/Resizable';
import UploadModal from '../components/wps/UploadModal';
import CreateFolderModal from '../components/folders/CreateFolderModal';
import ClosureChecklistModal from '../components/closure/ClosureChecklistModal';
import RollForwardModal from '../components/engagements/RollForwardModal';
import RiskAssessmentPanel from '../components/agents/RiskAssessmentPanel';

/* ---- File Explorer helpers ------------------------------------------------- */
function fileMeta(filename) {
  const ext = (filename || '').split('.').pop().toLowerCase();
  if (['xlsx', 'xls', 'xlsm', 'csv'].includes(ext)) return { Icon: FileSpreadsheet, color: 'var(--green)' };
  if (['doc', 'docx', 'rtf', 'odt'].includes(ext)) return { Icon: FileText, color: 'var(--blue)' };
  if (['pdf'].includes(ext)) return { Icon: FileIcon, color: 'var(--red)' };
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'].includes(ext)) return { Icon: FileImage, color: 'var(--purple)' };
  return { Icon: FileText, color: 'var(--text-muted)' };
}

const WP_PILL = {
  'Draft': { cls: 'pill-notstarted', label: 'Draft' },
  'Submitted': { cls: 'pill-progress', label: 'Submitted' },
  'Under Review': { cls: 'pill-reviewed', label: 'Under review' },
  'Review Notes Raised': { cls: 'pill-blocked', label: 'Notes raised' },
  'Finalised': { cls: 'pill-approved', label: 'Finalised' },
};
function WpPill({ status }) {
  const m = WP_PILL[status] || { cls: 'pill-notstarted', label: status || '—' };
  return <span className={`pill ${m.cls}`}>{m.label}</span>;
}

function WpAvatars({ wp }) {
  const roles = [
    { ini: wp.prepared_by_initials, role: 'Preparer' },
    { ini: wp.reviewer1_initials, role: 'Reviewer 1' },
    { ini: wp.reviewer2_initials, role: 'Reviewer 2' },
  ].filter(a => a.ini);
  if (roles.length === 0) return null;
  return (
    <span className="wp-avatars">
      {roles.map((a, i) => <span key={i} className="avatar tip" data-tip={`${a.role}: ${a.ini}`}>{a.ini}</span>)}
    </span>
  );
}

function collectWPs(section) {
  const out = [];
  const walk = (f) => { (f.working_papers || []).forEach(w => out.push(w)); (f.children || []).forEach(walk); };
  (section.folders || []).forEach(walk);
  return out;
}
function wpProgress(wps) {
  const total = wps.length;
  const finalised = wps.filter(w => w.review_status === 'Finalised').length;
  const inReview = wps.filter(w => ['Submitted', 'Under Review', 'Review Notes Raised'].includes(w.review_status)).length;
  return { total, finalised, inReview, pct: total ? Math.round((finalised / total) * 100) : 0 };
}

function wpStageBreakdown(wps) {
  const total = wps.length || 0;
  const buckets = {
    notStarted: wps.filter((wp) => wp.review_status === 'Draft' && !wp.prepared_at).length,
    prepared: wps.filter((wp) => wp.review_status === 'Draft' && wp.prepared_at).length,
    inProgress: wps.filter((wp) => wp.review_status === 'Submitted').length,
    reviewed: wps.filter((wp) => ['Under Review', 'Review Notes Raised'].includes(wp.review_status)).length,
    approved: wps.filter((wp) => wp.review_status === 'Finalised').length,
  };
  const pct = (value) => (total ? Math.round((value / total) * 100) : 0);
  return {
    total,
    ...buckets,
    pct: {
      notStarted: pct(buckets.notStarted),
      prepared: pct(buckets.prepared),
      inProgress: pct(buckets.inProgress),
      reviewed: pct(buckets.reviewed),
      approved: pct(buckets.approved),
    },
  };
}

function findWpById(treeData, wpId) {
  if (!treeData || !wpId) return null;
  const walkFolder = (folder) => {
    for (const wp of folder.working_papers || []) {
      if (wp.wp_id === wpId) return wp;
    }
    for (const child of folder.children || []) {
      const found = walkFolder(child);
      if (found) return found;
    }
    return null;
  };
  for (const section of Object.values(treeData)) {
    for (const folder of section.folders || []) {
      const found = walkFolder(folder);
      if (found) return found;
    }
  }
  return null;
}

function FolderNode({ folder, depth = 0, engagementId, onSelectWP, onRefresh, archived, locked, selectedWpIds, onToggleWP, isFolderOpen, onToggle }) {
  const [showUpload, setShowUpload] = useState(false);
  const [showCreateFolder, setShowCreateFolder] = useState(false);
  const user = useAuthStore(s => s.user);
  const canUpload = !archived && !locked && !['EQCR Reviewer'].includes(user?.role);
  const open = isFolderOpen?.(folder.folder_id, depth) ?? (depth === 0);

  const indent = depth * 18;
  const childCount = (folder.children?.length || 0) + (folder.working_papers?.length || 0);

  return (
    <div>
      {showUpload && (
        <UploadModal
          engagementId={engagementId}
          folderId={folder.folder_id}
          onClose={() => setShowUpload(false)}
          onUploaded={() => { setShowUpload(false); onRefresh(); toast.success('File uploaded'); }}
        />
      )}
      {showCreateFolder && (
        <CreateFolderModal
          engagementId={engagementId}
          sectionId={folder.section_id}
          parentFolderId={folder.folder_id}
          parentIndex={folder.wp_number}
          onClose={() => setShowCreateFolder(false)}
          onCreated={() => { setShowCreateFolder(false); onRefresh(); }}
        />
      )}

      {/* Folder row */}
      <div
        className={`tree-folder-row folder-depth-${Math.min(depth, 2)}`}
        style={{ paddingLeft: 12 + indent }}
        onClick={() => onToggle?.(folder.folder_id, !open)}
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === 'ArrowLeft' && open) {
            event.preventDefault();
            onToggle?.(folder.folder_id, false);
          }
          if (event.key === 'ArrowRight' && !open) {
            event.preventDefault();
            onToggle?.(folder.folder_id, true);
          }
        }}
      >
        <button className="tree-chevron" style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, display: 'flex', alignItems: 'center' }}
          onClick={(e) => { e.stopPropagation(); onToggle?.(folder.folder_id, !open); }} aria-label={open ? 'Collapse folder' : 'Expand folder'}>
          {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
        </button>
        {open ? <FolderOpen size={16} className="folder-ico" /> : <Folder size={16} className="folder-ico" />}
        {folder.wp_number && <span className="wp-number">{folder.wp_number}</span>}
        <span className="tree-folder-name">{folder.folder_name}</span>
        <span className="tree-count">{childCount === 0 ? '0 papers' : `${childCount} item${childCount !== 1 ? 's' : ''}`}</span>
        {canUpload && (
          <div className="tree-row-actions">
            <button className="icon-btn tip" data-tip="Upload file" onClick={(e) => { e.stopPropagation(); setShowUpload(true); }}>
              <Upload size={14} />
            </button>
            {depth < 8 && (
              <button className="icon-btn tip" data-tip="New subfolder" onClick={(e) => { e.stopPropagation(); setShowCreateFolder(true); }}>
                <FolderPlus size={14} />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Children */}
      {open && (
        <div>
          {folder.children?.map(child => (
            <FolderNode key={child.folder_id} folder={child} depth={depth + 1}
              engagementId={engagementId} onSelectWP={onSelectWP} onRefresh={onRefresh} archived={archived} locked={locked}
              selectedWpIds={selectedWpIds} onToggleWP={onToggleWP}
                isFolderOpen={isFolderOpen}
              onToggle={onToggle} />
          ))}
          {folder.working_papers?.map(wp => (
            <WPRow key={wp.wp_id} wp={wp} indent={indent + 18}
              selected={selectedWpIds?.has(wp.wp_id)}
              onToggle={(checked) => onToggleWP?.(wp.wp_id, checked)}
              onSelect={() => onSelectWP(wp)} />
          ))}
          {folder.children?.length === 0 && folder.working_papers?.length === 0 && (
            <div className="tree-empty-folder" style={{ paddingLeft: 12 + indent + 22 }}>
              <span><FolderOpen size={13} /> Empty folder</span>
              {canUpload && (
                <button className="btn btn-soft btn-xs" onClick={() => setShowUpload(true)}>
                  <Upload size={12} /> Add working paper
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function WPRow({ wp, indent, onSelect, selected, onToggle }) {
  const { Icon, color } = fileMeta(wp.filename);
  return (
    <div className={`tree-wp-row ${selected ? 'is-selected' : ''}`} style={{ paddingLeft: 12 + indent }} onClick={onSelect}>
      <input
        type="checkbox"
        className="wp-check"
        checked={!!selected}
        onChange={e => onToggle?.(e.target.checked)}
        onClick={e => e.stopPropagation()}
        aria-label={`Select ${wp.filename}`}
      />
      <Icon size={15} style={{ color, flexShrink: 0 }} />
      <span className="wp-number">{wp.wp_number}</span>
      <span className="wp-name">{wp.filename}</span>
      <div className="wp-meta">
        {wp.open_notes_count > 0 && (
          <span className="badge badge-red" style={{ fontSize: 10 }}>{wp.open_notes_count} note{wp.open_notes_count > 1 ? 's' : ''}</span>
        )}
        <WpAvatars wp={wp} />
        <WpPill status={wp.review_status} />
      </div>
    </div>
  );
}

export default function EngagementDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const user = useAuthStore(s => s.user);
  const { setCurrentEngagement } = useAppStore();

  const [engagement, setEngagement] = useState(null);
  const [tree, setTree] = useState({});
  const [loading, setLoading] = useState(true);
  const [selectedWP, setSelectedWP] = useState(null);
  const [documentDirty, setDocumentDirty] = useState(false);
  const [showClosure, setShowClosure] = useState(false);
  const [showRollForward, setShowRollForward] = useState(false);
  const [showCreateFolder, setShowCreateFolder] = useState(false);
  const [createFolderSection, setCreateFolderSection] = useState(null);
  const [selectedWpIds, setSelectedWpIds] = useState(new Set());
  const [riskLauncher, setRiskLauncher] = useState({ loading: true, error: '', session: null });
  const [teamAssignments, setTeamAssignments] = useState([]);
  const [tabSummary, setTabSummary] = useState({ requestsOpen: 0, qualityFailures: 0, pendingEsign: 0 });
  const treeScrollRef = useRef(null);
  const prefScope = useMemo(() => ({ type: 'engagement', engagementId: id }), [id]);

  const [activeTab, setActiveTab] = usePersistentState('workspace.activeTab', 'files', {
    scope: prefScope,
    sync: true,
    enum: ['files', 'agent', 'requests', 'quality', 'assembly', 'esign', 'people', 'activity'],
  });
  const [treeUi, setTreeUi] = usePersistentState('fileTree.ui', { sections: {}, folders: {} }, {
    scope: prefScope,
    sync: true,
    validate: (value) => Boolean(value && typeof value === 'object' && typeof value.sections === 'object' && typeof value.folders === 'object'),
  });
  const [selectedWpId, setSelectedWpId] = usePersistentState('fileTree.session.selectedWpId', null, {
    scope: prefScope,
    session: true,
    sync: false,
    validate: (value) => value === null || typeof value === 'string',
  });
  const [treeScrollTop, setTreeScrollTop] = usePersistentState('fileTree.session.scrollTop', 0, {
    scope: prefScope,
    session: true,
    sync: false,
    validate: (value) => typeof value === 'number' && Number.isFinite(value) && value >= 0,
  });
  const [treeQuery, setTreeQuery] = usePersistentState('fileTree.search', '', {
    scope: prefScope,
    session: true,
    sync: false,
  });
  const [treeSectionFilter, setTreeSectionFilter] = usePersistentState('fileTree.sectionFilter', 'all', {
    scope: prefScope,
    session: true,
    sync: false,
  });

  useEffect(() => {
    if (selectedWpId) {
      const wp = findWpById(tree, selectedWpId);
      setSelectedWP(wp || null);
      if (!wp) setSelectedWpId(null);
    }
    if (treeScrollRef.current && treeScrollTop > 0) {
      treeScrollRef.current.scrollTop = treeScrollTop;
    }
  }, [tree, selectedWpId, treeScrollTop, setSelectedWpId]);

  const saveTreeSession = useCallback((patch) => {
    if (Object.prototype.hasOwnProperty.call(patch, 'selectedWpId')) {
      setSelectedWpId(patch.selectedWpId ?? null);
    }
    if (Object.prototype.hasOwnProperty.call(patch, 'scrollTop')) {
      setTreeScrollTop(Math.max(0, Number(patch.scrollTop || 0)));
    }
  }, [setSelectedWpId, setTreeScrollTop]);

  const load = useCallback(async () => {
    try {
      const [engRes, treeRes] = await Promise.all([
        engApi.get(id),
        folderApi.tree(id)
      ]);
      setEngagement(engRes.data);
      setCurrentEngagement(engRes.data);
      setTree(treeRes.data.data || {});
    } catch (err) {
      toast.error(getErrorMessage(err));
      navigate('/engagements');
    } finally { setLoading(false); }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    let active = true;
    setRiskLauncher({ loading: true, error: '', session: null });
    riskAgentApi.get(id)
      .then((response) => {
        if (!active) return;
        setRiskLauncher({ loading: false, error: '', session: response.data });
      })
      .catch((err) => {
        if (!active) return;
        setRiskLauncher({ loading: false, error: getErrorMessage(err), session: null });
      });
    return () => {
      active = false;
    };
  }, [id]);

  useEffect(() => {
    let active = true;
    const loadSummary = async () => {
      try {
        const [requestsRes, qualityRes, esignRes, assignmentsRes] = await Promise.all([
          engApi.clientRequests(id).catch(() => ({ data: [] })),
          engApi.qualityChecks(id).catch(() => ({ data: { fail_count: 0, warning_count: 0 } })),
          engApi.eSignatures(id).catch(() => ({ data: [] })),
          userApi.assignments(id).catch(() => ({ data: [] })),
        ]);
        if (!active) return;
        const requests = requestsRes.data || [];
        const esign = esignRes.data || [];
        const quality = qualityRes.data || {};
        setTeamAssignments(assignmentsRes.data || []);
        setTabSummary({
          requestsOpen: requests.filter((row) => row.status !== 'Accepted').length,
          qualityFailures: Number(quality.fail_count || 0),
          pendingEsign: esign.filter((row) => row.status === 'Pending').length,
        });
      } catch {
        if (!active) return;
        setTabSummary({ requestsOpen: 0, qualityFailures: 0, pendingEsign: 0 });
      }
    };
    loadSummary();
    return () => {
      active = false;
    };
  }, [id]);

  const locked = ['Archived', 'Finalised'].includes(engagement?.status);
  const isPartner = user?.role === 'Partner';
  const isPartnerOrAdmin = ['Partner', 'Admin'].includes(user?.role);
  const canManageTeam = ['Audit Manager', 'Partner', 'Admin'].includes(user?.role);
  const canCreateFolder = !locked && !['EQCR Reviewer'].includes(user?.role);
  const canBulkSubmit = !locked && ['Articled Assistant','Audit Executive','Audit Manager','Partner','Admin'].includes(user?.role);

  const toggleWorkflowOverride = async () => {
    const action = engagement?.workflow_override ? 'disable' : 'enable';
    const reason = window.prompt(`Provide reason to ${action} override locks (audit logged):`);
    if (!reason || reason.trim().length < 8) {
      toast.error('Reason must be at least 8 characters.');
      return;
    }
    try {
      const res = await engApi.toggleWorkflowOverride(id, reason.trim());
      setEngagement(res.data.data);
      toast.success(res.data.message || 'Workflow override updated');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const toggleWpSelection = (wpId, checked) => {
    setSelectedWpIds(prev => {
      const next = new Set(prev);
      if (checked) next.add(wpId);
      else next.delete(wpId);
      return next;
    });
  };

  const bulkSubmit = async () => {
    const ids = [...selectedWpIds];
    if (ids.length === 0) return;
    try {
      const res = await wpApi.bulkSubmit(id, ids);
      toast.success(res.data.message || 'Selected WPs submitted');
      setSelectedWpIds(new Set());
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const allWPs = Object.values(tree || {}).flatMap(section => collectWPs(section));
  const engProgress = wpProgress(allWPs);
  const openNotesTotal = allWPs.reduce((n, wp) => n + (wp.open_notes_count || 0), 0);
  const finPct = engProgress.total ? Math.round((engProgress.finalised / engProgress.total) * 100) : 0;
  const revPct = engProgress.total ? Math.round((engProgress.inReview / engProgress.total) * 100) : 0;
  const largeEngagement = allWPs.length >= 120;
  const teamForHeader = teamAssignments.slice(0, 5);
  const currentPhase = locked ? 'Closure' : (engProgress.finalised > 0 ? 'Execution & review' : 'Planning');
  const nextDeadline = useMemo(() => {
    const dates = (allWPs || []).map((wp) => wp.prepared_at).filter(Boolean).map((value) => new Date(value)).filter((value) => !Number.isNaN(value.getTime()));
    if (dates.length === 0) return null;
    return dates.sort((a, b) => a.getTime() - b.getTime())[0];
  }, [allWPs]);
  const needsAttention = useMemo(() => {
    if (tabSummary.qualityFailures > 0) return `${tabSummary.qualityFailures} quality check${tabSummary.qualityFailures > 1 ? 's' : ''} failed`;
    if (tabSummary.requestsOpen > 0) return `${tabSummary.requestsOpen} open client request${tabSummary.requestsOpen > 1 ? 's' : ''}`;
    if (tabSummary.pendingEsign > 0) return `${tabSummary.pendingEsign} pending e-signature${tabSummary.pendingEsign > 1 ? 's' : ''}`;
    if (openNotesTotal > 0) return `${openNotesTotal} open note${openNotesTotal > 1 ? 's' : ''}`;
    return 'No blockers detected';
  }, [tabSummary, openNotesTotal]);
  const nextBestAction = useMemo(() => {
    if (tabSummary.requestsOpen > 0) return { label: 'Review open client requests', tab: 'requests' };
    if (riskLauncher?.session?.state?.stage !== 'approved') return { label: 'Run Risk Assessment', tab: 'agent' };
    if (tabSummary.qualityFailures > 0) return { label: 'Resolve quality check failures', tab: 'quality' };
    if (tabSummary.pendingEsign > 0) return { label: 'Follow up pending e-signatures', tab: 'esign' };
    return { label: 'Review activity log and proceed to closure', tab: 'activity' };
  }, [tabSummary, riskLauncher?.session?.state?.stage]);

  useEffect(() => {
    const sectionCodes = new Set(Object.keys(tree || {}));
    const folderIds = new Set();
    const walk = (folder) => {
      folderIds.add(folder.folder_id);
      for (const child of folder.children || []) walk(child);
    };
    for (const section of Object.values(tree || {})) {
      for (const folder of section.folders || []) walk(folder);
    }

    setTreeUi((prev) => {
      const prevSections = prev?.sections || {};
      const prevFolders = prev?.folders || {};
      const nextSections = {};
      const nextFolders = {};

      for (const [code, value] of Object.entries(prevSections)) {
        if (sectionCodes.has(code) && typeof value === 'boolean') nextSections[code] = value;
      }
      for (const [folderId, value] of Object.entries(prevFolders)) {
        if (folderIds.has(folderId) && typeof value === 'boolean') nextFolders[folderId] = value;
      }

      if (
        Object.keys(nextSections).length === Object.keys(prevSections).length
        && Object.keys(nextFolders).length === Object.keys(prevFolders).length
      ) {
        return prev;
      }
      return { sections: nextSections, folders: nextFolders };
    });
  }, [tree, setTreeUi]);

  const isSectionOpen = useCallback((sectionCode) => {
    const saved = treeUi.sections?.[sectionCode];
    if (typeof saved === 'boolean') return saved;
    return !largeEngagement;
  }, [treeUi.sections, largeEngagement]);

  const isFolderOpen = useCallback((folderId, depth) => {
    const saved = treeUi.folders?.[folderId];
    if (typeof saved === 'boolean') return saved;
    if (largeEngagement) return false;
    return depth === 0;
  }, [treeUi.folders, largeEngagement]);

  const toggleSectionOpen = useCallback((sectionCode, nextOpen) => {
    setTreeUi(prev => {
      const current = prev.sections?.[sectionCode];
      const existing = typeof current === 'boolean' ? current : !largeEngagement;
      const resolved = typeof nextOpen === 'boolean' ? nextOpen : !existing;
      return { ...prev, sections: { ...(prev.sections || {}), [sectionCode]: resolved } };
    });
  }, [largeEngagement]);

  const toggleFolderOpen = useCallback((folderId, nextOpen) => {
    setTreeUi(prev => {
      const current = prev.folders?.[folderId];
      const resolved = typeof nextOpen === 'boolean' ? nextOpen : !current;
      return { ...prev, folders: { ...(prev.folders || {}), [folderId]: resolved } };
    });
  }, []);

  const setAllOpen = useCallback((open) => {
    const nextSections = {};
    const nextFolders = {};
    for (const [code, section] of Object.entries(tree || {})) {
      nextSections[code] = open;
      const walk = (folder) => {
        nextFolders[folder.folder_id] = open;
        for (const child of folder.children || []) walk(child);
      };
      for (const root of section.folders || []) walk(root);
    }
    setTreeUi({ sections: nextSections, folders: nextFolders });
  }, [tree]);

  const filteredTree = useMemo(() => {
    const query = String(treeQuery || '').trim().toLowerCase();
    const matchSection = (code) => treeSectionFilter === 'all' || code === treeSectionFilter;
    if (!query && treeSectionFilter === 'all') return tree;

    const cloneFolder = (folder) => {
      const nextChildren = (folder.children || []).map(cloneFolder).filter(Boolean);
      const nextPapers = (folder.working_papers || []).filter((wp) => {
        if (!query) return true;
        return [wp.wp_number, wp.filename, wp.review_status]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
          .includes(query);
      });
      const folderText = [folder.folder_name, folder.wp_number].filter(Boolean).join(' ').toLowerCase();
      const folderMatches = query ? folderText.includes(query) : true;
      if (!folderMatches && nextChildren.length === 0 && nextPapers.length === 0) return null;
      return { ...folder, children: nextChildren, working_papers: nextPapers };
    };

    const next = {};
    for (const [code, section] of Object.entries(tree || {})) {
      if (!matchSection(code)) continue;
      const sectionText = `${code} ${section.section_name || ''}`.toLowerCase();
      const sectionMatches = query ? sectionText.includes(query) : true;
      const folders = (section.folders || []).map(cloneFolder).filter(Boolean);
      if (sectionMatches || folders.length > 0) {
        next[code] = { ...section, folders };
      }
    }
    return next;
  }, [tree, treeQuery, treeSectionFilter]);

  const TAB_META = {
    files: { label: 'File Explorer', count: allWPs.length },
    agent: { label: 'Risk Assessment Agent' },
    requests: { label: 'Client Requests', count: tabSummary.requestsOpen },
    quality: { label: 'Quality Checks', count: tabSummary.qualityFailures },
    assembly: { label: 'Final Assembly' },
    esign: { label: 'E-Signatures', count: tabSummary.pendingEsign },
    people: { label: 'People' },
    activity: { label: 'Activity Log' },
  };
  const tabs = ['files', 'agent', 'requests', 'quality', 'assembly', 'esign', ...(canManageTeam ? ['people'] : []), 'activity'];

  if (loading) return (
    <div style={{ display:'flex',alignItems:'center',justifyContent:'center',height:'100%',color:'var(--text-muted)' }}>
      Loading engagement…
    </div>
  );

  return (
    <div style={{ display:'flex',flexDirection:'column',height:'100%',overflow:'hidden' }}>
      {showClosure && (
        <ClosureChecklistModal
          engagementId={id}
          onClose={() => setShowClosure(false)}
          onArchived={() => { setShowClosure(false); load(); }}
        />
      )}
      {showRollForward && (
        <RollForwardModal
          engagement={engagement}
          onClose={() => setShowRollForward(false)}
          onCreated={(newEng) => { setShowRollForward(false); navigate(`/engagements/${newEng.engagement_id}`); }}
        />
      )}
      {showCreateFolder && createFolderSection && (
        <CreateFolderModal
          engagementId={id}
          sectionId={createFolderSection.section_id}
          sectionCode={createFolderSection.section_code}
          parentFolderId={null}
          onClose={() => setShowCreateFolder(false)}
          onCreated={() => { setShowCreateFolder(false); load(); }}
        />
      )}

      {/* Header */}
      <div className="eng-head">
        <div className="eng-head-main">
          <h1>{engagement?.client_name}</h1>
          <div className="eng-head-meta">
            <span className="eng-head-fy">FY {engagement?.financial_year}</span>
            <span className={statusBadgeClass(engagement?.status)}>{engagement?.status}</span>
            {engagement?.engagement_type && <span className="badge">{humanizeSlug(engagement.engagement_type)}</span>}
            {engagement?.is_eqcr_designated && <span className="badge badge-purple">EQCR</span>}
            {engagement?.is_small_entity && <span className="badge badge-blue">Small entity</span>}
            {engagement?.workflow_override && <span className="badge badge-amber">Workflow override</span>}
            {locked && (
              <span className="badge badge-amber tip" data-tip={`Locked because engagement is ${engagement?.status}. Unlock by reopening this engagement from header actions.`}>
                <Lock size={11}/> Read-only
              </span>
            )}
            <span className="badge badge-neutral">Phase: {currentPhase}</span>
            {nextDeadline && <span className="badge badge-neutral">Next due: {formatDate(nextDeadline)}</span>}
            <span className="badge badge-outline">Needs attention: {needsAttention}</span>
          </div>
          <div className="eng-head-meta" style={{ marginTop: 8 }}>
            <span className="eng-head-fy">Team</span>
            <span className="avatar-group">
              {teamForHeader.length === 0 && <span className="badge badge-neutral">No team assigned</span>}
              {teamForHeader.map((member) => (
                <span key={member.id} className="avatar tip" data-tip={`${member.full_name} · ${member.engagement_role || member.system_role || 'Team'}`}>
                  {member.initials || '?'}
                </span>
              ))}
              {teamAssignments.length > teamForHeader.length && (
                <span className="avatar-more">+{teamAssignments.length - teamForHeader.length}</span>
              )}
            </span>
          </div>
        </div>
        <div className="eng-head-actions">
          {isPartnerOrAdmin && !locked && (
            <button className={`btn btn-sm ${engagement?.workflow_override ? 'btn-navy' : 'btn-outline'}`} onClick={toggleWorkflowOverride} title="Partner/Admin only. Overrides sequential lock gates. Requires a reason and is audit logged.">
              {engagement?.workflow_override ? <Unlock size={14}/> : <Lock size={14}/>}
              {engagement?.workflow_override ? 'Gate Override Enabled' : 'Enable Gate Override'}
            </button>
          )}
          {isPartner && !locked && (
            <button className="btn btn-outline btn-sm" onClick={() => setShowClosure(true)}>
              <CheckSquare size={14}/> Close Engagement
            </button>
          )}
          {isPartner && locked && (
            <button className="btn btn-outline btn-sm" onClick={async () => {
              if (!window.confirm('Reopen this engagement? It will become editable again.')) return;
              try { await engApi.reopen(id); load(); toast.success('Engagement reopened'); }
              catch(err) { toast.error(getErrorMessage(err)); }
            }}>
              <RotateCcw size={14}/> Reopen
            </button>
          )}
          {isPartnerOrAdmin && (
            <button className="btn btn-outline btn-sm" onClick={() => setShowRollForward(true)}>
              <RotateCcw size={14}/> Roll Forward
            </button>
          )}
        </div>
      </div>

      <div className="eng-progress" style={{ paddingTop: 0 }}>
        <span className="eng-progress-label">Next best action:</span>
        <button className="btn btn-soft btn-xs" onClick={() => setActiveTab(nextBestAction.tab)}>
          <Sparkles size={12} /> {nextBestAction.label}
        </button>
      </div>

      {/* Progress strip */}
      {engProgress.total > 0 && (
        <div className="eng-progress">
          <div className="progress-stack" title={`${engProgress.finalised} finalised · ${engProgress.inReview} in review · ${engProgress.total} total`}>
            <span style={{ width: `${finPct}%`, background: 'var(--green)' }} />
            <span style={{ width: `${revPct}%`, left: `${finPct}%`, background: 'var(--amber)' }} />
          </div>
          <span className="eng-progress-label">
            {engProgress.finalised}/{engProgress.total} finalised
            {openNotesTotal > 0 && <span className="eng-progress-notes"> · {openNotesTotal} open note{openNotesTotal !== 1 ? 's' : ''}</span>}
          </span>
        </div>
      )}

      {/* Tabs */}
      <div className="eng-tabs-wrap">
        <div className="eng-tabs">
          {tabs.map(tab => {
            const meta = TAB_META[tab];
            const showCount = typeof meta.count === 'number' && meta.count > 0;
            return (
              <button key={tab} className={`eng-tab ${activeTab === tab ? 'active' : ''}`}
                onClick={() => { if (tab === activeTab || !documentDirty || window.confirm('Discard unsaved document changes?')) setActiveTab(tab); }}>
                {meta.label}
                {showCount && <span className="tab-count">{meta.count}</span>}
              </button>
            );
          })}
        </div>
      </div>

      {/* Body */}
      <div className="engagement-workspace" style={{ flex:1,display:'flex',overflow:'hidden' }}>
        {activeTab === 'agent' && <RiskAssessmentPanel key={id} engagement={engagement} archived={locked} onPublished={load}/>}
        <div style={{ display: activeTab === 'files' ? 'flex' : 'none', flex: 1, overflow: 'hidden' }}>
            {/* Folder tree */}
            <div className={`engagement-file-pane ${selectedWP ? 'is-detail-open' : ''}`} style={{ width: selectedWP ? '55%' : '100%', overflow:'hidden', display:'flex', flexDirection:'column', transition:'width .2s', borderRight: selectedWP ? '1px solid var(--border)' : 'none' }}>
              <ScrollArea
                scrollRef={treeScrollRef}
                onScroll={() => {
                  if (!treeScrollRef.current) return;
                  saveTreeSession({ scrollTop: treeScrollRef.current.scrollTop });
                }}
                style={{ flex:1, padding:'16px 20px', display:'flex', flexDirection:'column', gap:10 }}
              >
                {locked && (
                  <div className="locked-banner">
                    <Archive size={14}/> This engagement is locked — all working papers are read-only.
                    <button className="btn btn-ghost btn-xs" onClick={() => setActiveTab('activity')}>View blocking activity</button>
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <div style={{ marginRight: 'auto', display: 'flex', gap: 8 }}>
                    <label className="searchbar" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 260 }}>
                      <Search size={14} />
                      <input
                        aria-label="Search files and folders"
                        placeholder="Search files, folders, WP numbers"
                        value={treeQuery}
                        onChange={(event) => setTreeQuery(event.target.value)}
                      />
                    </label>
                    <select className="select" value={treeSectionFilter} onChange={(event) => setTreeSectionFilter(event.target.value)}>
                      <option value="all">All sections</option>
                      {Object.keys(tree || {}).map((code) => (
                        <option key={code} value={code}>{code}</option>
                      ))}
                    </select>
                  </div>
                  <button className="btn btn-outline btn-xs" onClick={() => setAllOpen(true)}>Expand all</button>
                  <button className="btn btn-outline btn-xs" onClick={() => setAllOpen(false)}>Collapse all</button>
                </div>

                {selectedWpIds.size > 0 && (
                  <div className="bulk-action-bar">
                    <span>{selectedWpIds.size} working paper{selectedWpIds.size > 1 ? 's' : ''} selected</span>
                    <div style={{ display:'flex', gap:8 }}>
                      {canBulkSubmit && (
                        <button className="btn btn-navy btn-sm" onClick={bulkSubmit}>
                          <Send size={13}/> Submit selected
                        </button>
                      )}
                      <button className="btn btn-outline btn-sm" onClick={() => setSelectedWpIds(new Set())}>
                        Clear
                      </button>
                    </div>
                  </div>
                )}

                <div className="folder-tree">
                  {Object.entries(filteredTree).map(([code, section]) => (
                    <SectionBlock
                      key={code}
                      code={code}
                      section={section}
                      engagementId={id}
                      onSelectWP={next => {
                        if (next.wp_id === selectedWP?.wp_id) return;
                        if (documentDirty && !window.confirm('Discard unsaved document changes?')) return;
                        setSelectedWP(next);
                        saveTreeSession({ selectedWpId: next.wp_id });
                      }}
                      onRefresh={load}
                      archived={locked}
                      canCreateFolder={canCreateFolder}
                      onCreateFolderInSection={() => {
                        setCreateFolderSection(section);
                        setShowCreateFolder(true);
                      }}
                      selectedWpIds={selectedWpIds}
                      onToggleWP={toggleWpSelection}
                      isOpen={isSectionOpen(code)}
                      onToggleOpen={toggleSectionOpen}
                      isFolderOpen={isFolderOpen}
                      onToggleFolderOpen={toggleFolderOpen}
                      riskLauncher={code === '2000' ? riskLauncher : null}
                      onOpenRiskAgent={() => setActiveTab('agent')}
                    />
                  ))}
                  {Object.keys(filteredTree).length === 0 && (
                    <div className="tree-empty-folder" style={{ paddingLeft: 16 }}>
                      <span><Search size={13} /> No matching files or folders</span>
                    </div>
                  )}
                </div>
              </ScrollArea>
            </div>

            {/* WP detail panel */}
            {selectedWP && (
              <WPDetailPanel
                wp={selectedWP}
                onDocumentDirtyChange={setDocumentDirty}
                engagementId={id}
                archived={locked}
                onClose={() => {
                  setSelectedWP(null);
                  saveTreeSession({ selectedWpId: null });
                }}
                onRefresh={load}
              />
            )}
        </div>

        {activeTab === 'activity' && (
          <ActivityLog engagementId={id}/>
        )}

        {activeTab === 'quality' && (
          <QualityChecksPanel engagementId={id}/>
        )}

        {activeTab === 'requests' && (
          <ClientRequestsPanel engagementId={id} archived={locked}/>
        )}

        {activeTab === 'assembly' && (
          <FinalAssemblyPanel engagementId={id} archived={locked} onRefresh={load}/>
        )}

        {activeTab === 'esign' && (
          <ESignaturesPanel engagementId={id} archived={locked}/>
        )}

        {activeTab === 'people' && (
          <PeoplePanel engagementId={id} archived={locked}/>
        )}
      </div>
    </div>
  );
}

const REQUEST_STATUSES = ['Requested', 'Received', 'Under Review', 'Accepted', 'Returned'];

function requestBadgeClass(status, overdue) {
  if (overdue) return 'badge badge-red';
  const map = {
    Requested: 'badge badge-blue',
    Received: 'badge badge-amber',
    'Under Review': 'badge badge-purple',
    Accepted: 'badge badge-green',
    Returned: 'badge badge-red',
  };
  return map[status] || 'badge badge-navy';
}

function isRequestOverdue(item) {
  if (!item?.due_date || ['Accepted'].includes(item.status)) return false;
  return new Date(item.due_date) < new Date();
}

function ClientRequestsPanel({ engagementId, archived }) {
  const user = useAuthStore(s => s.user);
  const prefScope = useMemo(() => ({ type: 'engagement', engagementId }), [engagementId]);
  const [items, setItems] = useState([]);
  const [users, setUsers] = useState([]);
  const [selectedRequestId, setSelectedRequestId] = usePersistentState('requests.selectedId', null, {
    scope: prefScope,
    session: true,
    sync: false,
    validate: (value) => value === null || typeof value === 'string',
  });
  const [selected, setSelected] = useState(null);
  const [comments, setComments] = useState([]);
  const [commentText, setCommentText] = usePersistentState('requests.commentDraft', '', {
    scope: prefScope,
    session: true,
    sync: false,
  });
  const [filter, setFilter] = usePersistentState('requests.statusFilter', '', {
    scope: prefScope,
    sync: true,
    validate: (value) => value === '' || REQUEST_STATUSES.includes(value),
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    title: '',
    description: '',
    request_type: 'Document',
    priority: 'Normal',
    due_date: '',
    owner_user_id: '',
    client_contact_name: '',
    client_contact_email: '',
  });
  const canManage = !archived && ['Audit Executive','Audit Manager','Partner','Admin'].includes(user?.role);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [requestRes, userRes] = await Promise.all([
        engApi.clientRequests(engagementId, filter ? { status: filter } : undefined),
        userApi.list().catch(() => ({ data: [] })),
      ]);
      const nextItems = requestRes.data || [];
      setItems(nextItems);
      setUsers(userRes.data || []);
      setSelected(prev => {
        if (selectedRequestId) {
          const byId = nextItems.find((item) => item.request_id === selectedRequestId);
          if (byId) return byId;
        }
        if (!prev) return nextItems[0] || null;
        return nextItems.find(item => item.request_id === prev.request_id) || nextItems[0] || null;
      });
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [engagementId, filter, selectedRequestId]);

  const loadComments = useCallback(async (requestId) => {
    if (!requestId) {
      setComments([]);
      return;
    }
    try {
      const res = await engApi.clientRequestComments(requestId);
      setComments(res.data || []);
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadComments(selected?.request_id); }, [selected?.request_id, loadComments]);
  useEffect(() => {
    setSelectedRequestId(selected?.request_id || null);
  }, [selected?.request_id, setSelectedRequestId]);

  const createRequest = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await engApi.createClientRequest(engagementId, {
        ...form,
        due_date: form.due_date ? new Date(`${form.due_date}T00:00:00`).toISOString() : null,
        owner_user_id: form.owner_user_id || null,
      });
      toast.success('Client request created');
      setForm({
        title: '',
        description: '',
        request_type: 'Document',
        priority: 'Normal',
        due_date: '',
        owner_user_id: '',
        client_contact_name: '',
        client_contact_email: '',
      });
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const updateRequest = async (item, patch) => {
    try {
      const res = await engApi.updateClientRequest(item.request_id, patch);
      toast.success('Request updated');
      const updated = res.data.data;
      setItems(prev => prev.map(row => row.request_id === item.request_id ? updated : row));
      setSelected(prev => prev?.request_id === item.request_id ? updated : prev);
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const uploadFile = async (item, file) => {
    if (!file) return;
    const data = new FormData();
    data.append('file', file);
    try {
      const res = await engApi.uploadClientRequestFile(item.request_id, data);
      toast.success('Client document uploaded');
      const updated = res.data.data;
      setItems(prev => prev.map(row => row.request_id === item.request_id ? updated : row));
      setSelected(prev => prev?.request_id === item.request_id ? updated : prev);
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const downloadFile = async (item) => {
    try {
      const res = await engApi.downloadClientRequestFile(item.request_id);
      downloadBlob(res.data, item.uploaded_file_name || 'client-document');
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const remind = async (item) => {
    try {
      await engApi.remindClientRequest(item.request_id);
      toast.success('Reminder recorded');
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const addComment = async (e) => {
    e.preventDefault();
    if (!selected || !commentText.trim()) return;
    try {
      await engApi.addClientRequestComment(selected.request_id, commentText.trim());
      setCommentText('');
      loadComments(selected.request_id);
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const totals = {
    open: items.filter(item => !['Accepted'].includes(item.status)).length,
    overdue: items.filter(isRequestOverdue).length,
    received: items.filter(item => item.status === 'Received').length,
  };

  return (
    <div className="pbc-page">
      <div className="pbc-header">
        <div className="pbc-header-main">
          <div className="pbc-header-icon"><ClipboardList size={24}/></div>
          <div>
            <h2>Client Request List</h2>
            <p>Track PBC items, due dates, ownership, client uploads, reminders, and discussion in one engagement workspace.</p>
          </div>
        </div>
        <div className="pbc-stats">
          <div><span>Open</span><strong>{totals.open}</strong></div>
          <div><span>Received</span><strong>{totals.received}</strong></div>
          <div><span>Overdue</span><strong>{totals.overdue}</strong></div>
        </div>
      </div>

      <div className="pbc-layout">
        <div className="pbc-left">
          {canManage && (
            <div className="pbc-create">
              <div className="pbc-section-title">New Request</div>
              <form onSubmit={createRequest}>
                <div className="form-group">
                  <label className="form-label">Request Title</label>
                  <input className="input" value={form.title} onChange={e => setForm({...form, title:e.target.value})} required/>
                </div>
                <div className="form-group">
                  <label className="form-label">Description</label>
                  <textarea className="input" rows={3} value={form.description} onChange={e => setForm({...form, description:e.target.value})}/>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Type</label>
                    <select className="select" value={form.request_type} onChange={e => setForm({...form, request_type:e.target.value})}>
                      <option>Document</option>
                      <option>Trial Balance</option>
                      <option>Confirmation</option>
                      <option>Schedule</option>
                      <option>Clarification</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Priority</label>
                    <select className="select" value={form.priority} onChange={e => setForm({...form, priority:e.target.value})}>
                      <option>Low</option>
                      <option>Normal</option>
                      <option>High</option>
                      <option>Critical</option>
                    </select>
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Due Date</label>
                    <input className="input" type="date" value={form.due_date} onChange={e => setForm({...form, due_date:e.target.value})}/>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Owner</label>
                    <select className="select" value={form.owner_user_id} onChange={e => setForm({...form, owner_user_id:e.target.value})}>
                      <option value="">Current user</option>
                      {users.filter(u => u.is_active).map(u => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)}
                    </select>
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label className="form-label">Client Contact</label>
                    <input className="input" value={form.client_contact_name} onChange={e => setForm({...form, client_contact_name:e.target.value})}/>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Client Email</label>
                    <input className="input" type="email" value={form.client_contact_email} onChange={e => setForm({...form, client_contact_email:e.target.value})}/>
                  </div>
                </div>
                <button className="btn btn-primary btn-sm" type="submit" disabled={saving || !form.title.trim()}>
                  <Plus size={13}/> {saving ? 'Creating...' : 'Create Request'}
                </button>
              </form>
            </div>
          )}

          <div className="pbc-toolbar">
            <div className="pbc-section-title">Request Register</div>
            <select className="select" value={filter} onChange={e => setFilter(e.target.value)}>
              <option value="">All statuses</option>
              {REQUEST_STATUSES.map(status => <option key={status}>{status}</option>)}
            </select>
          </div>

          {loading ? (
            <div className="pbc-loading">Loading client requests...</div>
          ) : items.length === 0 ? (
            <div className="empty-state" style={{ padding:30 }}>
              <div className="empty-state-icon"><ClipboardList size={22}/></div>
              <div className="empty-state-title">No client requests yet</div>
              <div className="empty-state-sub">Create PBC requests for documents, confirmations, schedules, and clarifications.</div>
            </div>
          ) : (
            <div className="pbc-list">
              {items.map(item => {
                const overdue = isRequestOverdue(item);
                return (
                  <button
                    type="button"
                    className={`pbc-row ${selected?.request_id === item.request_id ? 'active' : ''}`}
                    key={item.request_id}
                    onClick={() => { setSelected(item); setSelectedRequestId(item.request_id); }}
                  >
                    <div className="pbc-row-top">
                      <strong>{item.title}</strong>
                      <span className={requestBadgeClass(item.status, overdue)}>{overdue ? 'Overdue' : item.status}</span>
                    </div>
                    <div className="pbc-row-meta">
                      <span><CalendarClock size={12}/> {formatDate(item.due_date)}</span>
                      <span><UserRound size={12}/> {item.owner_name || 'Unassigned'}</span>
                      {item.comments_count > 0 && <span><MessageCircle size={12}/> {item.comments_count}</span>}
                      {item.uploaded_file_name && <span><Paperclip size={12}/> {formatBytes(item.uploaded_file_size)}</span>}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="pbc-detail">
          {!selected ? (
            <div className="empty-state">
              <div className="empty-state-title">Select a request</div>
            </div>
          ) : (
            <>
              <div className="pbc-detail-head">
                <div>
                  <span className={requestBadgeClass(selected.status, isRequestOverdue(selected))}>{isRequestOverdue(selected) ? 'Overdue' : selected.status}</span>
                  <h3>{selected.title}</h3>
                  <p>{selected.description || 'No description added.'}</p>
                </div>
                {canManage && (
                  <button className="btn btn-outline btn-sm" onClick={() => remind(selected)}>
                    <Bell size={13}/> Remind
                  </button>
                )}
              </div>

              <div className="pbc-detail-grid">
                <div><span>Type</span><strong>{selected.request_type}</strong></div>
                <div><span>Priority</span><strong>{selected.priority}</strong></div>
                <div><span>Due date</span><strong>{formatDate(selected.due_date)}</strong></div>
                <div><span>Owner</span><strong>{selected.owner_name || 'Unassigned'}</strong></div>
                <div><span>Client</span><strong>{selected.client_contact_name || '-'}</strong></div>
                <div><span>Email</span><strong>{selected.client_contact_email || '-'}</strong></div>
              </div>

              <div className="pbc-action-row">
                {canManage && (
                  <select className="select" value={selected.status} onChange={e => updateRequest(selected, { status: e.target.value })}>
                    {REQUEST_STATUSES.map(status => <option key={status}>{status}</option>)}
                  </select>
                )}
                {!archived && (
                  <label className="btn btn-outline btn-sm">
                    <Upload size={13}/> Upload
                    <input type="file" hidden onChange={e => uploadFile(selected, e.target.files?.[0])}/>
                  </label>
                )}
                {selected.uploaded_file_name && (
                  <button className="btn btn-navy btn-sm" onClick={() => downloadFile(selected)}>
                    <Download size={13}/> Download
                  </button>
                )}
              </div>

              {selected.uploaded_file_name && (
                <div className="pbc-file-box">
                  <Paperclip size={14}/>
                  <div>
                    <strong>{selected.uploaded_file_name}</strong>
                    <span>{formatBytes(selected.uploaded_file_size)} uploaded by {selected.uploaded_by_name || 'client'} {formatDateTime(selected.uploaded_at)}</span>
                  </div>
                </div>
              )}

              <div className="pbc-comments">
                <div className="pbc-section-title">Comments</div>
                <div className="pbc-comment-list">
                  {comments.length === 0 ? (
                    <div className="pbc-muted">No comments yet.</div>
                  ) : comments.map(comment => (
                    <div className="pbc-comment" key={comment.comment_id}>
                      <div>
                        <strong>{comment.author_name || 'User'}</strong>
                        <span>{comment.author_role || ''} | {formatDateTime(comment.created_at)}</span>
                      </div>
                      <p>{comment.comment_text}</p>
                    </div>
                  ))}
                </div>
                {!archived && (
                  <form className="pbc-comment-form" onSubmit={addComment}>
                    <input className="input" value={commentText} onChange={e => setCommentText(e.target.value)} placeholder="Add a comment"/>
                    <button className="btn btn-primary btn-sm" type="submit" disabled={!commentText.trim()}>
                      <MessageCircle size={13}/> Add
                    </button>
                  </form>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function FinalAssemblyPanel({ engagementId, archived, onRefresh }) {
  const user = useAuthStore(s => s.user);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [assembling, setAssembling] = useState(false);
  const canAssemble = ['Partner','Admin'].includes(user?.role);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await engApi.finalAssembly(engagementId);
      setStatus(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [engagementId]);

  useEffect(() => { load(); }, [load]);

  const assemble = async (force = false) => {
    if (!force && !confirm('Assemble and lock the final audit file?')) return;
    if (force && !confirm('Force assemble despite critical quality issues?')) return;
    setAssembling(true);
    try {
      await engApi.createFinalAssembly(engagementId, force);
      toast.success('Final audit file assembled');
      await load();
      onRefresh?.();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setAssembling(false);
    }
  };

  const downloadArchive = async (archive) => {
    try {
      const res = await engApi.downloadFinalArchive(engagementId, archive.archive_id);
      downloadBlob(res.data, archive.archive_name);
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <div className="assembly-page">
      {loading ? (
        <div style={{ color:'var(--text-muted)', fontSize:13 }}>Loading final assembly...</div>
      ) : (
        <>
          <div className="assembly-hero">
            <div className="assembly-hero-icon"><PackageCheck size={26}/></div>
            <div>
              <h2>Final Audit File Assembly</h2>
              <p>Create a retention-ready ZIP pack with all current working papers, manifest, quality findings, and lock trail.</p>
            </div>
            <div className="assembly-actions">
              {canAssemble && !archived && !status?.is_locked && (
                <>
                  <button className="btn btn-primary" onClick={() => assemble(false)} disabled={assembling}>
                    <PackageCheck size={14}/> {assembling ? 'Assembling...' : 'Assemble & Lock'}
                  </button>
                  <button className="btn btn-outline" onClick={() => assemble(true)} disabled={assembling}>
                    Force
                  </button>
                </>
              )}
              {status?.is_locked && <span className="badge badge-green">Locked</span>}
            </div>
          </div>

          <div className="assembly-grid">
            <div className="assembly-card">
              <span>Latest archive</span>
              <strong>{status?.latest_archive ? status.latest_archive.archive_name : 'Not assembled'}</strong>
            </div>
            <div className="assembly-card">
              <span>Quality score</span>
              <strong>{status?.latest_archive?.quality_score ?? '-'}</strong>
            </div>
            <div className="assembly-card">
              <span>Post-assembly changes</span>
              <strong>{status?.latest_archive?.post_assembly_changes ?? 0}</strong>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div className="card-title">Retention Archives</div>
            </div>
            {(status?.archives || []).length === 0 ? (
              <div className="empty-state" style={{ padding:30 }}>
                <div className="empty-state-title">No final archive yet</div>
                <div className="empty-state-sub">Run final assembly after quality checks and sign-offs are complete.</div>
              </div>
            ) : (
              <div className="assembly-list">
                {status.archives.map(archive => (
                  <div className="assembly-row" key={archive.archive_id}>
                    <PackageCheck size={15}/>
                    <div>
                      <strong>{archive.archive_name}</strong>
                      <span>
                        {formatDateTime(archive.assembled_at)} | {formatBytes(archive.file_size_bytes)} | Score {archive.quality_score} | {archive.issue_count} issue(s)
                      </span>
                    </div>
                    {archive.post_assembly_changes > 0 && <span className="badge badge-amber">{archive.post_assembly_changes} later change(s)</span>}
                    <button className="btn btn-outline btn-sm" onClick={() => downloadArchive(archive)}>
                      <Download size={13}/> Download
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function ESignaturesPanel({ engagementId, archived }) {
  const user = useAuthStore(s => s.user);
  const prefScope = useMemo(() => ({ type: 'engagement', engagementId }), [engagementId]);
  const [items, setItems] = useState([]);
  const [wps, setWps] = useState([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = usePersistentState('esign.statusFilter', 'all', {
    scope: prefScope,
    sync: true,
    enum: ['all', 'pending', 'signed', 'cancelled'],
  });
  const [form, setForm] = useState({
    document_type: 'Engagement Letter',
    signer_name: '',
    signer_email: '',
    wp_id: '',
  });
  const canManage = !archived && ['Audit Manager','Partner','Admin'].includes(user?.role);
  const visibleItems = useMemo(() => {
    if (statusFilter === 'all') return items;
    const target = statusFilter.charAt(0).toUpperCase() + statusFilter.slice(1);
    return items.filter((item) => String(item.status || '').toLowerCase() === target.toLowerCase());
  }, [items, statusFilter]);

  const flattenTree = (treeData) => {
    const result = [];
    const walk = (folder) => {
      (folder.working_papers || []).forEach(wp => result.push(wp));
      (folder.children || []).forEach(walk);
    };
    Object.values(treeData || {}).forEach(section => (section.folders || []).forEach(walk));
    return result;
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [sigRes, treeRes] = await Promise.all([
        engApi.eSignatures(engagementId),
        folderApi.tree(engagementId),
      ]);
      setItems(sigRes.data || []);
      setWps(flattenTree(treeRes.data.data || {}));
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [engagementId]);

  useEffect(() => { load(); }, [load]);

  const createRequest = async (e) => {
    e.preventDefault();
    try {
      await engApi.createESignature(engagementId, {
        ...form,
        wp_id: form.wp_id || null,
      });
      toast.success('E-signature request created');
      setForm({ document_type:'Engagement Letter', signer_name:'', signer_email:'', wp_id:'' });
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const signRequest = async (item) => {
    const signatureText = prompt(`Type signature text for ${item.document_type}`);
    if (!signatureText) return;
    try {
      await engApi.signESignature(item.request_id, {
        signer_name: user?.full_name || item.signer_name,
        signature_text: signatureText,
      });
      toast.success('Document signed');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const cancelRequest = async (item) => {
    if (!confirm(`Cancel signature request for ${item.signer_name}?`)) return;
    try {
      await engApi.cancelESignature(item.request_id);
      toast.success('Request cancelled');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <div className="esign-page">
      {canManage && (
        <div className="card">
          <div className="card-header">
            <div className="card-title">Create E-Signature Request</div>
          </div>
          <form className="card-body" onSubmit={createRequest}>
            <div className="form-row">
              <div className="form-group">
                <label className="form-label">Document Type</label>
                <select className="select" value={form.document_type} onChange={e => setForm({...form, document_type:e.target.value})}>
                  <option>Engagement Letter</option>
                  <option>Management Representation Letter</option>
                  <option>External Confirmation</option>
                  <option>Approval Sign-off</option>
                  <option>Other Document</option>
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Linked Working Paper</label>
                <select className="select" value={form.wp_id} onChange={e => setForm({...form, wp_id:e.target.value})}>
                  <option value="">No linked WP</option>
                  {wps.map(wp => <option key={wp.wp_id} value={wp.wp_id}>{wp.wp_number} - {wp.filename}</option>)}
                </select>
              </div>
            </div>
            <div className="form-row">
              <div className="form-group">
                <label className="form-label">Signer Name</label>
                <input className="input" value={form.signer_name} onChange={e => setForm({...form, signer_name:e.target.value})} required/>
              </div>
              <div className="form-group">
                <label className="form-label">Signer Email</label>
                <input className="input" type="email" value={form.signer_email} onChange={e => setForm({...form, signer_email:e.target.value})} required/>
              </div>
            </div>
            <button className="btn btn-primary btn-sm" type="submit">
              <PenLine size={13}/> Create Request
            </button>
          </form>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <div className="card-title">Signature Trail</div>
          <select className="select" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="all">All</option>
            <option value="pending">Pending</option>
            <option value="signed">Signed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
        {loading ? (
          <div style={{ padding:20, color:'var(--text-muted)' }}>Loading signatures...</div>
        ) : visibleItems.length === 0 ? (
          <div className="empty-state" style={{ padding:30 }}>
            <div className="empty-state-title">No e-signature requests</div>
          </div>
        ) : (
          <div className="esign-list">
            {visibleItems.map(item => (
              <div className="esign-row" key={item.request_id}>
                <PenLine size={15}/>
                <div>
                  <strong>{item.document_type}</strong>
                  <span>{item.signer_name} | {item.signer_email} | requested {formatDateTime(item.requested_at)}</span>
                  {item.signed_at && <span>Signed by {item.signed_by_name} on {formatDateTime(item.signed_at)}</span>}
                </div>
                <span className={`badge ${item.status === 'Signed' ? 'badge-green' : item.status === 'Cancelled' ? 'badge-navy' : 'badge-amber'}`}>{item.status}</span>
                {item.status === 'Pending' && (
                  <>
                    <button className="btn btn-outline btn-sm" onClick={() => signRequest(item)}>
                      <PenLine size={13}/> Sign
                    </button>
                    {canManage && (
                      <button className="btn btn-icon-sm btn-ghost" title="Cancel" onClick={() => cancelRequest(item)}>
                        <X size={13}/>
                      </button>
                    )}
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function QualityChecksPanel({ engagementId }) {
  const prefScope = useMemo(() => ({ type: 'engagement', engagementId }), [engagementId]);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [severityFilter, setSeverityFilter] = usePersistentState('quality.severityFilter', 'all', {
    scope: prefScope,
    sync: true,
    enum: ['all', 'critical', 'high', 'medium', 'low'],
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await engApi.qualityChecks(engagementId);
      setResult(res.data);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [engagementId]);

  useEffect(() => { load(); }, [load]);

  const checks = result?.checks || [];
  const visibleChecks = useMemo(() => (
    severityFilter === 'all' ? checks : checks.filter((check) => check.severity === severityFilter)
  ), [checks, severityFilter]);
  const severityClass = (severity) => ({
    critical: 'badge-red',
    high: 'badge-amber',
    medium: 'badge-blue',
    low: 'badge-navy',
  }[severity] || 'badge-navy');

  return (
    <div className="quality-page">
      {loading ? (
        <div style={{ color:'var(--text-muted)', fontSize:13 }}>Running review quality checks...</div>
      ) : (
        <>
          <div className="quality-summary-grid">
            <div className="quality-score-card">
              <div className="quality-score-ring">
                <strong>{result?.score ?? 100}</strong>
                <span>/100</span>
              </div>
              <div>
                <div className="quality-score-title">Review Quality Score</div>
                <div className="quality-score-sub">Rule-based checks for SA 230-style file discipline.</div>
              </div>
            </div>
            <QualityMetric label="Critical" value={result?.critical || 0} tone="red"/>
            <QualityMetric label="High" value={result?.high || 0} tone="amber"/>
            <QualityMetric label="Medium" value={result?.medium || 0} tone="blue"/>
            <QualityMetric label="Total Issues" value={result?.total_issues || 0} tone="navy"/>
          </div>

          <div className="card">
            <div className="card-header">
              <div className="card-title" style={{ display:'flex', alignItems:'center', gap:8 }}>
                <ShieldAlert size={15}/> Review Quality Findings
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <select className="select" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}>
                  <option value="all">All severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
                <button className="btn btn-ghost btn-xs" onClick={load}>Run again</button>
              </div>
            </div>
            {visibleChecks.length === 0 ? (
              <div className="empty-state" style={{ padding:34 }}>
                <div className="empty-state-icon"><CheckCircle2 size={22}/></div>
                <div className="empty-state-title">No quality issues found</div>
                <div className="empty-state-sub">No findings for the selected severity filter.</div>
              </div>
            ) : (
              <div className="quality-check-list">
                {visibleChecks.map(check => (
                  <div className="quality-check-row" key={check.check_id}>
                    <div className={`quality-check-icon ${check.severity}`}>
                      <AlertTriangle size={15}/>
                    </div>
                    <div className="quality-check-main">
                      <div className="quality-check-top">
                        <div>
                          <strong>{check.title}</strong>
                          <span>{check.category} | {check.section_code || 'No section'} | WP {check.wp_number || '-'}</span>
                        </div>
                        <span className={`badge ${severityClass(check.severity)}`}>{check.severity}</span>
                      </div>
                      <p>{check.detail}</p>
                      <div className="quality-recommendation">{check.recommendation}</div>
                      {check.filename && <div className="quality-file-name">{check.filename}</div>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function QualityMetric({ label, value, tone }) {
  return (
    <div className={`quality-metric ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function PeoplePanel({ engagementId, archived }) {
  const [users, setUsers] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [form, setForm] = useState({ user_id: '', role: 'Preparer' });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [usersRes, assignmentsRes] = await Promise.all([
        userApi.list(),
        userApi.assignments(engagementId),
      ]);
      setUsers(usersRes.data || []);
      setAssignments(assignmentsRes.data || []);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [engagementId]);

  useEffect(() => { load(); }, [load]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.user_id) return;
    try {
      await userApi.assign(engagementId, form.user_id, form.role);
      toast.success('User assignment saved');
      setForm({ user_id: '', role: 'Preparer' });
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const removeAssignment = async (assignment) => {
    if (!confirm(`Remove ${assignment.full_name} from this engagement?`)) return;
    try {
      await userApi.removeAssignment(engagementId, assignment.id);
      toast.success('User removed from engagement');
      load();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <div style={{ flex:1, overflowY:'auto', padding:'20px 28px' }}>
      <div className="card" style={{ marginBottom:16 }}>
        <div className="card-header">
          <div>
            <div className="card-title">Engagement Team</div>
            <div className="text-sm text-secondary">Assign users as Preparer, Reviewer, or EQCR for this engagement.</div>
          </div>
        </div>
        {!archived && (
          <form className="card-body" onSubmit={submit}>
            <div className="form-row" style={{ alignItems:'end' }}>
              <div className="form-group">
                <label className="form-label">User</label>
                <select className="select" value={form.user_id} onChange={e => setForm({...form, user_id:e.target.value})}>
                  <option value="">Select user</option>
                  {users.filter(u => u.is_active).map(u => (
                    <option key={u.user_id} value={u.user_id}>{u.full_name} ({u.initials || u.role})</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Engagement Role</label>
                <select className="select" value={form.role} onChange={e => setForm({...form, role:e.target.value})}>
                  <option>Preparer</option>
                  <option>Reviewer</option>
                  <option>EQCR</option>
                </select>
              </div>
              <button className="btn btn-primary" type="submit" disabled={!form.user_id}>Assign</button>
            </div>
          </form>
        )}
      </div>

      {loading ? (
        <div style={{ color:'var(--text-muted)',fontSize:13 }}>Loading team...</div>
      ) : assignments.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-title">No assigned users</div>
        </div>
      ) : (
        <div className="people-grid">
          {assignments.map(item => (
            <div className="person-row" key={item.id}>
              <div className="user-avatar">{item.initials || '?'}</div>
              <div className="person-main">
                <div className="person-name">{item.full_name}</div>
                <div className="person-meta">{item.email} | {item.system_role}</div>
              </div>
              <span className={`badge ${item.engagement_role === 'EQCR' ? 'badge-purple' : item.engagement_role === 'Reviewer' ? 'badge-blue' : 'badge-green'}`}>
                {item.engagement_role}
              </span>
              {!archived && (
                <button className="btn btn-icon-sm btn-ghost" title="Remove assignment" onClick={() => removeAssignment(item)}>
                  <Trash2 size={13}/>
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function SectionBlock({ code, section, engagementId, onSelectWP, onRefresh, archived, canCreateFolder, onCreateFolderInSection, selectedWpIds, onToggleWP, isOpen, onToggleOpen, isFolderOpen, onToggleFolderOpen, riskLauncher, onOpenRiskAgent }) {
  const open = !!isOpen;
  const wps = collectWPs(section);
  const { total, finalised } = wpProgress(wps);
  const stage = wpStageBreakdown(wps);
  const riskSession = riskLauncher?.session;
  const riskState = riskSession?.state || null;
  const riskStage = riskState?.stage || 'draft';
  const riskContext = riskState?.context || {};
  const readiness = [
    { label: 'Engagement context saved', ok: Boolean((riskContext.industry || '').trim()) },
    { label: 'Financial statements uploaded', ok: (riskState?.documents || []).length > 0 },
    { label: 'Materiality confirmed', ok: Boolean(riskContext.materiality) },
    { label: 'Thresholds confirmed', ok: Boolean(riskContext.thresholds) },
    { label: 'MCOTABDs confirmed', ok: (riskContext.confirmed_mcotabds || []).length > 0 },
  ];
  const readyCount = readiness.filter(item => item.ok).length;
  const canRun = readyCount === readiness.length && !archived;

  return (
    <div className={`tree-section ${open ? '' : 'collapsed'}`}>
      <div
        className="tree-section-header"
        onClick={() => onToggleOpen?.(code)}
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === 'ArrowLeft' && open) {
            event.preventDefault();
            onToggleOpen?.(code, false);
          }
          if (event.key === 'ArrowRight' && !open) {
            event.preventDefault();
            onToggleOpen?.(code, true);
          }
        }}
      >
        <button className="tree-chevron" style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, display: 'flex', alignItems: 'center' }}
          onClick={(e) => { e.stopPropagation(); onToggleOpen?.(code); }} aria-label={open ? 'Collapse section' : 'Expand section'}>
          {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </button>
        <span className="tree-section-code">{code}</span>
        <span className="tree-section-name">{section.section_name}</span>
        {section.locked && (
          <span className="badge badge-amber tip" data-tip="Locked by workflow gate. Resolve required step in Risk Assessment/Quality flow or enable gate override (Partner/Admin with reason).">
            <Lock size={11} /> Locked
          </span>
        )}
        <div className="tree-section-meta">
          {total > 0 && (
            <>
              <div className="progress-stack" style={{ width: 92 }} title={`Not started ${stage.notStarted}, prepared ${stage.prepared}, in progress ${stage.inProgress}, reviewed ${stage.reviewed}, approved ${stage.approved}`}>
                <span style={{ width: `${stage.pct.notStarted}%`, background: 'var(--text-muted)' }} />
                <span style={{ width: `${stage.pct.prepared}%`, left: `${stage.pct.notStarted}%`, background: 'var(--brand)' }} />
                <span style={{ width: `${stage.pct.inProgress}%`, left: `${stage.pct.notStarted + stage.pct.prepared}%`, background: 'var(--blue)' }} />
                <span style={{ width: `${stage.pct.reviewed}%`, left: `${stage.pct.notStarted + stage.pct.prepared + stage.pct.inProgress}%`, background: 'var(--amber)' }} />
                <span style={{ width: `${stage.pct.approved}%`, left: `${stage.pct.notStarted + stage.pct.prepared + stage.pct.inProgress + stage.pct.reviewed}%`, background: 'var(--green)' }} />
              </div>
              <span className="tree-count">{finalised}/{total}</span>
            </>
          )}
          {canCreateFolder && !section.locked && (
            <div className="tree-row-actions">
              <button className="icon-btn tip" data-tip="New folder"
                onClick={(e) => { e.stopPropagation(); onCreateFolderInSection(); }}>
                <FolderPlus size={14} />
              </button>
            </div>
          )}
        </div>
      </div>

      {open && (
        <div>
          {code === '2000' && (
            <div className="risk-launcher-card" role="region" aria-label="Risk assessment launcher">
              <div className="risk-launcher-top">
                <div>
                  <div className="risk-launcher-title">Run Risk Assessment</div>
                  <div className="risk-launcher-subtitle">
                    {riskLauncher?.loading
                      ? 'Checking session state...'
                      : riskLauncher?.error
                        ? 'Session state unavailable. Open the Risk Assessment tab to refresh.'
                        : `Stage: ${riskStage.replace('_', ' ')}`}
                  </div>
                </div>
                <button
                  className="btn btn-sm btn-primary"
                  onClick={(event) => {
                    event.stopPropagation();
                    onOpenRiskAgent?.();
                  }}
                >
                  {riskStage === 'running' ? 'Open Run Monitor' : riskStage === 'complete' ? 'Open Gate Review' : 'Open Launcher'}
                </button>
              </div>

              {!riskLauncher?.loading && !riskLauncher?.error && (
                <>
                  <div className="risk-launcher-progress">
                    <span className={`badge ${canRun ? 'badge-green' : 'badge-amber'}`}>
                      {canRun ? 'Ready to run' : `${readyCount}/${readiness.length} checks complete`}
                    </span>
                  </div>
                  <div className="risk-launcher-list">
                    {readiness.map((item) => (
                      <div className={`risk-launcher-item ${item.ok ? 'is-ok' : 'is-missing'}`} key={item.label}>
                        {item.ok ? <CheckCircle2 size={13} /> : <ShieldAlert size={13} />}
                        <span>{item.label}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}

          {section.folders?.length === 0 ? (
            <div className="tree-empty-folder" style={{ paddingLeft: 34 }}>
              <span><Folder size={13} /> No folders yet</span>
              {canCreateFolder && !section.locked && (
                <button className="btn btn-soft btn-xs" onClick={onCreateFolderInSection}>
                  <FolderPlus size={12} /> Add folder
                </button>
              )}
            </div>
          ) : (
            section.folders?.map(folder => (
              <FolderNode
                key={folder.folder_id}
                folder={folder}
                depth={0}
                engagementId={engagementId}
                onSelectWP={onSelectWP}
                onRefresh={onRefresh}
                archived={archived}
                locked={section.locked}
                selectedWpIds={selectedWpIds}
                onToggleWP={onToggleWP}
                isFolderOpen={isFolderOpen}
                onToggle={onToggleFolderOpen}
              />
            ))
          )}
        </div>
      )}
    </div>
  );
}

function ActivityLog({ engagementId }) {
  const prefScope = useMemo(() => ({ type: 'engagement', engagementId }), [engagementId]);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [eventFilter, setEventFilter] = usePersistentState('activity.filter', 'all', {
    scope: prefScope,
    sync: true,
    enum: ['all', 'review', 'risk', 'engagement', 'team'],
  });

  useEffect(() => {
    engApi.events(engagementId).then(r => setEvents(r.data.data || [])).finally(() => setLoading(false));
  }, [engagementId]);

  const visibleEvents = useMemo(() => {
    if (eventFilter === 'all') return events;
    if (eventFilter === 'review') return events.filter((ev) => String(ev.event_type || '').includes('review') || String(ev.event_type || '').includes('note'));
    if (eventFilter === 'risk') return events.filter((ev) => String(ev.event_type || '').includes('risk'));
    if (eventFilter === 'engagement') return events.filter((ev) => String(ev.event_type || '').includes('engagement'));
    if (eventFilter === 'team') return events.filter((ev) => String(ev.event_type || '').includes('user'));
    return events;
  }, [events, eventFilter]);

  const eventMeta = (type) => {
    const map = {
      'engagement.created':     { Icon: Sparkles,      color: 'var(--green)', label: 'Engagement created' },
      'wp.uploaded':            { Icon: Upload,         color: 'var(--blue)',  label: 'Working paper uploaded' },
      'review.submitted':       { Icon: Send,           color: 'var(--blue)',  label: 'Submitted for review' },
      'note.raised':            { Icon: AlertTriangle,  color: 'var(--red)',   label: 'Review note raised' },
      'note.closed':            { Icon: CheckCircle2,   color: 'var(--green)', label: 'Review note closed' },
      'review.finalised':       { Icon: CheckCircle2,   color: 'var(--green)', label: 'Working paper finalised' },
      'engagement.archived':    { Icon: Archive,        color: 'var(--text-muted)', label: 'Engagement archived' },
      'engagement.reopened':    { Icon: Unlock,         color: 'var(--amber)', label: 'Engagement reopened' },
      'engagement.rollforward': { Icon: RotateCcw,      color: 'var(--blue)',  label: 'Roll-forward created' },
      'signoff.recorded':       { Icon: PenLine,        color: 'var(--brand)', label: 'Sign-off recorded' },
      'user.assigned':          { Icon: UserRound,      color: 'var(--brand)', label: 'User assigned' },
    };
    return map[type] || { Icon: Activity, color: 'var(--text-muted)', label: type };
  };

  return (
    <div style={{ flex:1, overflowY:'auto', padding:'20px 28px' }}>
      <div style={{ fontSize:16, fontWeight:700, marginBottom:16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span>Activity Log</span>
        <select className="select" value={eventFilter} onChange={(event) => setEventFilter(event.target.value)}>
          <option value="all">All events</option>
          <option value="review">Review events</option>
          <option value="risk">Risk events</option>
          <option value="engagement">Engagement events</option>
          <option value="team">Team events</option>
        </select>
      </div>
      {loading ? (
        <div style={{ color:'var(--text-muted)',fontSize:13 }}>Loading…</div>
      ) : visibleEvents.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon"><Activity size={24}/></div>
          <div className="empty-state-title">No activity yet</div>
        </div>
      ) : (
        <div className="activity-feed">
          {visibleEvents.map(ev => {
            const { Icon, color, label } = eventMeta(ev.event_type);
            return (
              <div key={ev.event_id} className="activity-item">
                <div className="activity-icon" style={{ color }}>
                  <Icon size={15} />
                </div>
                <div className="activity-body">
                  <div className="activity-label">{label}</div>
                  <div className="activity-sub">
                    {ev.actor_name && <span>{ev.actor_name}</span>}
                    {ev.actor_name && ev.timestamp && <span className="activity-dot">·</span>}
                    {ev.timestamp && <span>{formatDateTime(ev.timestamp)}</span>}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

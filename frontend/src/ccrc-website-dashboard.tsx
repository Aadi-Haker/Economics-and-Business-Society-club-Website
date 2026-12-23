import { useEffect, useMemo, useState } from 'react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiUrl } from './api-url';

type AdminView = 'applications' | 'messages' | 'members' | 'events' | 'gallery' | 'announcements' | 'homepage' | 'site-content' | 'settings' | 'users' | 'roles' | 'audit' | 'tickets';
type DashboardActivity = { action: string; entity_type: string; created_at: string; actor: string };
type MonthlyActivity = { month: string; applications: number; registrations: number };
type DashboardData = {
  total_members: number;
  active_members: number;
  total_events: number;
  published_events: number;
  draft_events: number;
  scheduled_events: number;
  archived_events: number;
  upcoming_events: number;
  ongoing_events: number;
  past_events: number;
  total_administrators: number;
  active_administrators: number;
  pending_applications: number;
  site_content_items: number;
  published_site_content: number;
  draft_site_content: number;
  announcements: number;
  gallery_items: number;
  monthly_activity: MonthlyActivity[];
  recent_activity: DashboardActivity[];
};
type HealthData = { status?: string; database?: string; cache?: string; worker?: { status?: string } };
type NavigationItem = { label: string; icon: string; view: AdminView; group: string };

const navigation: NavigationItem[] = [
  { label: 'Manage events', icon: '▦', view: 'events', group: 'Website operations' },
  { label: 'Manage members', icon: '♙', view: 'members', group: 'Website operations' },
  { label: 'Homepage sections', icon: '⌂', view: 'homepage', group: 'Website content' },
  { label: 'Page content', icon: '▤', view: 'site-content', group: 'Website content' },
  { label: 'Announcements', icon: '▣', view: 'announcements', group: 'Website content' },
  { label: 'Media gallery', icon: '▧', view: 'gallery', group: 'Website content' },
  { label: 'Website settings', icon: '⚙', view: 'settings', group: 'Website content' },
  { label: 'Admin accounts', icon: '♧', view: 'users', group: 'Administration' },
  { label: 'Roles & permissions', icon: '◈', view: 'roles', group: 'Administration' },
  { label: 'Activity logs', icon: '⌕', view: 'audit', group: 'Administration' },
  { label: 'Applications', icon: '▥', view: 'applications', group: 'Administration' },
  { label: 'Visitor inbox', icon: '✉', view: 'messages', group: 'Administration' },
  { label: 'Support tickets', icon: '▣', view: 'tickets', group: 'Administration' },
];

const numberFormat = new Intl.NumberFormat();
const formatCount = (value: number | undefined) => numberFormat.format(Number(value) || 0);

function openAdminView(view?: AdminView) {
  window.dispatchEvent(new CustomEvent('ccrc:platform-exit', { detail: { view } }));
}

async function readJson(response: Response) {
  return response.json().catch(() => ({}));
}

export function CcrcWebsiteDashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [search, setSearch] = useState('');
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandIndex, setCommandIndex] = useState(0);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const [dashboardResponse, healthResponse] = await Promise.all([
          fetch(apiUrl('/api/v1/admin/dashboard'), { credentials: 'include' }),
          fetch(apiUrl('/api/v1/health'), { credentials: 'include' }).catch(() => null),
        ]);
        const dashboardPayload = await readJson(dashboardResponse);
        if (!dashboardResponse.ok) throw new Error(dashboardPayload.detail || 'Website statistics could not be loaded.');
        if (!dashboardPayload.data) throw new Error('The dashboard response did not contain website statistics.');
        const healthPayload = healthResponse ? await readJson(healthResponse) : {};
        if (active) {
          setData(dashboardPayload.data as DashboardData);
          setHealth((healthPayload.data || (healthResponse?.ok ? null : { status: 'unavailable' })) as HealthData | null);
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Website statistics could not be loaded.');
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, [refreshKey]);

  const filteredNavigation = useMemo(
    () => navigation.filter(item => `${item.label} ${item.group}`.toLowerCase().includes(search.toLowerCase())),
    [search],
  );

  useEffect(() => {
    if (!commandOpen) return;
    function handleKeys(event: KeyboardEvent) {
      if (event.key === 'Escape') setCommandOpen(false);
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (!filteredNavigation.length) return;
        const direction = event.key === 'ArrowDown' ? 1 : -1;
        setCommandIndex(index => (index + direction + filteredNavigation.length) % filteredNavigation.length);
      }
      if (event.key === 'Enter' && filteredNavigation[commandIndex]) {
        event.preventDefault();
        openAdminView(filteredNavigation[commandIndex].view);
      }
    }
    window.addEventListener('keydown', handleKeys);
    return () => window.removeEventListener('keydown', handleKeys);
  }, [commandOpen, commandIndex, filteredNavigation]);

  useEffect(() => {
    function handleGlobalKeys(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearch('');
        setCommandIndex(0);
        setCommandOpen(true);
      }
    }
    window.addEventListener('keydown', handleGlobalKeys);
    return () => window.removeEventListener('keydown', handleGlobalKeys);
  }, []);

  useEffect(() => {
    function closeNavigationOverlays() {
      setCommandOpen(false);
      setMobileNavOpen(false);
    }
    window.addEventListener('ccrc:platform-exit', closeNavigationOverlays);
    return () => window.removeEventListener('ccrc:platform-exit', closeNavigationOverlays);
  }, []);

  const counts = data ? [
    { label: 'Members', value: data.total_members, detail: `${formatCount(data.active_members)} active members`, icon: '♙', view: 'members' as AdminView },
    { label: 'Events', value: data.total_events, detail: `${formatCount(data.upcoming_events)} upcoming · ${formatCount(data.ongoing_events)} ongoing · ${formatCount(data.past_events)} past`, icon: '▦', view: 'events' as AdminView },
    { label: 'Published events', value: data.published_events, detail: `${formatCount(data.scheduled_events)} scheduled for publication`, icon: '◷', view: 'events' as AdminView },
    { label: 'Past events', value: data.past_events, detail: `${formatCount(data.draft_events)} drafts · ${formatCount(data.archived_events)} archived`, icon: '◴', view: 'events' as AdminView },
    { label: 'Admin accounts', value: data.total_administrators, detail: `${formatCount(data.active_administrators)} active accounts`, icon: '♧', view: 'users' as AdminView },
    { label: 'Pending applications', value: data.pending_applications, detail: 'Membership applications awaiting review', icon: '▥', view: 'applications' as AdminView },
  ] : [];

  return <div className="sa-app ccrc-admin-app">
    <button className={`sa-mobile-backdrop${mobileNavOpen ? ' is-visible' : ''}`} type="button" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />
    <aside className={`sa-sidebar${mobileNavOpen ? ' is-open' : ''}`} aria-label="Website management navigation">
      <div className="sa-brand"><span className="sa-brand-mark" aria-hidden="true"><i /><i /><i /></span><span><strong>CCRC EBS</strong><small>WEBSITE CONTROL</small></span></div>
      <div className="sa-workspace"><span className="sa-workspace-avatar">C</span><span><strong>Website administration</strong><small>Super Administrator</small></span></div>
      <nav className="sa-nav-group" aria-label="Dashboard"><span className="sa-nav-caption">Dashboard</span><button className="sa-nav-link is-active" type="button" aria-current="page"><span className="sa-nav-icon" aria-hidden="true">◫</span><span>Website overview</span></button></nav>
      {['Website operations', 'Website content', 'Administration'].map(group => <nav className="sa-nav-group" key={group} aria-label={group}><span className="sa-nav-caption">{group}</span>{navigation.filter(item => item.group === group).map(item => <button className="sa-nav-link" key={item.view} type="button" onClick={() => openAdminView(item.view)}><span className="sa-nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span></button>)}</nav>)}
      <div className="sa-sidebar-bottom"><div className="sa-help-card"><span className="sa-help-icon">i</span><strong>Changes are protected</strong><small>Management actions use your assigned permissions and are recorded.</small><a href="/" target="_blank" rel="noreferrer">Open public website <span aria-hidden="true">↗</span></a></div><button className="sa-sidebar-profile" type="button" onClick={() => openAdminView()}><span className="sa-profile-avatar">SA</span><span><strong>Super Administrator</strong><small>Return to administration</small></span><span className="sa-profile-more" aria-hidden="true">↗</span></button></div>
    </aside>
    <div className="sa-main">
      <header className="sa-topbar">
        <button className="sa-mobile-menu" type="button" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}>☰</button>
        <label className="sa-global-search"><span aria-hidden="true">⌕</span><input aria-label="Search management pages" placeholder="Search management pages…" value={search} onChange={event => setSearch(event.target.value)} onFocus={event => { if (event.currentTarget.value) setCommandOpen(true); }} onKeyDown={event => { if (event.key === 'Enter' && filteredNavigation[0]) openAdminView(filteredNavigation[0].view); if (event.key === 'Escape') setSearch(''); }} /><button type="button" onClick={() => { setSearch(''); setCommandOpen(true); }} aria-label="Open quick navigation"><kbd>Ctrl K</kbd></button></label>
        <div className="sa-topbar-actions"><a className="sa-button sa-button-outline" href="/" target="_blank" rel="noreferrer">View website <span aria-hidden="true">↗</span></a><button className="sa-button sa-button-primary" type="button" onClick={() => openAdminView()}>Return to admin workspace</button></div>
      </header>
      <section className="sa-content" aria-label="CCRC website dashboard">
        <div className="sa-page-heading"><div><div className="sa-breadcrumb"><span>CCRC EBS</span><span>/</span><strong>Website overview</strong></div><h1>Website overview</h1><p>Real activity from your website database. Choose a section to manage its published content.</p></div><div className="sa-page-heading-actions"><button className="sa-button sa-button-outline" type="button" onClick={() => setRefreshKey(key => key + 1)} disabled={loading}>↻ Refresh data</button></div></div>
        {loading && <div className="sa-skeleton-content" aria-label="Loading website statistics" aria-busy="true"><div className="sa-skeleton-grid">{Array.from({ length: 6 }, (_, index) => <div className="sa-skeleton sa-skeleton-kpi" key={index} />)}</div><div className="sa-skeleton sa-skeleton-chart" /><div className="sa-skeleton sa-skeleton-table" /></div>}
        {!loading && error && <div className="sa-error-state" role="alert"><span className="sa-error-mark">!</span><div><strong>Website data could not be loaded</strong><p>{error}</p></div><button className="sa-button sa-button-primary" type="button" onClick={() => setRefreshKey(key => key + 1)}>Retry</button></div>}
        {!loading && !error && data && <div className="sa-page-content">
          <div className="sa-kpi-grid">{counts.map(card => <button className="sa-kpi-card ccrc-kpi-card" key={card.label} type="button" onClick={() => openAdminView(card.view)}><div className="sa-kpi-top"><span className="sa-kpi-icon">{card.icon}</span><span className="ccrc-kpi-arrow" aria-hidden="true">↗</span></div><span className="sa-kpi-label">{card.label}</span><strong>{formatCount(card.value)}</strong><small>{card.detail}</small></button>)}</div>
          <div className="sa-grid sa-grid-analytics ccrc-overview-grid">
            <section className="sa-card sa-chart-card"><div className="sa-card-heading"><div><h3>Website activity</h3><p>Membership applications and event registrations over the last six months</p></div><span className="sa-data-source-label">Database records</span></div><div className="sa-chart-legend"><span><i className="sa-legend-revenue" /> Applications</span><span><i className="sa-legend-tenants" /> Event registrations</span></div><div className="sa-revenue-chart ccrc-activity-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data.monthly_activity || []} margin={{ top: 10, right: 12, left: -20, bottom: 0 }}><defs><linearGradient id="ccrcApplicationFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#17336d" stopOpacity={0.19} /><stop offset="100%" stopColor="#17336d" stopOpacity={0} /></linearGradient><linearGradient id="ccrcRegistrationFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#d5a53e" stopOpacity={0.18} /><stop offset="100%" stopColor="#d5a53e" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="#e9edf4" vertical={false} /><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: '#69758a', fontSize: 12 }} /><YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: '#69758a', fontSize: 11 }} /><Tooltip contentStyle={{ border: '1px solid #dfe5ee', borderRadius: 10 }} /><Area type="monotone" dataKey="applications" name="Applications" stroke="#17336d" strokeWidth={2.5} fill="url(#ccrcApplicationFill)" /><Area type="monotone" dataKey="registrations" name="Event registrations" stroke="#c3912d" strokeWidth={2.5} fill="url(#ccrcRegistrationFill)" /></AreaChart></ResponsiveContainer></div>{!data.monthly_activity?.some(item => item.applications || item.registrations) && <p className="ccrc-chart-empty">No application or registration activity has been recorded for these months.</p>}</section>
            <section className="sa-card ccrc-website-summary"><div className="sa-card-heading"><div><h3>Website content</h3><p>Managed content stored in the website</p></div></div><button type="button" onClick={() => openAdminView('site-content')}><span><strong>Page content</strong><small>{formatCount(data.published_site_content)} published · {formatCount(data.draft_site_content)} drafts</small></span><b>{formatCount(data.site_content_items)}</b></button><button type="button" onClick={() => openAdminView('announcements')}><span><strong>Announcements</strong><small>News and public updates</small></span><b>{formatCount(data.announcements)}</b></button><button type="button" onClick={() => openAdminView('gallery')}><span><strong>Media gallery</strong><small>Photos and event media</small></span><b>{formatCount(data.gallery_items)}</b></button><button type="button" onClick={() => openAdminView('homepage')}><span><strong>Homepage</strong><small>Sections, text, banners and featured items</small></span><b aria-hidden="true">↗</b></button></section>
          </div>
          <div className="sa-grid sa-grid-ops ccrc-overview-grid">
            <section className="sa-card"><div className="sa-card-heading"><div><h3>Recent administrative activity</h3><p>Actions recorded by the existing audit system</p></div><button className="sa-link-button" type="button" onClick={() => openAdminView('audit')}>Open activity logs →</button></div><div className="sa-audit-list">{data.recent_activity?.length ? data.recent_activity.map((item, index) => <div className="sa-audit-row" key={`${item.created_at}-${index}`}><span className="sa-user-avatar sa-avatar-blue">{(item.actor || 'A').slice(0, 1).toUpperCase()}</span><div className="sa-audit-description"><strong>{item.actor || 'Staff account'}</strong><span>{item.action.replaceAll('_', ' ')}</span><small>{item.entity_type}</small></div><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></div>) : <div className="ccrc-empty-activity">No administrative activity has been recorded yet.</div>}</div></section>
            <section className="sa-card ccrc-health-card"><div className="sa-card-heading"><div><h3>System health</h3><p>Current checks from the application</p></div><span className={`ccrc-health-indicator${health?.status === 'ok' ? ' is-healthy' : ' is-unknown'}`}><i />{health?.status === 'ok' ? 'Available' : health?.status === 'unavailable' ? 'Needs attention' : 'Status unavailable'}</span></div><div className="ccrc-health-list">{[['Database', health?.database], ['Cache', health?.cache], ['Background worker', health?.worker?.status]].map(([label, status]) => <div key={label}><span>{label}</span><strong className={status === 'ok' ? 'is-healthy' : status === 'not_configured' ? 'is-unknown' : 'is-warning'}>{status === 'ok' ? 'Connected' : status === 'not_configured' ? 'Not configured' : status || 'Unavailable'}</strong></div>)}</div><p className="ccrc-health-note">This is a live health check, not an uptime history or performance guarantee.</p></section>
          </div>
          <section className="sa-card ccrc-quick-actions"><div className="sa-card-heading"><div><h3>Quick management</h3><p>Open the existing, permission-checked management tools</p></div></div><div className="ccrc-shortcut-grid">{navigation.slice(0, 10).map(item => <button type="button" className="ccrc-shortcut" key={item.view} onClick={() => openAdminView(item.view)}><span aria-hidden="true">{item.icon}</span><strong>{item.label}</strong><small>Open management tools <b aria-hidden="true">→</b></small></button>)}</div></section>
        </div>}
        <footer className="sa-footer"><span>CCRC Economics and Business Society · Website Management</span><span>All changes use existing backend permissions and database records.</span></footer>
      </section>
    </div>
    {commandOpen && <div className="sa-modal-scrim sa-command-scrim" role="presentation" onClick={() => setCommandOpen(false)}><section className="sa-command-modal" role="dialog" aria-modal="true" aria-label="Quick navigation" onClick={event => event.stopPropagation()}><label className="sa-command-search"><span aria-hidden="true">⌕</span><input autoFocus aria-label="Search management pages" placeholder="Search management pages…" value={search} onChange={event => { setSearch(event.target.value); setCommandIndex(0); }} /><kbd>ESC</kbd></label><div className="sa-command-items">{filteredNavigation.map((item, index) => <button className={index === commandIndex ? 'is-active' : ''} type="button" key={item.view} onMouseEnter={() => setCommandIndex(index)} onClick={() => openAdminView(item.view)}><span className="sa-nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span><small>{item.group}</small><kbd>↵</kbd></button>)}</div><div className="sa-command-footer">Use <kbd>↑</kbd><kbd>↓</kbd> to move and <kbd>Enter</kbd> to open · <kbd>Esc</kbd> to close</div></section></div>}
  </div>;
}

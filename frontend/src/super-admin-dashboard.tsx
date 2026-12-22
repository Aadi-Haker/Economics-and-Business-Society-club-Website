import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './super-admin-dashboard.css';

type PlatformPage = 'overview' | 'tenants' | 'users' | 'billing' | 'usage' | 'audit' | 'flags' | 'health' | 'settings';
type TenantStatus = 'Active' | 'Trial' | 'Past due' | 'Suspended';
type Tenant = { id: string; name: string; domain: string; plan: string; status: TenantStatus; users: number; mrr: number; region: string; joined: string; owner: string };

const navigation: { id: PlatformPage; label: string; icon: string; group: string }[] = [
  { id: 'overview', label: 'Overview', icon: '◫', group: 'Workspace' },
  { id: 'tenants', label: 'Tenants / Organizations', icon: '▦', group: 'Workspace' },
  { id: 'users', label: 'Users & Roles', icon: '♙', group: 'Workspace' },
  { id: 'billing', label: 'Billing & Subscriptions', icon: '◈', group: 'Workspace' },
  { id: 'usage', label: 'Usage & Analytics', icon: '⌁', group: 'Insights' },
  { id: 'audit', label: 'Audit Logs', icon: '⌕', group: 'Insights' },
  { id: 'flags', label: 'Feature Flags', icon: '⚑', group: 'Platform' },
  { id: 'health', label: 'System Health', icon: '♥', group: 'Platform' },
  { id: 'settings', label: 'Settings', icon: '⚙', group: 'Platform' },
];

const initialTenants: Tenant[] = [
  { id: 'TEN-2048', name: 'Northstar Health', domain: 'northstar.health', plan: 'Enterprise', status: 'Active', users: 428, mrr: 12800, region: 'US East', joined: '2024-02-14', owner: 'Olivia Chen' },
  { id: 'TEN-2047', name: 'Meridian Labs', domain: 'meridianlabs.io', plan: 'Growth', status: 'Active', users: 186, mrr: 4200, region: 'EU West', joined: '2024-03-08', owner: 'Noah Williams' },
  { id: 'TEN-2046', name: 'Acme Financial', domain: 'acmefinancial.com', plan: 'Enterprise', status: 'Past due', users: 312, mrr: 9600, region: 'US West', joined: '2024-04-19', owner: 'Sofia Patel' },
  { id: 'TEN-2045', name: 'Juniper Commerce', domain: 'juniper.shop', plan: 'Growth', status: 'Active', users: 94, mrr: 2800, region: 'AP Southeast', joined: '2024-05-02', owner: 'Ethan Brooks' },
  { id: 'TEN-2044', name: 'Atlas Education', domain: 'atlas.edu', plan: 'Starter', status: 'Trial', users: 38, mrr: 0, region: 'US Central', joined: '2024-05-16', owner: 'Mia Thompson' },
  { id: 'TEN-2043', name: 'Cedar & Stone', domain: 'cedarstone.co', plan: 'Growth', status: 'Active', users: 121, mrr: 3500, region: 'EU North', joined: '2024-06-11', owner: 'Lucas Martin' },
  { id: 'TEN-2042', name: 'Bluebird Mobility', domain: 'bluebird.move', plan: 'Starter', status: 'Suspended', users: 22, mrr: 0, region: 'US East', joined: '2024-06-25', owner: 'Amara Johnson' },
  { id: 'TEN-2041', name: 'Solstice Energy', domain: 'solstice.energy', plan: 'Enterprise', status: 'Active', users: 266, mrr: 11400, region: 'EU West', joined: '2024-07-04', owner: 'Theo Laurent' },
  { id: 'TEN-2040', name: 'Pebble Creative', domain: 'pebble.design', plan: 'Growth', status: 'Trial', users: 56, mrr: 0, region: 'AP Northeast', joined: '2024-07-17', owner: 'Ava Robinson' },
];

const revenueSeries = [
  { month: 'Jan', revenue: 104, tenants: 238 }, { month: 'Feb', revenue: 112, tenants: 252 },
  { month: 'Mar', revenue: 108, tenants: 267 }, { month: 'Apr', revenue: 126, tenants: 284 },
  { month: 'May', revenue: 139, tenants: 301 }, { month: 'Jun', revenue: 151, tenants: 318 },
  { month: 'Jul', revenue: 162, tenants: 336 }, { month: 'Aug', revenue: 174, tenants: 351 },
  { month: 'Sep', revenue: 169, tenants: 367 }, { month: 'Oct', revenue: 193, tenants: 382 },
  { month: 'Nov', revenue: 207, tenants: 399 }, { month: 'Dec', revenue: 226, tenants: 417 },
];
const planMix = [
  { name: 'Enterprise', value: 18, color: '#6558d3' }, { name: 'Growth', value: 41, color: '#27a98a' },
  { name: 'Starter', value: 28, color: '#63a6df' }, { name: 'Trial', value: 13, color: '#d9a441' },
];
const auditEvents = [
  { actor: 'Olivia Chen', initials: 'OC', action: 'Updated SSO configuration', target: 'Northstar Health', time: '2 min ago', type: 'Security', tone: 'violet', status: 'Success' },
  { actor: 'Marcus Lee', initials: 'ML', action: 'Invited 8 members', target: 'Meridian Labs', time: '18 min ago', type: 'Users', tone: 'blue', status: 'Success' },
  { actor: 'System', initials: 'SY', action: 'Invoice payment retried', target: 'Acme Financial', time: '42 min ago', type: 'Billing', tone: 'amber', status: 'Warning' },
  { actor: 'Ava Robinson', initials: 'AR', action: 'Enabled audit export', target: 'Solstice Energy', time: '1 hr ago', type: 'Settings', tone: 'green', status: 'Success' },
  { actor: 'Daniel Kim', initials: 'DK', action: 'Changed plan to Growth', target: 'Cedar & Stone', time: '3 hrs ago', type: 'Billing', tone: 'blue', status: 'Success' },
];
const initialUsers = [
  { id: 'USR-8912', name: 'Maya Patel', email: 'maya.patel@northstar.health', tenant: 'Northstar Health', role: 'Org Admin', status: 'Active' },
  { id: 'USR-8911', name: 'Elliot Gray', email: 'elliot@meridianlabs.io', tenant: 'Meridian Labs', role: 'Billing', status: 'Active' },
  { id: 'USR-8910', name: 'Priya Shah', email: 'priya@acmefinancial.com', tenant: 'Acme Financial', role: 'Support', status: 'Active' },
  { id: 'USR-8909', name: 'Jon Bell', email: 'jon@juniper.shop', tenant: 'Juniper Commerce', role: 'Viewer', status: 'Invited' },
  { id: 'USR-8908', name: 'Simone Reed', email: 'simone@atlas.edu', tenant: 'Atlas Education', role: 'Org Admin', status: 'Active' },
];
const initialInvoices = [
  { id: 'INV-2024-0918', tenant: 'Northstar Health', date: 'Dec 01, 2024', amount: 12800, status: 'Paid' },
  { id: 'INV-2024-0917', tenant: 'Acme Financial', date: 'Dec 01, 2024', amount: 9600, status: 'Failed' },
  { id: 'INV-2024-0916', tenant: 'Meridian Labs', date: 'Nov 28, 2024', amount: 4200, status: 'Paid' },
  { id: 'INV-2024-0915', tenant: 'Solstice Energy', date: 'Nov 26, 2024', amount: 11400, status: 'Paid' },
  { id: 'INV-2024-0914', tenant: 'Cedar & Stone', date: 'Nov 24, 2024', amount: 3500, status: 'Open' },
];
const services = [
  { name: 'Public API', region: 'Global edge', latency: '42 ms', uptime: '99.99%', status: 'Operational' },
  { name: 'Authentication', region: 'US East · EU West', latency: '68 ms', uptime: '99.98%', status: 'Operational' },
  { name: 'Primary database', region: 'US East · Multi-AZ', latency: '12 ms', uptime: '99.99%', status: 'Operational' },
  { name: 'Job queue', region: 'US East', latency: '184 ms', uptime: '99.95%', status: 'Degraded' },
  { name: 'Webhooks', region: 'Global', latency: '96 ms', uptime: '99.97%', status: 'Operational' },
];
const initialFlags = [
  { key: 'advanced-analytics', label: 'Advanced analytics', description: 'Expanded retention and cohort reporting.', enabled: true, rollout: '100%', audience: 'All tenants' },
  { key: 'sso-enforcement', label: 'SSO enforcement', description: 'Require SAML sign-in for eligible organizations.', enabled: true, rollout: 'Enterprise', audience: 'Enterprise plan' },
  { key: 'ai-insights', label: 'AI-powered insights', description: 'Generate summaries and anomaly explanations.', enabled: false, rollout: '25%', audience: 'Early access' },
  { key: 'new-billing-portal', label: 'New billing portal', description: 'Updated self-serve invoice and payment experience.', enabled: true, rollout: '50%', audience: 'Growth + Enterprise' },
];
const roleMatrix = [
  { role: 'Super Admin', tenants: 'All tenants', access: ['all', 'all', 'all', 'all'] },
  { role: 'Org Admin', tenants: 'Assigned organization', access: ['manage', 'manage', 'manage', 'read'] },
  { role: 'Billing', tenants: 'Assigned organization', access: ['read', 'none', 'manage', 'read'] },
  { role: 'Support', tenants: 'Assigned organization', access: ['read', 'manage', 'read', 'read'] },
  { role: 'Viewer', tenants: 'Assigned organization', access: ['read', 'read', 'none', 'read'] },
];

const currency = (amount: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(amount);

function Sparkline({ values, positive = true }: { values: number[]; positive?: boolean }) {
  const max = Math.max(...values); const min = Math.min(...values); const spread = max - min || 1;
  const points = values.map((value, index) => `${(index / (values.length - 1)) * 100},${28 - ((value - min) / spread) * 23}`).join(' ');
  return <svg className={`sa-sparkline${positive ? '' : ' is-negative'}`} viewBox="0 0 100 32" aria-hidden="true"><polyline points={points} /></svg>;
}

function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={`sa-badge sa-badge-${tone}`}>{children}</span>;
}

export function PlatformDashboardPreview() {
  const [page, setPage] = useState<PlatformPage>('overview');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [openPopover, setOpenPopover] = useState<'notifications' | 'profile' | 'states' | null>(null);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandIndex, setCommandIndex] = useState(0);
  const [previewMode, setPreviewMode] = useState<'ready' | 'loading' | 'error' | 'empty'>('ready');
  const [period, setPeriod] = useState('30d');
  const [customStart, setCustomStart] = useState('2024-11-01');
  const [customEnd, setCustomEnd] = useState('2024-11-30');
  const [scope, setScope] = useState('production');
  const [globalSearch, setGlobalSearch] = useState('');
  const [tenantPlan, setTenantPlan] = useState('All plans');
  const [tenantStatus, setTenantStatus] = useState('All statuses');
  const [tenantSort, setTenantSort] = useState<'name' | 'mrr'>('name');
  const [tenantAscending, setTenantAscending] = useState(true);
  const [tenantPage, setTenantPage] = useState(0);
  const [tenants, setTenants] = useState(initialTenants);
  const [selectedTenant, setSelectedTenant] = useState<Tenant | null>(null);
  const [users, setUsers] = useState(initialUsers);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [flags, setFlags] = useState(initialFlags);
  const [toast, setToast] = useState('');
  const [settingsSaved, setSettingsSaved] = useState(false);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); setCommandIndex(0); setCommandOpen(true);
      }
      if (event.key === 'Escape') { setCommandOpen(false); setInviteOpen(false); setSelectedTenant(null); setOpenPopover(null); setMobileNavOpen(false); }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(''), 3200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const filteredTenants = useMemo(() => tenants.filter(tenant => {
    const matchesText = `${tenant.name} ${tenant.domain} ${tenant.id} ${tenant.owner}`.toLowerCase().includes(globalSearch.toLowerCase());
    return matchesText && (tenantPlan === 'All plans' || tenant.plan === tenantPlan) && (tenantStatus === 'All statuses' || tenant.status === tenantStatus);
  }).sort((a, b) => {
    const comparison = tenantSort === 'name' ? a.name.localeCompare(b.name) : a.mrr - b.mrr;
    return tenantAscending ? comparison : -comparison;
  }), [globalSearch, tenantPlan, tenantStatus, tenantSort, tenantAscending, tenants]);
  const pageSize = 5;
  const visibleTenants = filteredTenants.slice(tenantPage * pageSize, (tenantPage + 1) * pageSize);
  const filteredUsers = users.filter(user => `${user.name} ${user.email} ${user.tenant} ${user.role}`.toLowerCase().includes(globalSearch.toLowerCase()));
  const filteredAudit = auditEvents.filter(event => `${event.actor} ${event.action} ${event.target} ${event.type} ${event.status}`.toLowerCase().includes(globalSearch.toLowerCase()));
  const commandItems = useMemo(() => navigation.filter(item => `${item.label} ${item.group}`.toLowerCase().includes(globalSearch.toLowerCase())), [globalSearch]);
  const pageInfo = navigation.find(item => item.id === page)!;
  const choosePage = (nextPage: PlatformPage) => { setPage(nextPage); setMobileNavOpen(false); setGlobalSearch(''); setTenantPage(0); setOpenPopover(null); };
  const notify = (message: string) => setToast(message);

  useEffect(() => {
    if (!commandOpen) return;
    const handleCommandKeys = (event: KeyboardEvent) => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (commandItems.length === 0) return;
        const direction = event.key === 'ArrowDown' ? 1 : -1;
        setCommandIndex(index => (index + direction + commandItems.length) % commandItems.length);
      }
      if (event.key === 'Enter' && commandItems[commandIndex]) {
        event.preventDefault();
        choosePage(commandItems[commandIndex].id);
        setCommandOpen(false);
      }
    };
    window.addEventListener('keydown', handleCommandKeys);
    return () => window.removeEventListener('keydown', handleCommandKeys);
  }, [commandOpen, commandIndex, commandItems, choosePage]);

  function updateTenantStatus(tenant: Tenant) {
    const nextStatus: TenantStatus = tenant.status === 'Suspended' ? 'Active' : 'Suspended';
    setTenants(current => current.map(item => item.id === tenant.id ? { ...item, status: nextStatus } : item));
    setSelectedTenant(current => current?.id === tenant.id ? { ...tenant, status: nextStatus } : current);
    notify(`${tenant.name} marked ${nextStatus.toLowerCase()} in this preview.`);
  }

  function inviteUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const name = String(data.get('name') || '').trim();
    const email = String(data.get('email') || '').trim();
    const tenant = String(data.get('tenant') || 'Northstar Health');
    const role = String(data.get('role') || 'Viewer');
    setUsers(current => [{ id: `USR-${8913 + current.length - initialUsers.length}`, name, email, tenant, role, status: 'Invited' }, ...current]);
    form.reset(); setInviteOpen(false); notify(`Invitation preview created for ${email}.`);
  }

  function exportInvoices() {
    const csv = ['Invoice,Tenant,Date,Amount,Status', ...initialInvoices.map(row => [row.id, row.tenant, row.date, row.amount, row.status].map(value => `"${String(value).replaceAll('"', '""')}"`).join(','))].join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'platform-invoices-preview.csv'; link.click(); URL.revokeObjectURL(url);
    notify('Invoice preview exported as CSV.');
  }

  const renderTenants = () => <>
    <div className="sa-toolbar sa-tenant-toolbar">
      <label className="sa-field sa-search-field"><span className="sa-sr-only">Search tenants</span><span aria-hidden="true">⌕</span><input aria-label="Search tenants" value={globalSearch} onChange={event => { setGlobalSearch(event.target.value); setTenantPage(0); }} placeholder="Search organizations…" /></label>
      <label className="sa-field"><span className="sa-sr-only">Plan filter</span><select aria-label="Plan filter" value={tenantPlan} onChange={event => { setTenantPlan(event.target.value); setTenantPage(0); }}><option>All plans</option><option>Enterprise</option><option>Growth</option><option>Starter</option></select></label>
      <label className="sa-field"><span className="sa-sr-only">Status filter</span><select aria-label="Status filter" value={tenantStatus} onChange={event => { setTenantStatus(event.target.value); setTenantPage(0); }}><option>All statuses</option><option>Active</option><option>Trial</option><option>Past due</option><option>Suspended</option></select></label>
      <button className="sa-button sa-button-primary" type="button" onClick={() => notify('New organization setup is available in this preview.')}>＋ Add organization</button>
    </div>
    <div className="sa-table-wrap"><table className="sa-table"><thead><tr>
      <th><button className="sa-sort-button" type="button" onClick={() => { setTenantSort('name'); setTenantAscending(current => tenantSort === 'name' ? !current : true); }}>Organization ↕</button></th>
      <th>Plan</th><th>Status</th><th>Members</th><th><button className="sa-sort-button" type="button" onClick={() => { setTenantSort('mrr'); setTenantAscending(current => tenantSort === 'mrr' ? !current : false); }}>Monthly revenue ↕</button></th><th><span className="sa-sr-only">Actions</span></th>
    </tr></thead><tbody>
      {visibleTenants.map(tenant => <tr key={tenant.id}>
        <td><button className="sa-tenant-link" type="button" onClick={() => setSelectedTenant(tenant)}><span className="sa-org-avatar">{tenant.name.split(' ').map(part => part[0]).slice(0, 2).join('')}</span><span><strong>{tenant.name}</strong><small>{tenant.domain} · {tenant.id}</small></span></button></td>
        <td><span className="sa-plan-name">{tenant.plan}</span></td><td><Badge tone={tenant.status === 'Active' ? 'green' : tenant.status === 'Trial' ? 'blue' : tenant.status === 'Past due' ? 'amber' : 'red'}><i />{tenant.status}</Badge></td>
        <td>{tenant.users.toLocaleString()}</td><td className="sa-money">{currency(tenant.mrr)}</td>
        <td><div className="sa-row-actions"><button type="button" aria-label={`View ${tenant.name} details`} onClick={() => setSelectedTenant(tenant)}>Details</button><button type="button" aria-label={`${tenant.status === 'Suspended' ? 'Reactivate' : 'Suspend'} ${tenant.name}`} onClick={() => updateTenantStatus(tenant)}>{tenant.status === 'Suspended' ? 'Restore' : 'Suspend'}</button><button type="button" aria-label={`Impersonate ${tenant.name}`} onClick={() => notify(`Impersonation for ${tenant.name} is disabled in this demo.`)}>Impersonate</button></div></td>
      </tr>)}
      {visibleTenants.length === 0 && <tr><td colSpan={6}><EmptyState title="No organizations match" body="Try another search or clear the filters." action="Clear filters" onAction={() => { setGlobalSearch(''); setTenantPlan('All plans'); setTenantStatus('All statuses'); }} /></td></tr>}
    </tbody></table></div>
    <div className="sa-pagination"><span>Showing {filteredTenants.length ? tenantPage * pageSize + 1 : 0}–{Math.min((tenantPage + 1) * pageSize, filteredTenants.length)} of {filteredTenants.length} organizations</span><div><button type="button" disabled={tenantPage === 0} onClick={() => setTenantPage(page => Math.max(0, page - 1))}>← Previous</button><button type="button" disabled={(tenantPage + 1) * pageSize >= filteredTenants.length} onClick={() => setTenantPage(page => page + 1)}>Next →</button></div></div>
  </>;

  const renderUsers = () => <>
    <div className="sa-section-actions"><p>Manage platform access with clear, least-privilege roles.</p><button className="sa-button sa-button-primary" type="button" onClick={() => setInviteOpen(true)}>＋ Invite user</button></div>
    <div className="sa-table-wrap"><table className="sa-table"><thead><tr><th>User</th><th>Organization</th><th>Role</th><th>Status</th><th>Access</th></tr></thead><tbody>
      {filteredUsers.map(user => <tr key={user.id}><td><div className="sa-user-cell"><span className="sa-user-avatar">{user.name.split(' ').map(part => part[0]).join('')}</span><span><strong>{user.name}</strong><small>{user.email}</small></span></div></td><td>{user.tenant}</td><td><Badge tone="violet">{user.role}</Badge></td><td><Badge tone={user.status === 'Active' ? 'green' : 'amber'}><i />{user.status}</Badge></td><td><button className="sa-link-button" type="button" onClick={() => { setUsers(current => current.map(item => item.id === user.id ? { ...item, status: item.status === 'Active' ? 'Suspended' : 'Active' } : item)); notify(`${user.name} access updated in this preview.`); }}>{user.status === 'Active' ? 'Suspend access' : 'Activate access'}</button></td></tr>)}
      {filteredUsers.length === 0 && <tr><td colSpan={5}><EmptyState title="No matching users" body="Try a different search term." action="Clear search" onAction={() => setGlobalSearch('')} /></td></tr>}
    </tbody></table></div>
    <section className="sa-card sa-role-matrix"><div className="sa-card-heading"><div><h3>Role permissions</h3><p>What each role can do across the organization workspace.</p></div><Badge tone="neutral">5 roles</Badge></div>
      <div className="sa-table-wrap"><table className="sa-table sa-matrix"><thead><tr><th>Role</th><th>Scope</th><th>Members</th><th>Content</th><th>Billing</th><th>Reports</th></tr></thead><tbody>{roleMatrix.map(role => <tr key={role.role}><th scope="row">{role.role}</th><td>{role.tenants}</td>{role.access.map((permission, index) => <td key={index}><span className={`sa-permission sa-permission-${permission}`}>{permission === 'all' ? 'Full access' : permission === 'manage' ? 'Manage' : permission === 'read' ? 'View' : '—'}</span></td>)}</tr>)}</tbody></table></div>
    </section>
  </>;

  const renderInvoices = () => <>
    <div className="sa-alert sa-alert-danger"><span className="sa-alert-icon">!</span><div><strong>1 payment needs attention</strong><p>Acme Financial’s December invoice failed. Retry or contact the billing owner.</p></div><button type="button" onClick={() => choosePage('tenants')}>Review account <span aria-hidden="true">→</span></button></div>
    <div className="sa-plan-grid">{[
      { name: 'Starter', price: '$49', count: '28 organizations', description: 'For small teams getting started', tone: 'blue' },
      { name: 'Growth', price: '$299', count: '41 organizations', description: 'For growing operations teams', tone: 'green' },
      { name: 'Enterprise', price: 'Custom', count: '18 organizations', description: 'Advanced controls and support', tone: 'violet' },
    ].map(plan => <article className="sa-plan-card" key={plan.name}><div className={`sa-plan-mark ${plan.tone}`}>{plan.name === 'Starter' ? 'S' : plan.name === 'Growth' ? 'G' : 'E'}</div><div><h3>{plan.name}</h3><p>{plan.description}</p></div><strong className="sa-plan-price">{plan.price}<small>{plan.price !== 'Custom' ? ' / month' : ''}</small></strong><span>{plan.count}</span></article>)}</div>
    <section className="sa-card"><div className="sa-card-heading"><div><h3>Recent invoices</h3><p>Sample invoices across the latest billing cycle.</p></div><button className="sa-button sa-button-outline" type="button" onClick={exportInvoices}>↓ Export CSV</button></div>
      <div className="sa-table-wrap"><table className="sa-table"><thead><tr><th>Invoice</th><th>Organization</th><th>Issued</th><th>Amount</th><th>Status</th><th>Action</th></tr></thead><tbody>{initialInvoices.map(invoice => <tr key={invoice.id}><td><strong>{invoice.id}</strong></td><td>{invoice.tenant}</td><td>{invoice.date}</td><td className="sa-money">{currency(invoice.amount)}</td><td><Badge tone={invoice.status === 'Paid' ? 'green' : invoice.status === 'Failed' ? 'red' : 'amber'}><i />{invoice.status}</Badge></td><td><button className="sa-link-button" type="button" onClick={() => notify(`${invoice.id} opened in the invoice preview.`)}>{invoice.status === 'Failed' ? 'Retry payment' : 'View invoice'}</button></td></tr>)}</tbody></table></div>
    </section>
  </>;

  const renderAudit = () => <>
    <div className="sa-toolbar"><label className="sa-field sa-search-field"><span aria-hidden="true">⌕</span><input aria-label="Search audit logs" value={globalSearch} onChange={event => setGlobalSearch(event.target.value)} placeholder="Search actor, action, organization…" /></label><label className="sa-field"><span className="sa-sr-only">Activity type filter</span><select aria-label="Activity type filter"><option>All activity</option><option>Security</option><option>Billing</option><option>Users</option></select></label><button className="sa-button sa-button-outline" type="button" onClick={() => notify('Audit log sample exported.')}>↓ Export</button></div>
    <section className="sa-card"><div className="sa-card-heading"><div><h3>Platform activity</h3><p>Recent privileged actions across organizations.</p></div><Badge tone="neutral">Live sample</Badge></div><div className="sa-audit-list">{filteredAudit.map((item, index) => <div className="sa-audit-row" key={`${item.time}-${index}`}><span className={`sa-user-avatar sa-avatar-${item.tone}`}>{item.initials}</span><div className="sa-audit-description"><strong>{item.actor}</strong><span>{item.action}</span><small>{item.target} · {item.type}</small></div><time>{item.time}</time><Badge tone={item.status === 'Success' ? 'green' : 'amber'}>{item.status}</Badge></div>)}{filteredAudit.length === 0 && <EmptyState title="No matching activity" body="Try a different search term." action="Clear search" onAction={() => setGlobalSearch('')} />}</div></section>
  </>;

  const renderFlags = () => <section className="sa-card"><div className="sa-card-heading"><div><h3>Feature rollout controls</h3><p>Preview toggles only; changes are not persisted to a live service.</p></div><Badge tone="amber">Preview mode</Badge></div><div className="sa-flags-list">{flags.map(flag => <article className="sa-flag-row" key={flag.key}><div className="sa-flag-symbol">⚑</div><div className="sa-flag-copy"><strong>{flag.label}</strong><p>{flag.description}</p><small><code>{flag.key}</code> · {flag.audience}</small></div><div className="sa-flag-rollout">{flag.rollout}</div><button className={`sa-toggle${flag.enabled ? ' is-on' : ''}`} role="switch" aria-checked={flag.enabled} aria-label={`${flag.enabled ? 'Disable' : 'Enable'} ${flag.label}`} type="button" onClick={() => { setFlags(current => current.map(item => item.key === flag.key ? { ...item, enabled: !item.enabled } : item)); notify(`${flag.label} preview ${flag.enabled ? 'disabled' : 'enabled'}.`); }}><span /></button></article>)}</div></section>;

  const renderHealth = () => <>
    <div className="sa-health-banner"><span className="sa-health-pulse" /><div><strong>All critical systems operational</strong><p>One service is experiencing elevated queue latency. Last checked 24 seconds ago.</p></div><button className="sa-button sa-button-outline" type="button" onClick={() => notify('Health checks refreshed for the preview.')}>↻ Refresh</button></div>
    <section className="sa-card"><div className="sa-card-heading"><div><h3>Service status</h3><p>Regional service signals and rolling 30-day uptime.</p></div><Badge tone="green"><i />99.98% platform uptime</Badge></div><div className="sa-service-list">{services.map(service => <div className="sa-service-row" key={service.name}><span className={`sa-service-dot ${service.status === 'Operational' ? 'is-healthy' : 'is-warning'}`} /><div className="sa-service-name"><strong>{service.name}</strong><small>{service.region}</small></div><span className="sa-service-latency">{service.latency}<small>latency</small></span><span className="sa-service-uptime">{service.uptime}<small>uptime</small></span><Badge tone={service.status === 'Operational' ? 'green' : 'amber'}>{service.status}</Badge></div>)}</div></section>
    <div className="sa-health-metrics">{[['API response p95', '118 ms', '↓ 8 ms'], ['Queue depth', '1,284 jobs', '↑ 12%'], ['Error rate', '0.04%', '↓ 0.02%']].map(([label, value, delta]) => <article className="sa-card sa-health-metric" key={label}><span>{label}</span><strong>{value}</strong><small>{delta} vs. prior period</small></article>)}</div>
  </>;

  const renderSettings = () => <form className="sa-card sa-settings-form" onSubmit={event => { event.preventDefault(); setSettingsSaved(true); notify('Settings saved in this local preview only.'); }}><div className="sa-card-heading"><div><h3>Platform preferences</h3><p>Configuration shown for the dashboard preview.</p></div><Badge tone="neutral">Demo workspace</Badge></div><div className="sa-settings-grid"><label>Workspace name<input defaultValue="Orbit Platform" /></label><label>Support email<input type="email" defaultValue="support@orbit.example" /></label><label>Default region<select defaultValue="us-east"><option value="us-east">US East</option><option value="eu-west">EU West</option><option value="ap-southeast">AP Southeast</option></select></label><label>Default tenant plan<select defaultValue="Growth"><option>Starter</option><option>Growth</option><option>Enterprise</option></select></label></div><div className="sa-settings-note"><strong>Security defaults</strong><span>Enforce SSO for enterprise organizations</span><Badge tone="green">Enabled</Badge><span>Admin session timeout</span><strong>30 minutes</strong><span>Audit retention</span><strong>365 days</strong></div><div className="sa-form-footer"><span role="status">{settingsSaved ? 'Preview settings saved.' : 'Changes are local to this demo.'}</span><button className="sa-button sa-button-primary" type="submit">Save preview settings</button></div></form>;

  const renderOverview = () => <>
    <div className="sa-kpi-grid">{[
      { label: 'Total tenants', value: '417', delta: '+12.8%', icon: '▦', data: [25, 30, 28, 38, 42, 48, 55] },
      { label: 'Active users', value: '28,491', delta: '+8.4%', icon: '♙', data: [28, 34, 30, 41, 47, 45, 59] },
      { label: 'Monthly recurring revenue', value: '$226.4k', delta: '+14.2%', icon: '$', data: [22, 27, 35, 33, 42, 51, 61] },
      { label: 'Net revenue retention', value: '118.6%', delta: '+2.1 pts', icon: '↗', data: [39, 42, 41, 47, 46, 53, 61] },
      { label: 'System uptime', value: '99.98%', delta: '+0.03%', icon: '♥', data: [47, 50, 49, 53, 52, 56, 59] },
      { label: 'Pending approvals', value: '12', delta: '4 urgent', icon: '◷', data: [44, 35, 40, 31, 29, 22, 19], negative: true },
    ].map(card => <article className="sa-kpi-card" key={card.label}><div className="sa-kpi-top"><span className="sa-kpi-icon">{card.icon}</span><span className={`sa-kpi-delta${card.negative ? ' is-neutral' : ''}`}>{card.negative ? '• ' : '↗ '}{card.delta}</span></div><span className="sa-kpi-label">{card.label}</span><strong>{card.value}</strong><Sparkline values={card.data} positive={!card.negative} /></article>)}</div>
    <div className="sa-grid sa-grid-analytics"><section className="sa-card sa-chart-card"><div className="sa-card-heading"><div><h3>Revenue &amp; tenant growth</h3><p>Monthly recurring revenue and active organizations</p></div><button className="sa-select-chip" type="button" onClick={() => setPeriod(period === '90d' ? '30d' : '90d')}>{period === '90d' ? 'Last 90 days' : 'Last 12 months'}⌄</button></div><div className="sa-chart-legend"><span><i className="sa-legend-revenue" /> Revenue <strong>$226k</strong></span><span><i className="sa-legend-tenants" /> Active tenants <strong>417</strong></span></div><div className="sa-revenue-chart" role="img" aria-label="Sample area chart of recurring revenue and tenant growth over the last twelve months"><ResponsiveContainer width="100%" height="100%"><AreaChart data={revenueSeries.slice(period === '90d' ? -4 : 0)} margin={{ top: 8, right: 12, left: -20, bottom: 0 }}><defs><linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6558d3" stopOpacity={0.2} /><stop offset="100%" stopColor="#6558d3" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="#edf0f5" vertical={false} /><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: '#8a94a7', fontSize: 11 }} /><YAxis yAxisId="revenue" axisLine={false} tickLine={false} tick={{ fill: '#8a94a7', fontSize: 10 }} tickFormatter={value => `$${value}k`} /><YAxis yAxisId="tenants" orientation="right" hide /><Tooltip formatter={(value, name) => [name === 'revenue' ? `$${value}k` : value, name === 'revenue' ? 'Revenue' : 'Active tenants']} contentStyle={{ border: '1px solid #e6e9f0', borderRadius: 12, boxShadow: '0 10px 24px #24304a18' }} /><Area yAxisId="revenue" type="monotone" dataKey="revenue" stroke="#6558d3" strokeWidth={2.5} fill="url(#revenueFill)" /><Area yAxisId="tenants" type="monotone" dataKey="tenants" stroke="#27a98a" strokeWidth={2} fill="transparent" /></AreaChart></ResponsiveContainer></div></section>
      <section className="sa-card sa-chart-card sa-plan-mix-card"><div className="sa-card-heading"><div><h3>Plan distribution</h3><p>Active tenant subscriptions</p></div><button className="sa-icon-button" type="button" aria-label="More plan distribution options" onClick={() => notify('Plan distribution is sample data.')}>···</button></div><div className="sa-donut-wrap" role="img" aria-label="Sample plan distribution: 18 Enterprise, 41 Growth, 28 Starter, 13 Trial"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={planMix} dataKey="value" nameKey="name" innerRadius="66%" outerRadius="88%" paddingAngle={4} stroke="none">{planMix.map(item => <Cell key={item.name} fill={item.color} />)}</Pie><Tooltip formatter={(value, name) => [`${value}%`, name]} /></PieChart></ResponsiveContainer><div className="sa-donut-total"><strong>417</strong><span>tenants</span></div></div><div className="sa-plan-legend">{planMix.map(item => <div key={item.name}><span><i style={{ backgroundColor: item.color }} />{item.name}</span><strong>{item.value}%</strong></div>)}</div></section></div>
    <div className="sa-grid sa-grid-ops"><section className="sa-card"><div className="sa-card-heading"><div><h3>Recent activity</h3><p>Privileged activity across your platform</p></div><button className="sa-link-button" type="button" onClick={() => choosePage('audit')}>View audit log →</button></div><div className="sa-audit-list sa-overview-audit">{auditEvents.slice(0, 4).map((item, index) => <div className="sa-audit-row" key={`${item.time}-${index}`}><span className={`sa-user-avatar sa-avatar-${item.tone}`}>{item.initials}</span><div className="sa-audit-description"><strong>{item.actor}</strong><span>{item.action}</span><small>{item.target} · {item.type}</small></div><time>{item.time}</time><Badge tone={item.status === 'Success' ? 'green' : 'amber'}>{item.status}</Badge></div>)}</div></section><section className="sa-card sa-health-preview"><div className="sa-card-heading"><div><h3>System health</h3><p>Service availability now</p></div><button className="sa-link-button" type="button" onClick={() => choosePage('health')}>Details →</button></div><div className="sa-health-score"><span className="sa-health-pulse" /><strong>99.98%</strong><span>overall uptime</span></div><div className="sa-service-mini">{services.slice(0, 4).map(service => <div key={service.name}><span className={`sa-service-dot ${service.status === 'Operational' ? 'is-healthy' : 'is-warning'}`} /><span>{service.name}</span><small>{service.latency}</small></div>)}</div></section></div>
    <section className="sa-card sa-table-preview"><div className="sa-card-heading"><div><h3>Organizations to review</h3><p>Accounts that may need your attention.</p></div><button className="sa-link-button" type="button" onClick={() => choosePage('tenants')}>All organizations →</button></div><div className="sa-review-grid">{tenants.filter(tenant => tenant.status === 'Past due' || tenant.status === 'Trial').slice(0, 3).map(tenant => <button className="sa-review-item" key={tenant.id} type="button" onClick={() => { setSelectedTenant(tenant); choosePage('tenants'); }}><span className="sa-org-avatar">{tenant.name.slice(0, 2).toUpperCase()}</span><span><strong>{tenant.name}</strong><small>{tenant.status === 'Past due' ? 'Payment retry needed' : 'Trial ends in 5 days'}</small></span><span aria-hidden="true">→</span></button>)}</div></section>
  </>;

  const renderUsage = () => <>
    <div className="sa-usage-metrics">{[['API requests', '18.42M', '+18.6%'], ['Storage used', '4.8 TB', '+6.2%'], ['Webhook deliveries', '2.1M', '+11.3%'], ['Avg. response time', '86 ms', '−4.1%']].map(([label, value, delta]) => <article className="sa-card sa-usage-metric" key={label}><span>{label}</span><strong>{value}</strong><small>{delta} vs. prior period</small></article>)}</div>
    <section className="sa-card sa-chart-card"><div className="sa-card-heading"><div><h3>Platform usage trends</h3><p>Revenue and active organizations over time</p></div><Badge tone="blue">{period === '7d' ? 'Last 7 days' : period === '90d' ? 'Last 90 days' : period === 'custom' ? `${customStart} — ${customEnd}` : 'Last 30 days'}</Badge></div><div className="sa-revenue-chart sa-usage-chart" role="img" aria-label="Sample usage trends chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={revenueSeries.slice(period === '7d' ? -2 : period === '90d' ? -4 : period === 'custom' ? 0 : -6)} margin={{ top: 12, right: 16, left: -20, bottom: 0 }}><defs><linearGradient id="usageFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#27a98a" stopOpacity={0.2} /><stop offset="100%" stopColor="#27a98a" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="#edf0f5" vertical={false} /><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: '#8a94a7', fontSize: 11 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: '#8a94a7', fontSize: 10 }} /><Tooltip /><Area type="monotone" dataKey="tenants" name="Active tenants" stroke="#27a98a" strokeWidth={2.5} fill="url(#usageFill)" /><Area type="monotone" dataKey="revenue" name="Revenue index" stroke="#6558d3" strokeWidth={2} fill="transparent" /></AreaChart></ResponsiveContainer></div></section>
    <div className="sa-grid sa-grid-analytics"><section className="sa-card"><div className="sa-card-heading"><div><h3>Usage by plan</h3><p>Share of monthly active organizations</p></div></div><div className="sa-usage-breakdown">{planMix.map(plan => <div key={plan.name}><span><i style={{ backgroundColor: plan.color }} />{plan.name}</span><div className="sa-progress"><span style={{ width: `${plan.value}%`, backgroundColor: plan.color }} /></div><strong>{plan.value}%</strong></div>)}</div></section><section className="sa-card"><div className="sa-card-heading"><div><h3>Top organizations by usage</h3><p>API requests this period</p></div></div>{tenants.slice(0, 5).map((tenant, index) => <div className="sa-usage-rank" key={tenant.id}><span>{String(index + 1).padStart(2, '0')}</span><strong>{tenant.name}</strong><div className="sa-progress"><span style={{ width: `${Math.max(28, 92 - index * 13)}%` }} /></div><small>{(3.2 - index * 0.48).toFixed(1)}M</small></div>)}</section></div>
  </>;

  const currentContent = () => {
    if (page === 'overview') return renderOverview();
    if (page === 'tenants') return renderTenants();
    if (page === 'users') return renderUsers();
    if (page === 'billing') return renderInvoices();
    if (page === 'usage') return renderUsage();
    if (page === 'audit') return renderAudit();
    if (page === 'flags') return renderFlags();
    if (page === 'health') return renderHealth();
    return renderSettings();
  };

  return <div className="sa-app">
    <button className={`sa-mobile-backdrop${mobileNavOpen ? ' is-visible' : ''}`} type="button" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />
    <aside className={`sa-sidebar${mobileNavOpen ? ' is-open' : ''}`} aria-label="Platform navigation">
      <div className="sa-brand"><span className="sa-brand-mark"><i /><i /><i /></span><span><strong>orbit</strong><small>PLATFORM ADMIN</small></span></div>
      <div className="sa-workspace"><span className="sa-workspace-avatar">O</span><span><strong>Orbit Workspace</strong><small>Enterprise plan</small></span><span className="sa-workspace-chevron">⌄</span></div>
      {['Workspace', 'Insights', 'Platform'].map(group => <nav className="sa-nav-group" key={group} aria-label={group}><span className="sa-nav-caption">{group}</span>{navigation.filter(item => item.group === group).map(item => <button className={`sa-nav-link${page === item.id ? ' is-active' : ''}`} key={item.id} type="button" aria-current={page === item.id ? 'page' : undefined} onClick={() => choosePage(item.id)}><span className="sa-nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span>{item.id === 'tenants' && <span className="sa-nav-count">417</span>}</button>)}</nav>)}
      <div className="sa-sidebar-bottom"><div className="sa-help-card"><span className="sa-help-icon">?</span><strong>Need a hand?</strong><small>Visit the admin help center</small><button type="button" onClick={() => notify('Help center link is a demo placeholder.')}>Get support <span aria-hidden="true">↗</span></button></div><button className="sa-sidebar-profile" type="button" onClick={() => setOpenPopover(openPopover === 'profile' ? null : 'profile')}><span className="sa-profile-avatar">SA</span><span><strong>Super Admin</strong><small>Platform owner</small></span><span className="sa-profile-more">···</span></button></div>
    </aside>
    <div className="sa-main">
      <header className="sa-topbar"><button className="sa-mobile-menu" type="button" aria-label="Open navigation" aria-expanded={mobileNavOpen} onClick={() => setMobileNavOpen(true)}>☰</button><label className="sa-global-search"><span aria-hidden="true">⌕</span><input aria-label="Global search" placeholder="Search anything…" value={globalSearch} onChange={event => setGlobalSearch(event.target.value)} /><button type="button" onClick={() => setCommandOpen(true)} aria-label="Open command menu"><kbd>⌘ K</kbd></button></label><div className="sa-topbar-actions"><label className="sa-scope-select"><span className="sa-env-dot" /><span className="sa-sr-only">Environment and tenant</span><select aria-label="Environment and tenant" value={scope} onChange={event => { setScope(event.target.value); notify(`Switched preview scope to ${event.target.selectedOptions[0].text}.`); }}><option value="production">Production · All tenants</option><option value="staging">Staging · All tenants</option><option value="northstar">Production · Northstar Health</option><option value="meridian">Production · Meridian Labs</option></select></label><label className="sa-date-select"><span className="sa-sr-only">Date range</span><select aria-label="Date range" value={period} onChange={event => setPeriod(event.target.value)}><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="90d">Last 90 days</option><option value="custom">Custom range</option></select></label><div className="sa-popover-wrap"><button className="sa-top-icon" type="button" aria-label="Notifications" aria-expanded={openPopover === 'notifications'} onClick={() => setOpenPopover(openPopover === 'notifications' ? null : 'notifications')}>♧<i /></button>{openPopover === 'notifications' && <div className="sa-popover sa-notification-popover"><div className="sa-popover-title"><strong>Notifications</strong><Badge tone="violet">3 new</Badge></div>{[['Failed payment', 'Acme Financial · 42 min ago'], ['Queue latency', 'Jobs service · 1 hr ago'], ['Trial ending soon', 'Atlas Education · 2 days']].map(([title, detail]) => <button className="sa-notification-item" type="button" key={title} onClick={() => { setOpenPopover(null); choosePage(title === 'Failed payment' ? 'billing' : title === 'Queue latency' ? 'health' : 'tenants'); }}><span className="sa-notification-dot" /><span><strong>{title}</strong><small>{detail}</small></span></button>)}</div>}</div><div className="sa-popover-wrap"><button className="sa-top-profile" type="button" aria-label="Super Admin profile menu" aria-expanded={openPopover === 'profile'} onClick={() => setOpenPopover(openPopover === 'profile' ? null : 'profile')}><span className="sa-profile-avatar">SA</span><span className="sa-top-profile-copy"><strong>Super Admin</strong><small>Platform owner</small></span><span aria-hidden="true">⌄</span></button>{openPopover === 'profile' && <div className="sa-popover sa-profile-popover"><div className="sa-profile-menu-head"><strong>Super Administrator</strong><small>Authenticated account</small></div><button type="button" onClick={() => { choosePage('settings'); setOpenPopover(null); }}>Platform settings</button><button type="button" onClick={() => { setOpenPopover(null); window.dispatchEvent(new CustomEvent('ccrc:platform-exit')); }}>Return to CCRC administration</button><button type="button" onClick={() => { setOpenPopover(null); document.getElementById('logout-button')?.click(); }}>Sign out</button></div>}</div></div></header>
      {period === 'custom' && <div className="sa-custom-range"><label>From <input aria-label="Custom range start" type="date" value={customStart} onChange={event => setCustomStart(event.target.value)} /></label><label>To <input aria-label="Custom range end" type="date" value={customEnd} onChange={event => setCustomEnd(event.target.value)} /></label></div>}
      <section className="sa-content" aria-label="Platform console content"><div className="sa-page-heading"><div><div className="sa-breadcrumb"><span>Platform</span><span>/</span><strong>{pageInfo.label}</strong></div><h1>{pageInfo.label}</h1><p>{page === 'overview' ? 'A clear view of your platform, organizations, and operational health.' : `Monitor and manage ${pageInfo.label.toLowerCase()} across the Orbit platform.`}<span className="sa-demo-label"><i /> Sample data</span></p></div><div className="sa-page-heading-actions"><div className="sa-state-control"><button className="sa-button sa-button-outline" type="button" aria-expanded={openPopover === 'states'} onClick={() => setOpenPopover(openPopover === 'states' ? null : 'states')}>◉ Preview states <span aria-hidden="true">⌄</span></button>{openPopover === 'states' && <div className="sa-popover sa-state-popover"><strong>Dashboard state</strong>{(['ready', 'loading', 'error', 'empty'] as const).map(mode => <button type="button" key={mode} aria-pressed={previewMode === mode} onClick={() => { setPreviewMode(mode); setOpenPopover(null); }}>{mode === 'ready' ? '● Populated preview' : mode === 'loading' ? '◌ Loading skeleton' : mode === 'error' ? '⚠ Error banner' : '○ Empty-state preview'}</button>)}</div>}</div><button className="sa-button sa-button-primary" type="button" onClick={() => page === 'users' ? setInviteOpen(true) : notify(`${pageInfo.label} action is a demo preview.`)}>＋ {page === 'users' ? 'Invite user' : page === 'tenants' ? 'Add organization' : 'Create report'}</button></div></div>
        {previewMode === 'loading' ? <div className="sa-skeleton-content" aria-label="Loading sample dashboard" aria-busy="true"><div className="sa-skeleton-grid">{Array.from({ length: 6 }, (_, index) => <div className="sa-skeleton sa-skeleton-kpi" key={index} />)}</div><div className="sa-skeleton sa-skeleton-chart" /><div className="sa-skeleton sa-skeleton-table" /></div> : previewMode === 'error' ? <div className="sa-error-state" role="alert"><span className="sa-error-mark">!</span><div><strong>We couldn’t refresh this preview</strong><p>The sample data is temporarily unavailable. Your workspace is unchanged.</p></div><button className="sa-button sa-button-primary" type="button" onClick={() => setPreviewMode('ready')}>Retry preview</button></div> : previewMode === 'empty' ? <EmptyState title={`No ${pageInfo.label.toLowerCase()} to display`} body="This is an empty-state preview. The populated sample data is still available." action={page === 'users' ? 'Invite a user' : page === 'tenants' ? 'Create organization' : 'Restore sample data'} onAction={() => { if (page === 'users') setInviteOpen(true); else if (page === 'tenants') notify('Organization creation is a demo action.'); else setPreviewMode('ready'); }} /> : <div className="sa-page-content">{currentContent()}</div>}
        <footer className="sa-footer"><span>Orbit Platform Console <span className="sa-footer-separator">·</span> Sample data for design preview</span><span>System status <i className="sa-footer-dot" /> All services operational</span></footer>
      </section>
    </div>
    {selectedTenant && <div className="sa-drawer-scrim" role="presentation" onClick={() => setSelectedTenant(null)}><aside className="sa-drawer" role="dialog" aria-modal="true" aria-labelledby="sa-tenant-drawer-title" onClick={event => event.stopPropagation()}><div className="sa-drawer-header"><span className="sa-org-avatar sa-org-avatar-large">{selectedTenant.name.split(' ').map(part => part[0]).slice(0, 2).join('')}</span><button className="sa-icon-button" type="button" aria-label="Close tenant details" onClick={() => setSelectedTenant(null)}>×</button></div><Badge tone={selectedTenant.status === 'Active' ? 'green' : selectedTenant.status === 'Trial' ? 'blue' : selectedTenant.status === 'Past due' ? 'amber' : 'red'}><i />{selectedTenant.status}</Badge><h2 id="sa-tenant-drawer-title">{selectedTenant.name}</h2><p className="sa-drawer-domain">{selectedTenant.domain} · {selectedTenant.id}</p><div className="sa-drawer-stats"><div><span>Monthly revenue</span><strong>{currency(selectedTenant.mrr)}</strong></div><div><span>Members</span><strong>{selectedTenant.users}</strong></div></div><div className="sa-drawer-details"><h3>Organization details</h3><div><span>Subscription plan</span><strong>{selectedTenant.plan}</strong></div><div><span>Organization owner</span><strong>{selectedTenant.owner}</strong></div><div><span>Primary region</span><strong>{selectedTenant.region}</strong></div><div><span>Customer since</span><strong>{new Date(selectedTenant.joined).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}</strong></div></div><div className="sa-drawer-actions"><button className="sa-button sa-button-primary" type="button" onClick={() => notify(`Organization details for ${selectedTenant.name} are sample data.`)}>Open organization</button><button className="sa-button sa-button-outline" type="button" onClick={() => notify(`Impersonation for ${selectedTenant.name} is disabled in this demo.`)}>Impersonate</button><button className="sa-button sa-button-danger" type="button" onClick={() => updateTenantStatus(selectedTenant)}>{selectedTenant.status === 'Suspended' ? 'Reactivate organization' : 'Suspend organization'}</button></div></aside></div>}
    {inviteOpen && <div className="sa-modal-scrim" role="presentation" onClick={() => setInviteOpen(false)}><section className="sa-modal" role="dialog" aria-modal="true" aria-labelledby="sa-invite-title" onClick={event => event.stopPropagation()}><div className="sa-modal-heading"><div><span className="sa-modal-icon">＋</span><h2 id="sa-invite-title">Invite a platform user</h2><p>Give a teammate access to an organization.</p></div><button className="sa-icon-button" aria-label="Close invitation" type="button" onClick={() => setInviteOpen(false)}>×</button></div><form onSubmit={inviteUser}><label>Full name<input name="name" required maxLength={100} placeholder="e.g. Jordan Lee" /></label><label>Work email<input name="email" type="email" required maxLength={254} placeholder="jordan@company.com" /></label><label>Organization<select name="tenant">{tenants.map(tenant => <option key={tenant.id}>{tenant.name}</option>)}</select></label><label>Role<select name="role"><option>Org Admin</option><option>Billing</option><option>Support</option><option>Viewer</option></select></label><div className="sa-modal-notice">This invite is a local demo and will not send an email.</div><div className="sa-modal-actions"><button className="sa-button sa-button-outline" type="button" onClick={() => setInviteOpen(false)}>Cancel</button><button className="sa-button sa-button-primary" type="submit">Create invite preview</button></div></form></section></div>}
    {commandOpen && <div className="sa-modal-scrim sa-command-scrim" role="presentation" onClick={() => setCommandOpen(false)}><section className="sa-command-modal" role="dialog" aria-modal="true" aria-label="Quick navigation" onClick={event => event.stopPropagation()}><label className="sa-command-search"><span>⌕</span><input autoFocus aria-label="Search platform sections" placeholder="Search pages and actions…" value={globalSearch} onChange={event => { setGlobalSearch(event.target.value); setCommandIndex(0); }} /><kbd>ESC</kbd></label><div className="sa-command-items">{commandItems.map((item, index) => <button className={index === commandIndex ? 'is-active' : ''} type="button" key={item.id} aria-current={index === commandIndex ? 'true' : undefined} onMouseEnter={() => setCommandIndex(index)} onClick={() => { choosePage(item.id); setCommandOpen(false); }}><span className="sa-nav-icon">{item.icon}</span><span>{item.label}</span><small>{item.group}</small><kbd>↵</kbd></button>)}</div><div className="sa-command-footer">Navigate <kbd>↑</kbd><kbd>↓</kbd> <span>Open</span><kbd>↵</kbd><span>Close</span><kbd>esc</kbd></div></section></div>}
    {toast && <div className="sa-toast" role="status"><span>✓</span>{toast}</div>}
  </div>;
}

function EmptyState({ title, body, action, onAction }: { title: string; body: string; action: string; onAction: () => void }) {
  return <div className="sa-empty-state"><span className="sa-empty-icon">◫</span><strong>{title}</strong><p>{body}</p><button className="sa-button sa-button-outline" type="button" onClick={onAction}>{action}</button></div>;
}

export { CcrcWebsiteDashboard as PlatformDashboard } from './ccrc-website-dashboard';

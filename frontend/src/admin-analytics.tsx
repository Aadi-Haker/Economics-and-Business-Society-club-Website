import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { DashboardErrorBoundary } from './dashboard-error-boundary';
import { PlatformDashboard } from './super-admin-dashboard';
import { apiUrl } from './api-url';

type Overview = {
  monthly_activity: { month: string; applications: number; registrations: number }[];
  recent_activity: { action: string; entity_type: string; created_at: string; actor: string }[];
};

function Analytics() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    async function refresh(event?: Event) {
      setError('');
      try {
        const detail = (event as CustomEvent<Overview> | undefined)?.detail;
        if (detail) { if (active) setData(detail); return; }
        const response = await fetch(apiUrl('/api/v1/admin/dashboard'), { credentials: 'include' });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.detail || 'Dashboard information could not be loaded.');
        if (active) setData(payload.data as Overview);
      } catch (cause) { if (active) setError(cause instanceof Error ? cause.message : 'Dashboard information could not be loaded.'); }
    }
    const onUpdated = (event: Event) => { void refresh(event); };
    window.addEventListener('ccrc:admin-dashboard-updated', onUpdated);
    void refresh();
    return () => { active = false; window.removeEventListener('ccrc:admin-dashboard-updated', onUpdated); };
  }, [attempt]);

  if (error) return <div className="analytics-error" role="alert"><p>{error}</p><button type="button" onClick={() => setAttempt(current => current + 1)}>Retry activity</button></div>;
  if (!data) return <div className="analytics-loading" role="status" aria-busy="true"><span />Loading administrative activity…</div>;
  return <div style={{ display: 'grid', gridTemplateColumns: 'minmax(280px, 1.5fr) minmax(220px, 1fr)', gap: '1.5rem', alignItems: 'start' }}>
    <div role="img" aria-label="Bar chart of monthly membership applications and event registrations for the last six months" style={{ width: '100%', height: 280 }}>
      <ResponsiveContainer width="100%" height="100%"><BarChart data={data.monthly_activity} margin={{ top: 10, right: 12, left: -18, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="month" tick={{ fontSize: 12 }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
        <Tooltip />
        <Legend />
        <Bar dataKey="applications" name="Applications" fill="#17336d" radius={[4, 4, 0, 0]} />
        <Bar dataKey="registrations" name="Event registrations" fill="#d6a43b" radius={[4, 4, 0, 0]} />
      </BarChart></ResponsiveContainer>
    </div>
    <div><h3 style={{ marginTop: 0 }}>Recent administrative activity</h3>{data.recent_activity.length ? <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>{data.recent_activity.map((item, index) => <li key={`${item.created_at}-${index}`} style={{ padding: '10px 0', borderBottom: '1px solid #e2e8f0', fontSize: 13 }}><strong>{item.action.replaceAll('_', ' ')}</strong><br /><span>{item.actor} · {item.entity_type}</span><br /><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></li>)}</ul> : <p>No administrative activity has been recorded yet.</p>}</div>
  </div>;
}

const root = document.getElementById('admin-analytics');
if (root) createRoot(root).render(<DashboardErrorBoundary label="Activity overview"><Analytics /></DashboardErrorBoundary>);

const platformRoot = document.getElementById('platform-dashboard-root');
if (platformRoot) {
  const returnToAdministration = () => window.dispatchEvent(new Event('ccrc:platform-exit'));
  createRoot(platformRoot).render(
    <DashboardErrorBoundary label="Platform dashboard" onReturn={returnToAdministration}>
      <PlatformDashboard />
    </DashboardErrorBoundary>
  );
}

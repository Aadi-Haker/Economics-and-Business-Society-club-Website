import { useEffect, useMemo, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import technologies from './data/technologies.json';

type Technology = (typeof technologies)[number];

export default function TechnologyPage() {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All categories');
  const [selected, setSelected] = useState<Technology | null>(null);
  const categories = [...new Set(technologies.map((technology) => technology.category))];
  const items = useMemo(() => technologies.filter((technology) =>
    (category === 'All categories' || technology.category === category)
    && `${technology.name} ${technology.description} ${technology.useCase}`.toLowerCase().includes(search.toLowerCase())), [category, search]);
  const chartData = categories.map((name) => ({
    name: name.replace(' Technologies', '').replace(' Programming Languages', '').replace(' & Query Languages', ''),
    count: technologies.filter((item) => item.category === name).length,
  }));

  useEffect(() => {
    function close(event: KeyboardEvent) { if (event.key === 'Escape') setSelected(null); }
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, []);

  return <div className="page-wrap"><div className="container">
    <div className="section-title"><span className="eyebrow">Learn and explore</span><h1>Technology Stack &amp; Engineering Hub</h1><p>An educational directory of tools and languages across modern software engineering. These entries are for learning; they do not claim every technology is integrated into this website.</p></div>
    <div className="technology-overview"><div><span className="eyebrow">Directory overview</span><strong>{technologies.length}</strong><p>technologies across {categories.length} categories</p></div><div className="chart-wrap" aria-label="Technology directory category counts"><ResponsiveContainer width="100%" height={190}><BarChart data={chartData} margin={{ top: 6, right: 12, left: -24, bottom: 8 }}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-18} textAnchor="end" height={50} /><YAxis allowDecimals={false} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="count" fill="#c58d26" radius={[5, 5, 0, 0]} /></BarChart></ResponsiveContainer></div></div>
    <div className="search-filters"><label className="sr-only" htmlFor="technology-search">Search technologies</label><input id="technology-search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search technologies, use cases, and descriptions" /><label className="sr-only" htmlFor="technology-category">Filter category</label><select id="technology-category" value={category} onChange={(event) => setCategory(event.target.value)}><option>All categories</option>{categories.map((name) => <option key={name}>{name}</option>)}</select></div>
    <div className="filter-row" aria-label="Technology category counters">{categories.map((name) => <button type="button" className={category === name ? 'filter-chip active' : 'filter-chip'} key={name} onClick={() => setCategory(category === name ? 'All categories' : name)}>{name} <span>{technologies.filter((item) => item.category === name).length}</span></button>)}</div>
    {items.length ? <div className="technology-grid">{items.map((item, index) => <button className="technology-card" key={`${item.category}-${item.name}-${index}`} type="button" onClick={() => setSelected(item)}><span className="card-kicker">{item.category}</span><h2>{item.name}</h2><p>{item.description}</p><span className="tech-footer">{item.difficulty}<span>Details →</span></span></button>)}</div> : <p className="empty-state">No technologies match your search.</p>}
  </div>{selected && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null); }}><section className="technology-modal" role="dialog" aria-modal="true" aria-labelledby="technology-title"><button className="modal-close" type="button" onClick={() => setSelected(null)} aria-label="Close details">×</button><span className="eyebrow">{selected.category}</span><h2 id="technology-title">{selected.name}</h2><p>{selected.description}</p><h3>Common use cases</h3><p>{selected.useCase}</p><h3>Related technologies</h3><p>{selected.related}</p><p><strong>Difficulty:</strong> {selected.difficulty}</p><a className="text-link" href={selected.docs} target="_blank" rel="noreferrer">Official documentation ↗</a></section></div>}</div>;
}

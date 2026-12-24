import { createContext, lazy, Suspense, useContext, useEffect, useMemo, useRef, useState, type ChangeEventHandler, type FormEvent, type ReactNode } from 'react';
import { Link, NavLink, Route, Routes, useLocation, useParams } from 'react-router-dom';
import groupPhoto from '../../assets/group.jpeg';
import { apiUrl } from './api-url';
import './member.css';

const TechnologyPage = lazy(() => import('./TechnologyPage'));

type PageResult<T> = { data: T; pagination?: { offset: number; limit: number; total: number; total_label?: string } };
type Member = { slug: string; full_name: string; position: string; biography?: string; academic_program?: string; semester?: string; photo_url?: string; social_links?: Record<string, string> };
type MemberYears = { years: number[]; active_year: number };
type EventItem = { slug: string; title: string; description: string; starts_at: string; ends_at?: string | null; event_category?: string; time_label?: string | null; location: string; image_url?: string | null; registration_open: boolean; remaining_capacity?: number | null; category: 'upcoming' | 'ongoing' | 'past' };
type GalleryItem = { slug: string; type: string; title: string; description?: string | null; media_url: string; thumbnail_url?: string | null; category?: string | null };
type Announcement = { slug: string; title: string; summary?: string; body: string; category: string; cover_image_url?: string; is_featured: boolean; published_at?: string };
type PublicSiteContent = { slug: string; section: string; content_type: 'section' | 'article' | 'notice' | 'card' | 'hero'; title: string; body: string; image_url?: string | null; sort_order: number };
type HomepageCard = { title: string; body: string; image_url?: string | null; image_alt?: string; metric?: 'members' | 'events' | 'gallery' | 'manual' | null };
type HomepageSection = {
  key: 'hero' | 'intro' | 'values' | 'stats' | 'events' | 'news' | 'patron' | 'members' | 'gallery' | 'join' | 'contact';
  visible: boolean; order: number; layout: 'standard' | 'centered' | 'split'; eyebrow: string; title: string; body: string; image_url?: string | null; image_alt: string;
  primary_cta_label: string; primary_cta_url?: string | null; secondary_cta_label: string; secondary_cta_url?: string | null; cards: HomepageCard[];
};
type PublicSiteSettings = {
  site_name: string;
  site_tagline: string;
  primary_color: string;
  accent_color: string;
  navigation_items: { label: string; url: string; visible: boolean }[];
  contact_email: string | null;
  contact_phone: string | null;
  contact_address: string | null;
  logo_url?: string | null;
  footer_description?: string;
  footer_copyright?: string;
  footer_navigation_heading?: string;
  footer_contact_heading?: string;
  footer_credit_text?: string;
  footer_credit_url?: string | null;
  footer_links?: { label: string; url: string; visible: boolean }[];
  facebook_url?: string | null;
  instagram_url?: string | null;
  college_url?: string | null;
  college_logo_url?: string | null;
  home_page?: { sections: HomepageSection[] };
  home_page_configured?: boolean;
  preview_mode?: boolean;
};

const defaultPublicSiteSettings: PublicSiteSettings = {
  site_name: 'Economics And Business Society',
  site_tagline: 'Learn practical skills, share ideas and build confidence alongside your peers. Join a friendly community of students learning, debating and growing together.',
  primary_color: '#10234e',
  accent_color: '#d5a53e',
  navigation_items: [
    { label: 'Home', url: '/', visible: true },
    { label: 'About', url: '/about', visible: true },
    { label: 'Events', url: '/events', visible: true },
    { label: 'Members', url: '/committee', visible: true },
    { label: 'Gallery', url: '/gallery', visible: true },
    { label: 'Contact', url: '/contact', visible: true },
    { label: 'Join Us', url: '/join', visible: true },
  ],
  contact_email: 'ccrcebs25@gmail.com',
  contact_phone: '+977 984-9319082',
  contact_address: 'CCRC, Balkumari, Lalitpur, Nepal',
  logo_url: '/assets/logo.jpeg',
  footer_description: 'Official website of CCRC Economics And Business Society club. Learn practical skills, share ideas and build confidence alongside your peers.',
  footer_copyright: '© {year} Economics And Business Society. All rights reserved.',
  footer_navigation_heading: 'Navigation',
  footer_contact_heading: 'Get in touch',
  footer_credit_text: 'Designed and developed by Aaditya Kumar Pandey',
  footer_credit_url: 'https://www.instagram.com/aadi_32121/',
  footer_links: [
    { label: 'Home', url: '/', visible: true }, { label: 'Events', url: '/events', visible: true },
    { label: 'Our Team', url: '/committee', visible: true }, { label: 'Join Club', url: '/join', visible: true },
  ],
  facebook_url: 'https://www.facebook.com/share/195ZUF37Gx/',
  instagram_url: 'https://www.instagram.com/ccrc_ebs/',
  college_url: 'https://ccrc.edu.np/',
  college_logo_url: '/assets/CCRCLogo.webp',
  home_page_configured: false,
};
const PublicSiteSettingsContext = createContext(defaultPublicSiteSettings);
const PublicSiteContentContext = createContext<PublicSiteContent[]>([]);

const pageTitles: Record<string, string> = {
  '/': 'Home', '/about': 'About the Society', '/committee': 'Executive Committee', '/events': 'Events', '/member': 'Member account',
  '/gallery': 'Gallery', '/news': 'News and Announcements', '/contact': 'Contact', '/join': 'Membership', '/technology': 'Technology Stack & Engineering Hub',
};
const pageDescriptions: Record<string, string> = {
  '/': 'The CCRC Economics and Business Society brings students together to explore economics, entrepreneurship, financial literacy, and practical learning.',
  '/about': 'Learn about the CCRC Economics and Business Society, our mission, vision, values, and student-led work.',
  '/committee': 'Meet the student leaders and faculty advisors of the CCRC Economics and Business Society.',
  '/member': 'Sign in with a Member User ID or update your own member profile.',
  '/events': 'Explore upcoming workshops, conversations, and community initiatives from CCRC EBS.',
  '/gallery': 'See photographs and approved videos from the activities and events of CCRC EBS.',
  '/news': 'Read announcements, stories, and updates from the CCRC Economics and Business Society.',
  '/contact': 'Contact the CCRC Economics and Business Society with questions, ideas, or partnership enquiries.',
  '/join': 'Apply to join the CCRC Economics and Business Society and track your membership application.',
  '/technology': 'Explore a 50-entry educational directory of languages and tools used across software engineering.',
};

async function api<T>(path: string, init?: RequestInit): Promise<PageResult<T>> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: { ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    credentials: 'include',
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = result.detail;
    const validation = Array.isArray(detail) ? detail[0] : null;
    const error = new Error(typeof detail === 'string' ? detail : detail?.message || validation?.msg?.replace(/^Value error,\s*/, '') || `Request failed (${response.status})`) as Error & { field?: string };
    error.field = detail?.field || validation?.loc?.at(-1);
    throw error;
  }
  return result as PageResult<T>;
}

function PublicSiteSettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState(defaultPublicSiteSettings);
  useEffect(() => {
    document.documentElement.style.setProperty('--navy', settings.primary_color);
    document.documentElement.style.setProperty('--gold', settings.accent_color);
  }, [settings.primary_color, settings.accent_color]);
  useEffect(() => {
    let active = true;
    const preview = new URLSearchParams(window.location.search).get('preview') === 'homepage';
    const settingsPath = preview ? '/api/v1/admin/public-homepage/preview' : '/api/v1/site-settings';
    api<PublicSiteSettings>(settingsPath)
      .then((result) => { if (active) setSettings({ ...defaultPublicSiteSettings, ...result.data }); })
      .catch(() => {
        if (active && preview) api<PublicSiteSettings>('/api/v1/site-settings')
          .then((result) => { if (active) setSettings({ ...defaultPublicSiteSettings, ...result.data, preview_mode: false }); })
          .catch(() => undefined);
      })
    return () => { active = false; };
  }, []);
  return <PublicSiteSettingsContext.Provider value={settings}>{children}</PublicSiteSettingsContext.Provider>;
}

function safeMediaUrl(value?: string | null): string | undefined {
  if (!value) return undefined;
  if (/[\s\\\u0000-\u001f]/.test(value)) return undefined;
  if (value.startsWith('/') && !value.startsWith('//')) return apiUrl(value);
  try { const url = new URL(value); return url.protocol === 'https:' && !url.username && !url.password ? url.href : undefined; }
  catch { return undefined; }
}

function safeNavigationUrl(value: unknown): { href: string; internal: boolean } | undefined {
  if (typeof value !== 'string') return undefined;
  if (/[\s\\\u0000-\u001f]/.test(value)) return undefined;
  if (/^#[A-Za-z][A-Za-z0-9_-]{0,80}$/.test(value)) return { href: value, internal: true };
  if (value.startsWith('/') && !value.startsWith('//') && !value.includes('\\')) return { href: value, internal: true };
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && !url.username && !url.password) return { href: url.href, internal: false };
  } catch { return undefined; }
  return undefined;
}

function HomepageAction({ label, url, className }: { label: string; url?: string | null; className: string }) {
  if (!label || !url) return null;
  const target = safeNavigationUrl(url);
  if (!target) return null;
  if (!target.internal) return <a className={className} href={target.href} target="_blank" rel="noopener noreferrer">{label}</a>;
  if (target.href.startsWith('#')) return <a className={className} href={target.href}>{label}</a>;
  return <Link className={className} to={target.href}>{label}</Link>;
}

function useRemote<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [totalLabel, setTotalLabel] = useState<string | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    setData(null); setTotal(null); setTotalLabel(null); setError('');
    if (!path) return () => { active = false; };
    api<T>(path).then((result) => { if (active) { setData(result.data); setTotal(result.pagination?.total ?? null); setTotalLabel(result.pagination?.total_label ?? null); } })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load this information.'); });
    return () => { active = false; };
  }, [path]);
  return { data, error, total, totalLabel };
}

function useRemoteList<T>(path: string, pageSize = 100) {
  const [data, setData] = useState<T[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const nextOffset = useRef(0);
  useEffect(() => {
    let active = true;
    nextOffset.current = 0;
    setData(null);
    setTotal(0);
    setError('');
    if (!path) return () => { active = false; };
    setLoading(true);
    api<T[]>(`${path}${path.includes('?') ? '&' : '?'}offset=0&limit=${pageSize}`)
      .then((result) => {
        if (!active) return;
        const items = Array.isArray(result.data) ? result.data : [];
        setData(items);
        setTotal(result.pagination?.total ?? items.length);
        nextOffset.current = items.length;
      })
      .catch((cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : 'Could not load this information.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [path, pageSize]);

  async function loadMore() {
    if (!path || loading || nextOffset.current >= total) return;
    const offset = nextOffset.current;
    setLoading(true);
    try {
      const result = await api<T[]>(`${path}${path.includes('?') ? '&' : '?'}offset=${offset}&limit=${pageSize}`);
      const items = Array.isArray(result.data) ? result.data : [];
      setData((current) => [...(current || []), ...items]);
      nextOffset.current = offset + items.length;
      setTotal(result.pagination?.total ?? offset + items.length);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not load more information.');
    } finally {
      setLoading(false);
    }
  }

  return { data, total, error, loading, hasMore: (data?.length || 0) < total, loadMore };
}

function contentSectionForPath(pathname: string): string | null {
  if (pathname === '/') return 'home';
  if (pathname === '/committee' || pathname === '/member') return 'members';
  if (pathname.startsWith('/events')) return 'events';
  if (pathname.startsWith('/news')) return 'news';
  const pageSections: Record<string, string> = {
    '/about': 'about', '/gallery': 'gallery', '/contact': 'contact', '/join': 'join', '/technology': 'technology',
  };
  return pageSections[pathname] || null;
}

function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  const settings = useContext(PublicSiteSettingsContext);
  const logo = safeMediaUrl(settings.logo_url) || '/assets/logo.jpeg';
  return <header className="site-header">
    <div className="nav-wrap">
      <Link className="brand" to="/" aria-label={`${settings.site_name} home`} onClick={() => setMenuOpen(false)}>
        <img src={logo} alt="" /><span><strong>{settings.site_name}</strong><small title={settings.site_tagline}>{settings.site_tagline}</small></span>
      </Link>
      <button className="menu-toggle" type="button" aria-expanded={menuOpen} aria-controls="main-nav" onClick={() => setMenuOpen((open) => !open)}>{menuOpen ? 'Close' : 'Menu'}</button>
      <nav id="main-nav" aria-label="Main navigation" className={menuOpen ? 'main-nav open' : 'main-nav'}>
        {(Array.isArray(settings.navigation_items) ? settings.navigation_items : []).filter(item => item && item.visible && typeof item.label === 'string').map((item, index) => {
          const target = safeNavigationUrl(item.url);
          if (!target) return null;
          const className = target.internal && target.href === '/join' ? 'nav-join' : undefined;
          return target.internal
            ? <NavLink key={`${target.href}-${index}`} className={className} to={target.href} onClick={() => setMenuOpen(false)}>{item.label}</NavLink>
            : <a key={`${target.href}-${index}`} className={className} href={target.href} target="_blank" rel="noopener noreferrer" onClick={() => setMenuOpen(false)}>{item.label}</a>;
        })}
      </nav>
    </div>
  </header>;
}

function Footer() {
  const settings = useContext(PublicSiteSettingsContext);
  const logo = safeMediaUrl(settings.logo_url) || '/assets/logo.jpeg';
  const footerLinks = Array.isArray(settings.footer_links) ? settings.footer_links : defaultPublicSiteSettings.footer_links || [];
  const copyright = (settings.footer_copyright || defaultPublicSiteSettings.footer_copyright || '')
    .replaceAll('{year}', String(new Date().getFullYear()));
  const creditTarget = safeNavigationUrl(settings.footer_credit_url);
  const collegeLogo = safeMediaUrl(settings.college_logo_url);
  return <footer className="site-footer"><div className="container footer-grid">
    <div className="footer-brand"><img src={logo} alt={`${settings.site_name} logo`} /><div><strong>{settings.site_name}</strong><p>{settings.site_tagline}</p></div></div>
    <p>{settings.footer_description || defaultPublicSiteSettings.footer_description}</p>
    <div className="footer-links"><strong>{settings.footer_navigation_heading || 'Navigation'}</strong>{footerLinks.filter(item => item && item.visible && typeof item.label === 'string').map((item, index) => {
      const target = safeNavigationUrl(item.url);
      if (!target) return null;
      return target.internal
        ? <Link key={`${target.href}-${index}`} to={target.href}>{item.label}</Link>
        : <a key={`${target.href}-${index}`} href={target.href} target="_blank" rel="noopener noreferrer">{item.label}</a>;
    })}</div>
    <div className="footer-links footer-social-links"><strong>{settings.footer_contact_heading || 'Get in touch'}</strong>
      {settings.facebook_url && safeNavigationUrl(settings.facebook_url) && <a href={settings.facebook_url} target="_blank" rel="noopener noreferrer">Facebook</a>}
      {settings.instagram_url && safeNavigationUrl(settings.instagram_url) && <a href={settings.instagram_url} target="_blank" rel="noopener noreferrer">Instagram</a>}
      {settings.college_url && safeNavigationUrl(settings.college_url) && <a href={settings.college_url} target="_blank" rel="noopener noreferrer">CCRC website</a>}
    </div>
    {collegeLogo && settings.college_url && safeNavigationUrl(settings.college_url) && <a className="footer-college-logo" href={settings.college_url} target="_blank" rel="noopener noreferrer"><img src={collegeLogo} alt={`${settings.site_name} college logo`} loading="lazy" /></a>}
    <small className="copyright">{copyright}{settings.footer_credit_text && <> · {creditTarget ? creditTarget.internal ? <Link to={creditTarget.href}>{settings.footer_credit_text}</Link> : <a href={creditTarget.href} target="_blank" rel="noopener noreferrer">{settings.footer_credit_text}</a> : settings.footer_credit_text}</>}</small>
  </div></footer>;
}

function Shell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const settings = useContext(PublicSiteSettingsContext);
  const contentSection = contentSectionForPath(location.pathname);
  const pageContent = useRemote<PublicSiteContent[]>(contentSection
    ? `/api/v1/site-content?section=${encodeURIComponent(contentSection)}&offset=0&limit=100`
    : '');
  useEffect(() => {
    const title = pageTitles[location.pathname] || 'Society';
    document.title = `${title} | ${settings.site_name}`;
    const description = pageDescriptions[location.pathname] || 'News and information from the CCRC Economics and Business Society.';
    let descriptionTag = document.querySelector<HTMLMetaElement>('meta[name="description"]');
    if (!descriptionTag) { descriptionTag = document.createElement('meta'); descriptionTag.name = 'description'; document.head.append(descriptionTag); }
    descriptionTag.content = description;
    let ogTitle = document.querySelector<HTMLMetaElement>('meta[property="og:title"]');
    if (!ogTitle) { ogTitle = document.createElement('meta'); ogTitle.setAttribute('property', 'og:title'); document.head.append(ogTitle); }
    ogTitle.content = document.title;
    let ogDescription = document.querySelector<HTMLMetaElement>('meta[property="og:description"]');
    if (!ogDescription) { ogDescription = document.createElement('meta'); ogDescription.setAttribute('property', 'og:description'); document.head.append(ogDescription); }
    ogDescription.content = description;
    let canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!canonical) { canonical = document.createElement('link'); canonical.rel = 'canonical'; document.head.append(canonical); }
    canonical.href = `${window.location.origin}${location.pathname}`;
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [location.pathname, settings.site_name]);
  const content = pageContent.data || [];
  return <><a href="#main-content" className="skip-link">Skip to content</a>{settings.preview_mode && <aside className="preview-notice" role="status">Draft preview — only signed-in website managers can view this unpublished version.</aside>}<SiteHeader /><main id="main-content"><PublicSiteContentContext.Provider value={content}>{children}<ManagedPageContent items={content} /></PublicSiteContentContext.Provider></main><Footer /></>;
}

function SectionTitle({ eyebrow, title, children }: { eyebrow: string; title: string; children?: ReactNode }) {
  return <div className="section-title"><span className="eyebrow">{eyebrow}</span><h1>{title}</h1>{children && <p>{children}</p>}</div>;
}

function LoadState({ error }: { error: string }) {
  return <div className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>{error || 'Loading society information…'}</div>;
}

function ManagedPageContent({ items }: { items: PublicSiteContent[] }) {
  const blocks = items.filter(item => item.content_type !== 'hero');
  if (!blocks.length) return null;
  return <section className="section-pad managed-page-content"><div className="container managed-content-grid">
    {blocks.map(item => {
      const image = safeMediaUrl(item.image_url);
      return <article className="managed-content-card" key={item.slug}>
        {image && <img src={image} alt={item.title} loading="lazy" />}
        <h2>{item.title}</h2>
        <p>{item.body}</p>
      </article>;
    })}
  </div></section>;
}

function HomepageSectionImage({ image, alt }: { image?: string; alt: string }) {
  return image ? <img className="homepage-section-image" src={image} alt={alt} loading="lazy" /> : null;
}

function HomePage() {
  const settings = useContext(PublicSiteSettingsContext);
  const pageContent = useContext(PublicSiteContentContext);
  const [liveHomepageStats, setLiveHomepageStats] = useState<{ members: number | null; events: number | null; gallery: number | null }>({
    members: null,
    events: null,
    gallery: null,
  });
  const hero = pageContent.find(item => item.content_type === 'hero');
  const heroImage = safeMediaUrl(hero?.image_url);
  const events = useRemote<EventItem[]>('/api/v1/events?offset=0&limit=3&period=upcoming');
  const members = useRemote<Member[]>('/api/v1/members?offset=0&limit=6');
  const news = useRemote<Announcement[]>('/api/v1/announcements?offset=0&limit=3');
  const gallery = useRemote<GalleryItem[]>('/api/v1/gallery?offset=0&limit=3');
  useEffect(() => {
    let active = true;
    let refreshing = false;
    const refreshStats = async () => {
      if (refreshing) return;
      refreshing = true;
      const count = async (path: string) => {
        const result = await api<unknown[]>(path, { cache: 'no-store' });
        return result.pagination?.total ?? null;
      };
      const [memberCount, eventCount, galleryCount] = await Promise.allSettled([
        count('/api/v1/members?offset=0&limit=1'),
        count('/api/v1/events?offset=0&limit=1&period=upcoming'),
        count('/api/v1/gallery?offset=0&limit=1'),
      ]);
      if (active) {
        setLiveHomepageStats(current => ({
          members: memberCount.status === 'fulfilled' ? memberCount.value : current.members,
          events: eventCount.status === 'fulfilled' ? eventCount.value : current.events,
          gallery: galleryCount.status === 'fulfilled' ? galleryCount.value : current.gallery,
        }));
      }
      refreshing = false;
    };
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') void refreshStats();
    };
    void refreshStats();
    const interval = window.setInterval(() => { void refreshStats(); }, 30_000);
    window.addEventListener('focus', refreshStats);
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener('focus', refreshStats);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, []);
  if (settings.home_page_configured && settings.home_page?.sections?.length) {
    return <>{[...settings.home_page.sections].sort((a, b) => a.order - b.order).filter(section => section.visible && section.key !== 'join').map(section => {
      const image = safeMediaUrl(section.image_url);
      const cards = Array.isArray(section.cards) ? section.cards : [];
      const layoutClass = `homepage-layout-${section.layout || 'standard'}`;
      switch (section.key) {
        case 'hero': return <section className={`hero ${layoutClass}`} data-home-section="hero" key={section.key}>
          {image && <img className="managed-hero-image" src={image} alt={section.image_alt || ''} />}
          <div className="hero-shade" /><div className="container hero-content">
            <p className="eyebrow light">{section.eyebrow}</p><h1>{section.title}</h1><p className="hero-copy">{section.body}</p>
            <div className="hero-actions"><HomepageAction className="button button-gold" label={section.primary_cta_label} url={section.primary_cta_url} /><HomepageAction className="button button-outline" label={section.secondary_cta_label} url={section.secondary_cta_url} /></div>
            {cards.length > 0 && <div className="hero-proof">{cards.map((item, index) => <span key={`${item.title}-${index}`}>{item.title}{item.body && <small>{item.body}</small>}</span>)}</div>}
          </div>
        </section>;
        case 'intro': return <section className={`intro section-pad ${layoutClass}`} data-home-section="intro" key={section.key}><div className="container"><HomepageSectionImage image={image} alt={section.image_alt} /><div className="intro-grid"><div><span className="eyebrow">{section.eyebrow}</span><h2>{section.title}</h2></div><div><p>{section.body}</p><HomepageAction className="text-link" label={section.primary_cta_label} url={section.primary_cta_url} /></div></div></div></section>;
        case 'values': return <section className={`section-pad soft-bg ${layoutClass}`} data-home-section="values" key={section.key}><div className="container"><SectionTitle eyebrow={section.eyebrow} title={section.title}>{section.body}</SectionTitle><HomepageSectionImage image={image} alt={section.image_alt} /><div className="impact-card-grid">{cards.map((item, index) => {
          const cardImage = safeMediaUrl(item.image_url);
          return <article className="impact-card" key={`${item.title}-${index}`}>{cardImage && <img src={cardImage} alt={item.image_alt || ''} loading="lazy" />}<div><h3>{item.title}</h3>{item.body && <p>{item.body}</p>}</div></article>;
        })}</div></div></section>;
        case 'stats': return <section className={`stat-band ${layoutClass}`} data-home-section="stats" key={section.key}><div className="container"><SectionTitle eyebrow={section.eyebrow} title={section.title}>{section.body}</SectionTitle><HomepageSectionImage image={image} alt={section.image_alt} /><div className="stat-grid">{cards.map((item, index) => {
          const liveMetrics: Record<'members' | 'events' | 'gallery', number | string> = {
            members: liveHomepageStats.members === null ? '—' : `${liveHomepageStats.members}+`,
            events: liveHomepageStats.events === null ? '—' : String(liveHomepageStats.events),
            gallery: liveHomepageStats.gallery === null ? '—' : `${liveHomepageStats.gallery}+`,
          };
          const value = item.metric === 'manual' ? item.body || '—' : item.metric ? liveMetrics[item.metric] : '—';
          return <div key={`${item.title}-${index}`}><strong>{value ?? '—'}</strong><span>{item.title === 'Published gallery moments' ? 'Gallery moments' : item.title}</span></div>;
        })}</div></div></section>;
        case 'events': return <section className={`section-pad ${layoutClass}`} data-home-section="events" key={section.key}><div className="container"><div className="section-heading"><div><span className="eyebrow">{section.eyebrow}</span><h2>{section.title}</h2></div><HomepageAction className="text-link" label={section.primary_cta_label} url={section.primary_cta_url} /></div><HomepageSectionImage image={image} alt={section.image_alt} />{events.error ? <LoadState error={events.error} /> : events.data ? <div className="card-grid">{events.data.map(event => <EventCard key={event.slug} event={event} />)}</div> : <LoadState error="" />}</div></section>;
        case 'news': return <section className={`section-pad ${layoutClass}`} data-home-section="news" key={section.key}><div className="container"><div className="section-heading"><div><span className="eyebrow">{section.eyebrow}</span><h2>{section.title}</h2></div><HomepageAction className="text-link" label={section.primary_cta_label} url={section.primary_cta_url} /></div><HomepageSectionImage image={image} alt={section.image_alt} />{news.error ? <LoadState error={news.error} /> : news.data ? <div className="card-grid">{news.data.map(item => <NewsCard key={item.slug} item={item} />)}</div> : <LoadState error="" />}</div></section>;
        case 'patron': return <section className={`section-pad ${layoutClass}`} data-home-section="patron" key={section.key}><div className="container"><div className="patron-note">{image && <img src={image} alt={section.image_alt || ''} loading="lazy" />}<div><span className="eyebrow light">{section.eyebrow}</span><h2>{section.title}</h2><p>{section.body}</p></div></div></div></section>;
        case 'members': return <section className={`section-pad navy-bg ${layoutClass}`} data-home-section="members" key={section.key}><div className="container"><div className="section-heading"><div><span className="eyebrow light">{section.eyebrow}</span><h2>{section.title}</h2><p>{section.body}</p></div><HomepageAction className="text-link gold-link" label={section.primary_cta_label} url={section.primary_cta_url} /></div><HomepageSectionImage image={image} alt={section.image_alt} />{members.error ? <LoadState error={members.error} /> : members.data ? <div className="member-grid compact">{members.data.slice(0, 5).map(member => <MemberCard key={member.slug} member={member} />)}</div> : <LoadState error="" />}</div></section>;
        case 'gallery': return <section className={`section-pad ${layoutClass}`} data-home-section="gallery" key={section.key}><div className="container"><div className="section-heading"><div><span className="eyebrow">{section.eyebrow}</span><h2>{section.title}</h2></div><HomepageAction className="text-link" label={section.primary_cta_label} url={section.primary_cta_url} /></div><HomepageSectionImage image={image} alt={section.image_alt} />{gallery.error ? <LoadState error={gallery.error} /> : gallery.data ? gallery.data.length ? <div className="gallery-grid">{gallery.data.map(item => <article className="gallery-card" key={item.slug}>{item.type === 'video' ? <video controls preload="metadata" poster={safeMediaUrl(item.thumbnail_url)} src={safeMediaUrl(item.media_url)} aria-label={item.title} /> : <img src={safeMediaUrl(item.media_url)} alt={item.title} loading="lazy" />}<div><span className="card-kicker">{item.category || 'Society moments'}</span><h2>{item.title}</h2></div></article>)}</div> : <p className="empty-state">Gallery moments are coming soon.</p> : <LoadState error="" />}</div></section>;
        case 'contact': return <section className={`section-pad ${layoutClass}`} data-home-section="contact" key={section.key}><div className="container"><SectionTitle eyebrow={section.eyebrow} title={section.title}>{section.body}</SectionTitle><div className="homepage-contact-card"><HomepageSectionImage image={image} alt={section.image_alt} /><h3>{cards[0]?.title || settings.site_name}</h3><p>{cards[0]?.body || 'Contact the society for questions, partnerships, or community project ideas.'}</p>{settings.contact_email && <a href={`mailto:${settings.contact_email}`}>{settings.contact_email}</a>}{settings.contact_phone && <a href={`tel:${settings.contact_phone.replace(/\s+/g, '')}`}>{settings.contact_phone}</a>}{settings.contact_address && <p>{settings.contact_address}</p>}<HomepageAction className="button button-dark" label={section.primary_cta_label || 'Contact us'} url={section.primary_cta_url || '/contact'} /></div></div></section>;
        default: return null;
      }
    })}</>;
  }
  return <>
    <section className="hero">{heroImage && <img className="managed-hero-image" src={heroImage} alt="" aria-hidden="true" />}<div className="hero-shade" /><div className="container hero-content">
      <p className="eyebrow light">CCRC Economics and Business Society</p><h1>{hero?.title || <>Where Ideas<br /><em>Meet Impact.</em></>}</h1>
      <p className="hero-copy">{hero?.body || settings.site_tagline}</p>
      <div className="hero-actions"><Link className="button button-gold" to="/join">Become a member</Link><Link className="button button-outline" to="/about">Discover our society</Link></div>
      <div className="hero-proof"><span><b>01</b> Learn together</span><span><b>02</b> Lead with purpose</span><span><b>03</b> Create real impact</span></div>
    </div></section>
    <section className="section-pad soft-bg"><div className="container"><SectionTitle eyebrow="What We Do" title="Creating Measurable Impact Together">We organize grassroots social initiatives, skill-building workshops, and environmental campaigns that empower young leaders to uplift our local community.</SectionTitle><div className="impact-card-grid">
      <article className="impact-card"><img src="/assets/blood Donation.jpeg" alt="Blood donation initiative" loading="lazy" /><div><h3>Blood Donation</h3><p>Community health camps and voluntary blood donation drives.</p></div></article>
      <article className="impact-card"><img src="/assets/shark tank.jpeg" alt="Shark Tank initiative" loading="lazy" /><div><h3>Shark Tank</h3><p>Student-led pitching for innovative business ideas.</p></div></article>
      <article className="impact-card"><img src="/assets/bootcamp.jpeg" alt="Entrepreneurial boot camp" loading="lazy" /><div><h3>Entrepreneurial Boot Camp</h3><p>Practical workshops for startup thinking, skills, and leadership.</p></div></article>
      <article className="impact-card"><img src="/assets/fest.jpeg" alt="CCRC fest donation program" loading="lazy" /><div><h3>CCRC Fest Donation Program</h3><p>Fundraising and donation support for CCRC community initiatives.</p></div></article>
    </div></div></section>
    <section className="stat-band"><div className="container stat-grid"><div><strong>{liveHomepageStats.members === null ? '—' : `${liveHomepageStats.members}+`}</strong><span>Committee members</span></div><div><strong>{liveHomepageStats.events === null ? '—' : liveHomepageStats.events}</strong><span>Upcoming events</span></div><div><strong>{liveHomepageStats.gallery === null ? '—' : `${liveHomepageStats.gallery}+`}</strong><span>Gallery moments</span></div><div><strong>2025</strong><span>Society established</span></div></div></section>
    <section className="section-pad"><div className="container"><div className="section-heading"><div><span className="eyebrow">On the calendar</span><h2>Upcoming events</h2></div><Link className="text-link" to="/events">All events →</Link></div>{events.error ? <LoadState error={events.error} /> : events.data ? <div className="card-grid">{events.data.map((event) => <EventCard key={event.slug} event={event} />)}</div> : <LoadState error="" />}</div></section>
    <section className="section-pad navy-bg"><div className="container"><div className="section-heading"><div><span className="eyebrow light">Student leadership</span><h2>Meet the committee</h2></div><Link className="text-link gold-link" to="/committee">The whole team →</Link></div>{members.error ? <LoadState error={members.error} /> : members.data ? <div className="member-grid compact">{members.data.slice(0, 5).map((member) => <MemberCard key={member.slug} member={member} />)}</div> : <LoadState error="" />}</div></section>
    <section className="section-pad"><div className="container"><div className="section-heading"><div><span className="eyebrow">Shared moments</span><h2>From the gallery</h2></div><Link className="text-link" to="/gallery">Explore the gallery →</Link></div>{gallery.error ? <LoadState error={gallery.error} /> : gallery.data ? gallery.data.length ? <div className="gallery-grid">{gallery.data.map((item) => <article className="gallery-card" key={item.slug}>{item.type === 'video' ? <video controls preload="metadata" poster={safeMediaUrl(item.thumbnail_url)} src={safeMediaUrl(item.media_url)} aria-label={item.title} /> : <img src={safeMediaUrl(item.media_url)} alt={item.title} loading="lazy" />}<div><span className="card-kicker">{item.category || 'Society moments'}</span><h2>{item.title}</h2></div></article>)}</div> : <p className="empty-state">Gallery moments are coming soon.</p> : <LoadState error="" />}</div></section>
    <section className="section-pad"><div className="container"><div className="section-heading"><div><span className="eyebrow">From the society</span><h2>Latest news</h2></div><Link className="text-link" to="/news">Read all updates →</Link></div>{news.error ? <LoadState error={news.error} /> : news.data ? <div className="card-grid">{news.data.map((item) => <NewsCard key={item.slug} item={item} />)}</div> : <LoadState error="" />}</div></section>
  </>;
}

function AboutPage() {
  return <div className="page-wrap"><div className="container"><SectionTitle eyebrow="About our society" title="Ideas with purpose">The CCRC Economics and Business Society (CEBS) is a student-led club promoting economic awareness, entrepreneurship, financial literacy, and professional development. Established in 2025, our motto is “Where Ideas Meet Impact.”</SectionTitle>
    <div className="about-feature"><img src={groupPhoto} alt="Members of the CCRC Economics and Business Society" loading="lazy" /><div><span className="eyebrow">Our story</span><h2>Learning that reaches beyond the classroom.</h2><p>We create welcoming spaces where students can ask difficult questions, debate with respect, and test their ideas through practical projects and community initiatives.</p><p>Whether you are analysing a market trend, building a mock startup, or exploring why prices change, you are developing habits of thinking that help in any career.</p></div></div>
    <div className="value-grid three"><article className="value-card"><span>01</span><h3>Mission</h3><p>To make economics and business relevant through student-led learning, dialogue, and practical action.</p></article><article className="value-card"><span>02</span><h3>Vision</h3><p>A community of thoughtful, enterprising students prepared to contribute to a changing world.</p></article><article className="value-card"><span>03</span><h3>Our values</h3><p>Curiosity, integrity, respect, inclusion, collaboration, and meaningful impact.</p></article></div>
    <div className="patron-note"><img src="/assets/Sir.jpeg" alt="Society patron" loading="lazy" /><div><span className="eyebrow light">A message to our members</span><h2>Ask questions. Debate with respect. Put ideas into practice.</h2><p>To new members: you do not need to be an expert to join, only willing to learn. To returning members: mentor, lead, and inspire those who follow.</p></div></div>
  </div></div>;
}

function MemberCard({ member }: { member: Member }) {
  return <article className="member-card"><img src={safeMediaUrl(member.photo_url) || '/assets/CCRCLogo.webp'} alt={member.full_name} loading="lazy" /><div><h3>{member.full_name}</h3><p>{member.position}</p>{member.academic_program && <small>{member.academic_program}{member.semester ? ` · ${member.semester}` : ''}</small>}</div></article>;
}

function CommitteePage() {
  const years = useRemote<MemberYears>('/api/v1/member-years');
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const activeYear = years.data?.active_year ?? 2083;
  const displayedYear = selectedYear ?? activeYear;
  const result = useRemote<Member[]>(`/api/v1/members?offset=0&limit=100&bs_year=${displayedYear}`);
  const availableYears = years.data?.years?.length ? years.data.years : [activeYear];
  return <div className="page-wrap"><div className="container"><SectionTitle eyebrow="Student leadership" title="Executive committee">Meet the students guiding our projects, events, and community partnerships.</SectionTitle><div className="committee-year-filter"><label htmlFor="committee-bs-year">View committee year (BS)</label><select id="committee-bs-year" value={displayedYear} onChange={(event) => setSelectedYear(Number(event.currentTarget.value))}>{availableYears.map((year) => <option key={year} value={year}>BS {year}{year === activeYear ? ' · Current' : ''}</option>)}</select></div>{result.error ? <LoadState error={result.error} /> : result.data ? result.data.length ? <div className="member-grid">{result.data.map((member) => <MemberCard key={member.slug} member={member} />)}</div> : <p className="empty-state">No published members are listed for BS {displayedYear}.</p> : <LoadState error="" />}</div></div>;
}

function formatEventDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date to be announced';
  return `${date.getUTCFullYear()}-${date.getUTCMonth() + 1}-${date.getUTCDate()}`;
}

function EventMetadata({ event }: { event: EventItem }) {
  return <div className="event-metadata">
    <p><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></svg><time dateTime={event.starts_at}>{formatEventDate(event.starts_at)}</time></p>
    <p><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg><span>{event.time_label || 'Time to be announced'}</span></p>
    <p><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></svg><span>{event.location}</span></p>
  </div>;
}

function eventDuration(event: EventItem) {
  if (!event.ends_at) return null;
  const start = new Date(event.starts_at);
  const end = new Date(event.ends_at);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return null;
  const days = Math.max(1, Math.round((Date.UTC(end.getUTCFullYear(), end.getUTCMonth(), end.getUTCDate()) - Date.UTC(start.getUTCFullYear(), start.getUTCMonth(), start.getUTCDate())) / 86400000) + 1);
  return `${days} ${days === 1 ? 'day' : 'days'}`;
}

function eventIsLive(event: EventItem) {
  const start = new Date(event.starts_at).getTime();
  const end = event.ends_at ? new Date(event.ends_at).getTime() : null;
  return event.category === 'ongoing' && start <= Date.now() && (end === null || end >= Date.now());
}

function EventCard({ event, onRegister }: { event: EventItem; onRegister?: (event: EventItem) => void }) {
  const image = safeMediaUrl(event.image_url);
  const isUpcoming = event.category === 'upcoming';
  const isLive = eventIsLive(event);
  const canRegister = (isUpcoming || isLive) && event.registration_open && (event.remaining_capacity === null || event.remaining_capacity === undefined || event.remaining_capacity > 0);
  const duration = eventDuration(event);
  const detailPath = `/events/${event.slug}`;

  return <article className="event-showcase-card">
    <div className="event-card-media">
      <Link className="event-card-image-link" to={detailPath} aria-label={`View details for ${event.title}`}>
        {image ? <img src={image} alt="" loading="lazy" /> : <div className="event-image-placeholder" aria-hidden="true">CCRC EBS · Events</div>}
      </Link>
      <span className={isLive ? 'event-status-badge live' : 'event-status-badge'}>{isLive ? 'LIVE' : isUpcoming ? 'UPCOMING' : 'PAST'}</span>
    </div>
    <div className="event-showcase-body">
      <div className="event-tags">
        <span className="event-tag">{isUpcoming ? 'Upcoming event' : isLive ? 'Ongoing event' : 'Past event'}</span>
        {event.event_category && <span className="event-tag">{event.event_category}</span>}
        {canRegister && <span className="event-tag open">Registration open</span>}
      </div>
      <h2><Link to={detailPath}>{event.title}</Link></h2>
      <p className="event-description">{event.description}</p>
      <EventMetadata event={event} />
      {duration && <p className="event-duration">Duration: {duration}</p>}
      {canRegister && onRegister
        ? <button className="event-register-button" type="button" onClick={() => onRegister(event)}>Register Now<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 5l7 7-7 7" /></svg></button>
        : <Link className="event-register-button" to={detailPath}>{canRegister ? 'Register Now' : 'View Event Details'}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 5l7 7-7 7" /></svg></Link>}
    </div>
  </article>;
}

function EventRegistrationDialog({ event, onClose }: { event: EventItem; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState('');
  const [isError, setIsError] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => { if (dialog?.open) dialog.close(); };
  }, []);

  function closeDialog() {
    if (dialogRef.current?.open) dialogRef.current.close();
    onClose();
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMessage('Submitting registration…');
    setIsError(false);
    setIsSubmitting(true);
    const form = e.currentTarget;
    const fields = Object.fromEntries(new FormData(form).entries());
    try {
      const result = await api<{ reference_id: string }>(`/api/v1/events/${encodeURIComponent(event.slug)}/register`, { method: 'POST', body: JSON.stringify(fields) });
      setMessage(`Registration confirmed. Reference: ${result.data.reference_id}`);
      form.reset();
    } catch (cause) {
      setIsError(true);
      setMessage(cause instanceof Error ? cause.message : 'Registration could not be submitted.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return <dialog className="event-registration-dialog" ref={dialogRef} aria-labelledby="event-registration-title" onCancel={(e) => { e.preventDefault(); closeDialog(); }} onClick={(e) => { if (e.target === e.currentTarget) closeDialog(); }}>
    <div className="event-registration-dialog-content">
      <button className="event-dialog-close" type="button" aria-label="Close registration form" onClick={closeDialog}>×</button>
      <span className="eyebrow">Event registration</span>
      <h2 id="event-registration-title">Register for {event.title}</h2>
      <p className="event-registration-name">Your registration will be linked to this event.</p>
      <form onSubmit={submit}>
        <TextField name="full_name" label="Full name" required autoComplete="name" maxLength={120} minLength={2} />
        <TextField name="email" label="Email" type="email" required autoComplete="email" maxLength={254} />
        <TextField name="class" label="Class" required maxLength={80} />
        <TextField name="section" label="Section" required maxLength={80} />
        <label className="field">Stream<select name="stream" required defaultValue=""><option value="" disabled>Select stream</option><option>Science</option><option>Management</option><option>Law</option><option>Humanities</option></select></label>
        <TextField name="phone" label="Phone (optional)" autoComplete="tel" maxLength={40} />
        <button className="button button-dark" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Submitting…' : 'Submit registration'}</button>
        <FormMessage text={message} error={isError} />
      </form>
    </div>
  </dialog>;
}

function EventsPage() {
  const result = useRemote<EventItem[]>('/api/v1/events?offset=0&limit=100');
  const [selectedEvent, setSelectedEvent] = useState<EventItem | null>(null);
  const upcoming = useMemo(() => (result.data || []).filter((event) => event.category === 'upcoming'), [result.data]);
  const ongoing = useMemo(() => (result.data || []).filter((event) => event.category === 'ongoing'), [result.data]);
  const past = useMemo(() => (result.data || []).filter((event) => event.category === 'past').sort((a, b) => Date.parse(b.starts_at) - Date.parse(a.starts_at)), [result.data]);

  return <main className="events-page"><div className="events-page-inner">
    <div className="events-heading"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></svg><h1>Running &amp; Upcoming</h1></div>
    {result.error ? <LoadState error={result.error} /> : result.data ? <>
      <section className="events-list-section" aria-labelledby="upcoming-events-heading">
        <h2 id="upcoming-events-heading">Upcoming Events</h2>
        {upcoming.length ? <div className="event-showcase-grid">{upcoming.map((event) => <EventCard key={event.slug} event={event} onRegister={setSelectedEvent} />)}</div> : <p className="empty-state">No upcoming events at the moment.</p>}
      </section>
      <section className="events-list-section" aria-labelledby="ongoing-events-heading">
        <h2 id="ongoing-events-heading">Ongoing Events</h2>
        {ongoing.length ? <div className="event-showcase-grid">{ongoing.map((event) => <EventCard key={event.slug} event={event} onRegister={setSelectedEvent} />)}</div> : <p className="empty-state">There are no ongoing events right now.</p>}
      </section>
      <section className="events-list-section past-events-section" aria-labelledby="past-events-heading">
        <h2 id="past-events-heading">Past Events</h2>
        {past.length ? <div className="event-showcase-grid">{past.map((event) => <EventCard key={event.slug} event={event} onRegister={setSelectedEvent} />)}</div> : <p className="empty-state">There are no past events to show yet.</p>}
      </section>
    </> : <LoadState error="" />}
  </div>{selectedEvent && <EventRegistrationDialog event={selectedEvent} onClose={() => setSelectedEvent(null)} />}</main>;
}

function EventDetailPage() {
  const { slug = '' } = useParams();
  const { data: event, error } = useRemote<EventItem>(`/api/v1/events/${encodeURIComponent(slug)}`);
  const galleryPath = event
    ? `/api/v1/gallery?category=${encodeURIComponent(event.slug)}`
    : '';
  const gallery = useRemoteList<GalleryItem>(galleryPath);
  const [registrationOpen, setRegistrationOpen] = useState(false);
  const eventGallery = useMemo(() => {
    if (!event) return [];
    const eventSlug = event.slug.toLowerCase();
    return (gallery.data || []).filter((item) => ['photo', 'video'].includes(item.type) && item.category?.toLowerCase() === eventSlug);
  }, [event, gallery.data]);

  if (error) return <div className="page-wrap container"><LoadState error={error} /></div>;
  if (!event) return <div className="page-wrap container"><LoadState error="" /></div>;

  const isLive = eventIsLive(event);
  const isUpcoming = event.category === 'upcoming';
  const canRegister = (isUpcoming || isLive) && event.registration_open && (event.remaining_capacity === null || event.remaining_capacity === undefined || event.remaining_capacity > 0);
  const banner = safeMediaUrl(event.image_url);
  const duration = eventDuration(event);

  return <main className="event-detail-page"><div className="event-detail-inner">
    <Link className="event-back-link" to="/events">← Back to Events</Link>
    <div className="event-detail-tags">
      <span className="event-tag">{isUpcoming ? 'Upcoming event' : isLive ? 'Ongoing event' : 'Past event'}</span>
      {event.event_category && <span className="event-tag">{event.event_category}</span>}
      {event.registration_open && isUpcoming && <span className="event-tag open">Registration open</span>}
    </div>
    <h1 className="event-detail-title">{event.title}</h1>
    <div className="event-detail-banner">
      {banner ? <img src={banner} alt={`${event.title} banner`} /> : <div className="event-image-placeholder" aria-hidden="true">CCRC EBS · Events</div>}
      <span className={isLive ? 'event-status-badge live' : 'event-status-badge'}>{isLive ? 'LIVE' : isUpcoming ? 'UPCOMING' : 'PAST'}</span>
    </div>
    <div className="event-detail-columns">
      <article className="event-detail-content">
        <section className="event-detail-section" aria-labelledby="event-about-heading">
          <span className="eyebrow">Event overview</span>
          <h2 id="event-about-heading">About the Event</h2>
          {event.description ? event.description.split(/\n\s*\n/).map((paragraph, index) => <p key={index}>{paragraph}</p>) : <p>Event information will be shared soon.</p>}
        </section>
        <section className="event-detail-section" aria-labelledby="event-gallery-heading">
          <span className="eyebrow">Memories and moments</span>
          <h2 id="event-gallery-heading">Event Gallery</h2>
          {gallery.error ? <p className="event-gallery-empty" role="status">Event media is currently unavailable.</p> : eventGallery.length ? <><div className="event-gallery-grid">{eventGallery.map((item) => <figure key={item.slug}>{item.type === 'video' ? <video controls preload="metadata" poster={safeMediaUrl(item.thumbnail_url)} src={safeMediaUrl(item.media_url)} aria-label={item.title} /> : <img src={safeMediaUrl(item.media_url)} alt={item.title} loading="lazy" />}<figcaption>{item.title}</figcaption></figure>)}</div>{gallery.hasMore && <button className="gallery-load-more" type="button" onClick={() => void gallery.loadMore()} disabled={gallery.loading}>{gallery.loading ? 'Loading…' : 'Load more event media'}</button>}</> : <p className="event-gallery-empty">Event photos and videos will appear here when they are added to the gallery under this event’s name.</p>}
        </section>
      </article>
      <aside className="event-details-panel" aria-labelledby="event-details-heading">
        <span className="eyebrow">Plan your visit</span>
        <h2 id="event-details-heading">Event Details</h2>
        <EventMetadata event={event} />
        {duration && <p className="event-duration">Duration: {duration}</p>}
        {event.remaining_capacity !== null && event.remaining_capacity !== undefined && (isUpcoming || isLive) && <p className="event-capacity">{event.remaining_capacity} spaces remaining</p>}
        {canRegister
          ? <button className="event-register-button" type="button" onClick={() => setRegistrationOpen(true)}>Register Now<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 5l7 7-7 7" /></svg></button>
          : (isUpcoming || isLive) && <p className="event-registration-closed">{event.remaining_capacity === 0 ? 'Registration is full.' : 'Registration is currently closed.'}</p>}
      </aside>
    </div>
  </div>{registrationOpen && <EventRegistrationDialog event={event} onClose={() => setRegistrationOpen(false)} />}</main>;
}

function GalleryPage() {
  const [search, setSearch] = useState(''); const [type, setType] = useState('all');
  const result = useRemoteList<GalleryItem>('/api/v1/gallery');
  const items = useMemo(() => (result.data || []).filter((item) => (type === 'all' || item.type === type) && `${item.title} ${item.description || ''} ${item.category || ''}`.toLowerCase().includes(search.toLowerCase())), [result.data, type, search]);
  return <div className="page-wrap"><div className="container"><SectionTitle eyebrow="Society in action" title="Gallery">Photographs and approved video from our activities, events, and shared work.</SectionTitle><div className="search-filters"><label className="sr-only" htmlFor="gallery-search">Search gallery</label><input id="gallery-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search gallery" /><label className="sr-only" htmlFor="gallery-type">Media type</label><select id="gallery-type" value={type} onChange={(e) => setType(e.target.value)}><option value="all">All media</option><option value="photo">Photos</option><option value="video">Videos</option></select></div>{result.error ? <LoadState error={result.error} /> : result.data ? items.length ? <><div className="gallery-grid">{items.map((item) => <article className="gallery-card" key={item.slug}>{item.type === 'video' ? <video controls preload="metadata" poster={safeMediaUrl(item.thumbnail_url)} src={safeMediaUrl(item.media_url)} aria-label={item.title} /> : <img src={safeMediaUrl(item.media_url)} alt={item.title} loading="lazy" />}<div><span className="card-kicker">{item.category || 'Society moments'}</span><h2>{item.title}</h2>{item.description && <p>{item.description}</p>}</div></article>)}</div>{result.hasMore && <button className="gallery-load-more" type="button" onClick={() => void result.loadMore()} disabled={result.loading}>{result.loading ? 'Loading…' : 'Load more media'}</button>}</> : <p className="empty-state">No gallery items match your search.</p> : <LoadState error="" />}</div></div>;
}

function NewsCard({ item }: { item: Announcement }) {
  return <article className="content-card">{safeMediaUrl(item.cover_image_url) && <img src={safeMediaUrl(item.cover_image_url)} alt="" loading="lazy" />}<div className="content-card-body"><span className="card-kicker">{item.category}{item.published_at ? ` · ${new Date(item.published_at).toLocaleDateString()}` : ''}</span><h3>{item.title}</h3><p>{item.summary || item.body.slice(0, 180)}</p><Link className="text-link" to={`/news/${item.slug}`}>Read update →</Link></div></article>;
}

function NewsPage() {
  const [search, setSearch] = useState('');
  const result = useRemote<Announcement[]>('/api/v1/announcements?offset=0&limit=100');
  const items = useMemo(() => (result.data || []).filter((item) => `${item.title} ${item.summary || ''} ${item.category}`.toLowerCase().includes(search.toLowerCase())), [result.data, search]);
  return <div className="page-wrap"><div className="container"><SectionTitle eyebrow="Society updates" title="News and announcements">Updates, stories, and announcements from the CCRC Economics and Business Society.</SectionTitle><div className="search-filters"><label className="sr-only" htmlFor="news-search">Search news</label><input id="news-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search updates" /></div>{result.error ? <LoadState error={result.error} /> : result.data ? items.length ? <div className="card-grid">{items.map((item) => <NewsCard key={item.slug} item={item} />)}</div> : <p className="empty-state">No announcements match your search.</p> : <LoadState error="" />}</div></div>;
}

function NewsDetailPage() {
  const { slug = '' } = useParams(); const { data, error } = useRemote<Announcement>(`/api/v1/announcements/${encodeURIComponent(slug)}`);
  if (error) return <div className="page-wrap container"><LoadState error={error} /></div>;
  if (!data) return <div className="page-wrap container"><LoadState error="" /></div>;
  return <article className="page-wrap container article-body"><Link className="text-link" to="/news">← All updates</Link><span className="eyebrow">{data.category}{data.published_at ? ` · ${new Date(data.published_at).toLocaleDateString()}` : ''}</span><h1>{data.title}</h1>{data.summary && <p className="detail-lead">{data.summary}</p>}{safeMediaUrl(data.cover_image_url) && <img className="detail-image" src={safeMediaUrl(data.cover_image_url)} alt="" />}{data.body.split(/\n\s*\n/).map((paragraph, i) => <p key={i}>{paragraph}</p>)}</article>;
}

function emailIsValid(value: string) {
  const input = document.createElement('input');
  input.type = 'email';
  input.value = value.trim();
  return !!input.value && input.validity.valid;
}

function TextField({ name, label, type = 'text', required = false, autoComplete, maxLength = 254, minLength, onChange, value }: { name: string; label: string; type?: string; required?: boolean; autoComplete?: string; maxLength?: number; minLength?: number; onChange?: ChangeEventHandler<HTMLInputElement>; value?: string }) {
  const [emailTouched, setEmailTouched] = useState(false);
  const [emailInvalid, setEmailInvalid] = useState(false);
  const emailField = type === 'email';
  return <label className="field">{label}<input name={name} type={type} required={required} autoComplete={autoComplete} maxLength={maxLength} minLength={minLength} value={value} onChange={(event) => {
    if (emailField && emailTouched) setEmailInvalid(!emailIsValid(event.currentTarget.value));
    onChange?.(event);
  }} onBlur={(event) => {
    if (emailField) {
      setEmailTouched(true);
      setEmailInvalid(!emailIsValid(event.currentTarget.value));
    }
  }} onInvalid={(event) => {
    if (emailField) {
      setEmailTouched(true);
      setEmailInvalid(!emailIsValid(event.currentTarget.value));
    }
  }} aria-invalid={emailField && emailInvalid ? true : undefined} aria-describedby={emailField ? `${name}-email-error` : undefined} />{emailField && <span id={`${name}-email-error`} className="field-error" role={emailInvalid ? 'alert' : undefined}>{emailInvalid ? 'Please enter a valid email address.' : ''}</span>}</label>;
}

function FormMessage({ text, error }: { text: string; error: boolean }) {
  return text ? <p className={error ? 'form-message error' : 'form-message'} role={error ? 'alert' : 'status'} aria-live="polite">{text}</p> : null;
}

function ContactPage() {
  const settings = useContext(PublicSiteSettingsContext);
  const [message, setMessage] = useState(''); const [isError, setIsError] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitToken, setSubmitToken] = useState('');
  useEffect(() => { api<{ submit_token: string }>('/api/v1/contact/challenge').then(result => setSubmitToken(result.data.submit_token)).catch(() => { setIsError(true); setMessage('Form protection is unavailable. Please refresh the page.'); }); }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setMessage(''); setIsError(false); setFieldErrors({});
    const form = e.currentTarget; const formData = new FormData(form); const fields = Object.fromEntries(formData.entries());
    fields.full_name = String(fields.full_name || '').trim();
    fields.email = String(fields.email || '').trim().toLowerCase();
    fields.subject = String(fields.subject || '').trim();
    fields.message = String(fields.message || '').trim();
    fields.submit_token = submitToken;
    const errors: Record<string, string> = {};
    if (String(fields.full_name).length < 2) errors.full_name = 'Please enter a valid name.';
    if (!emailIsValid(String(fields.email))) errors.email = 'Please enter a valid email address.';
    if (String(fields.subject).length < 3) errors.subject = 'Please enter a subject with at least 3 characters.';
    if (String(fields.message).length < 15) errors.message = 'Please enter a message with at least 15 characters.';
    if (!submitToken) errors.message = 'Form protection is loading. Please wait a moment and try again.';
    if (Object.keys(errors).length) {
      setFieldErrors(errors); setIsError(true);
      setMessage(errors.message?.startsWith('Form protection') ? errors.message : 'Please correct the highlighted fields and try again.');
      return;
    }
    setMessage('Sending your message…');
    try {
      const result = await api<{ reference_id: string }>('/api/v1/contact', { method: 'POST', body: JSON.stringify(fields) });
      setMessage(`Your message has been received. Reference: ${result.data.reference_id}`); form.reset(); setFieldErrors({});
      api<{ submit_token: string }>('/api/v1/contact/challenge').then(nextChallenge => setSubmitToken(nextChallenge.data.submit_token)).catch(() => setSubmitToken(''));
    } catch (cause) {
      const error = cause as Error & { field?: string };
      if (error.field) setFieldErrors({ [error.field]: error.message });
      setIsError(true); setMessage(error.field ? 'Please correct the highlighted fields and try again.' : error.message || 'Your message could not be sent.');
    }
  }
  return <div className="page-wrap"><div className="container contact-layout"><div><SectionTitle eyebrow="Get in touch" title="Let’s start a conversation">Questions about joining, our events, or working together? Send us a message.</SectionTitle><p className="contact-note">Your message is stored securely and reviewed by the society team. Please don’t include sensitive personal information.</p><div className="contact-note" aria-label="Public contact details">
    {settings.contact_address && <p><strong>Address:</strong> {settings.contact_address}</p>}
    {settings.contact_email && <p><strong>Email:</strong> <a href={`mailto:${settings.contact_email}`}>{settings.contact_email}</a></p>}
    {settings.contact_phone && <p><strong>Phone:</strong> <a href={`tel:${settings.contact_phone.replace(/[^\d+*#,;]/g, '')}`}>{settings.contact_phone}</a></p>}
  </div></div><form className="form-card" onSubmit={submit} noValidate>
    <div aria-hidden="true" style={{ position: 'absolute', left: '-10000px', width: 1, height: 1, overflow: 'hidden' }}><label>Leave this field empty<input name="website" type="text" tabIndex={-1} autoComplete="off" readOnly /></label></div>
    <input name="submit_token" type="hidden" value={submitToken} readOnly />
    <TextField name="full_name" label="Full name" required autoComplete="name" maxLength={120} minLength={2} onChange={() => setFieldErrors(current => ({ ...current, full_name: '' }))} />
    {fieldErrors.full_name && <p className="form-message error" role="alert">{fieldErrors.full_name}</p>}
    <TextField name="email" label="Email" type="email" required autoComplete="email" onChange={() => setFieldErrors(current => ({ ...current, email: '' }))} />
    {fieldErrors.email && <p className="form-message error" role="alert">{fieldErrors.email}</p>}
    <TextField name="subject" label="Subject" required maxLength={180} minLength={3} onChange={() => setFieldErrors(current => ({ ...current, subject: '' }))} />
    {fieldErrors.subject && <p className="form-message error" role="alert">{fieldErrors.subject}</p>}
    <label className="field">Message<textarea name="message" rows={6} required minLength={15} maxLength={5000} onChange={() => setFieldErrors(current => ({ ...current, message: '' }))} /></label>
    {fieldErrors.message && <p className="form-message error" role="alert">{fieldErrors.message}</p>}
    <button className="button button-dark" type="submit">Send message</button><FormMessage text={message} error={isError} />
  </form></div></div>;
}

function JoinPage() {
  const [message, setMessage] = useState(''); const [isError, setIsError] = useState(false); const [trackId, setTrackId] = useState(''); const [status, setStatus] = useState('');
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setMessage('Submitting your application…'); setIsError(false);
    const form = e.currentTarget; const data = new FormData(form); const fields: Record<string, FormDataEntryValue | boolean> = Object.fromEntries(data.entries()); fields.privacy_agreement = data.has('privacy_agreement');
    try { const result = await api<{ application_id: string }>('/api/v1/applications', { method: 'POST', body: JSON.stringify(fields) }); setMessage(`Application saved. Your reference ID is ${result.data.application_id}. Save it to check your status.`); form.reset(); }
    catch (cause) { setIsError(true); setMessage(cause instanceof Error ? cause.message : 'Your application could not be submitted.'); }
  }
  async function checkStatus(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setStatus('Checking status…');
    try { const result = await api<{ status: string }>(`/api/v1/applications/${encodeURIComponent(trackId.trim())}/status`); setStatus(`Application status: ${result.data.status.replaceAll('_', ' ')}`); }
    catch (cause) { setStatus(cause instanceof Error ? cause.message : 'Status could not be checked.'); }
  }
  return <div className="page-wrap"><div className="container join-layout"><div><SectionTitle eyebrow="Join the society" title="Bring your curiosity">Our society is open to students who want to explore economics and business, build practical skills, and make a positive contribution.</SectionTitle><div className="privacy-card"><h2>What happens next?</h2><p>Your application is stored securely and reviewed by the committee. A reference ID is shown after the server confirms that your application was saved.</p></div><form className="form-card status-card" onSubmit={checkStatus}><h2>Already applied?</h2><label className="field">Application reference ID<input value={trackId} onChange={(e) => setTrackId(e.target.value)} required maxLength={40} /></label><button className="button button-outline-dark" type="submit">Check application status</button><FormMessage text={status} error={status.startsWith('Request failed') || status.includes('not found')} /></form></div>
    <form className="form-card application-form" onSubmit={submit}><h2>Membership application</h2><TextField name="full_name" label="Full name" required autoComplete="name" maxLength={120} /><TextField name="email" label="Email" type="email" required autoComplete="email" /><TextField name="phone" label="Phone number" autoComplete="tel" maxLength={40} /><TextField name="academic_program" label="Academic program" maxLength={120} /><TextField name="semester" label="Semester" maxLength={40} /><TextField name="interest" label="Areas of interest" maxLength={120} /><label className="field">Why would you like to join?<textarea name="motivation" rows={4} maxLength={3000} /></label><label className="field">Relevant experience (optional)<textarea name="experience" rows={3} maxLength={2000} /></label><label className="check-field"><input name="privacy_agreement" type="checkbox" required /><span>I agree that CCRC EBS may use this information to review and respond to my application.</span></label><button className="button button-dark" type="submit">Submit application</button><FormMessage text={message} error={isError} /></form></div></div>;
}

type MemberAuthUser = { id: number; name?: string | null; login_id: string; email?: string | null; role: string };
type MemberProfileData = { display_name: string; phone: string | null; academic_program: string | null; semester: string | null };
type SupportTicketSummary = { reference_id: string; subject: string; category: string; priority: string; status: string; assigned_to?: number | null; created_at: string; updated_at: string };
type SupportTicketMessage = { id: number; body: string; internal: boolean; created_at: string };
type SupportTicketDetail = { reference_id: string; subject: string; category: string; priority: string; status: string; messages: SupportTicketMessage[] };

function MemberSupportTickets({ csrfToken }: { csrfToken: string }) {
  const [tickets, setTickets] = useState<SupportTicketSummary[]>([]);
  const [ticketTotal, setTicketTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedTicket, setSelectedTicket] = useState<SupportTicketDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [isError, setIsError] = useState(false);

  async function loadTickets(nextOffset = 0, status = statusFilter) {
    setLoading(true);
    try {
      const query = new URLSearchParams({ offset: String(nextOffset), limit: '20' });
      if (status) query.set('status', status);
      const result = await api<SupportTicketSummary[]>(`/api/v1/support/tickets?${query}`);
      setTickets(result.data);
      setTicketTotal(result.pagination?.total || 0);
      setOffset(nextOffset);
      setSelectedTicket(null);
      setNotice('');
      setIsError(false);
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : 'Support requests could not be loaded.');
      setIsError(true);
    } finally { setLoading(false); }
  }

  useEffect(() => { void loadTickets(0, statusFilter); }, [statusFilter, csrfToken]);

  async function openTicket(referenceId: string) {
    try {
      const result = await api<SupportTicketDetail>(`/api/v1/support/tickets/${encodeURIComponent(referenceId)}`);
      setSelectedTicket(result.data);
      setNotice('');
      setIsError(false);
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : 'The support request could not be opened.');
      setIsError(true);
    }
  }

  async function createTicket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form).entries());
    setSaving(true); setNotice('Creating your support request…'); setIsError(false);
    try {
      const result = await api<{ reference_id: string }>('/api/v1/support/tickets', {
        method: 'POST', headers: { 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ subject: fields.subject, category: fields.category, priority: fields.priority, message: fields.message }),
      });
      form.reset();
      await loadTickets(0);
      await openTicket(result.data.reference_id);
      setNotice(`Support request ${result.data.reference_id} was created.`);
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : 'Your support request could not be created.');
      setIsError(true);
    } finally { setSaving(false); }
  }

  async function replyToTicket(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTicket) return;
    const form = event.currentTarget;
    const body = new FormData(form).get('body');
    setSaving(true); setNotice('Sending your reply…'); setIsError(false);
    try {
      await api(`/api/v1/support/tickets/${encodeURIComponent(selectedTicket.reference_id)}/messages`, {
        method: 'POST', headers: { 'X-CSRF-Token': csrfToken }, body: JSON.stringify({ body }),
      });
      form.reset();
      const referenceId = selectedTicket.reference_id;
      await loadTickets(offset);
      await openTicket(referenceId);
      setNotice('Your reply was added to the conversation.');
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : 'Your reply could not be sent.');
      setIsError(true);
    } finally { setSaving(false); }
  }

  return <section className="form-card support-center" aria-labelledby="member-support-title">
    <h2 id="member-support-title">Support and complaints</h2>
    <p className="muted">Create a private request, follow its status, and reply in the conversation. Your requests are visible only to you and authorized staff.</p>
    <form className="support-create-form" onSubmit={createTicket}>
      <label className="field">Subject<input name="subject" required minLength={3} maxLength={180} /></label>
      <label className="field">Category<select name="category" defaultValue="other"><option value="account">Account</option><option value="membership">Membership</option><option value="event">Event</option><option value="technical">Technical</option><option value="billing">Billing</option><option value="other">Other</option></select></label>
      <label className="field">Priority<select name="priority" defaultValue="normal"><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select></label>
      <label className="field support-message-field">Describe your request<textarea name="message" required minLength={10} maxLength={5000} rows={4} /></label>
      <button className="button button-dark" type="submit" disabled={saving}>Create support request</button>
    </form>
    <div className="support-list-heading">
      <h3>Your requests</h3>
      <label className="field">Filter by status<select aria-label="Filter support requests by status" value={statusFilter} onChange={(event) => setStatusFilter(event.currentTarget.value)}><option value="">All statuses</option><option value="open">Open</option><option value="in_progress">In progress</option><option value="waiting">Waiting</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select></label>
    </div>
    {loading ? <p role="status">Loading your support requests…</p> : tickets.length ? <>
      <div className="support-ticket-list" aria-label="Your support requests">{tickets.map(ticket => <article className="support-ticket-card" key={ticket.reference_id}>
        <div><h4>{ticket.subject}</h4><p className="muted">{ticket.reference_id} · {ticket.category} · {ticket.priority} · {ticket.status.replaceAll('_', ' ')}</p></div>
        <button className="button button-outline-dark" type="button" onClick={() => void openTicket(ticket.reference_id)}>View conversation</button>
      </article>)}</div>
      <div className="support-pagination"><span className="muted">Showing {offset + 1}–{Math.min(offset + tickets.length, ticketTotal)} of {ticketTotal}</span><button className="button button-outline-dark" type="button" disabled={offset === 0 || loading} onClick={() => void loadTickets(Math.max(0, offset - 20))}>Previous</button><button className="button button-outline-dark" type="button" disabled={offset + 20 >= ticketTotal || loading} onClick={() => void loadTickets(offset + 20)}>Next</button></div>
    </> : <p className="muted" role="status">{statusFilter ? 'No requests match this status.' : 'You have not created a support request yet.'}</p>}
    {selectedTicket && <section className="support-ticket-detail" aria-labelledby="support-conversation-title">
      <div className="support-list-heading"><div><h3 id="support-conversation-title">{selectedTicket.subject}</h3><p className="muted">{selectedTicket.reference_id} · {selectedTicket.status.replaceAll('_', ' ')}</p></div><button className="button button-outline-dark" type="button" onClick={() => setSelectedTicket(null)}>Close conversation</button></div>
      <div className="support-ticket-thread" aria-label="Support conversation">{selectedTicket.messages.filter(item => !item.internal).map(item => <article className="support-ticket-message" key={item.id}><p>{item.body}</p><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time></article>)}</div>
      <form onSubmit={replyToTicket}><label className="field">Your reply<textarea name="body" required minLength={2} maxLength={5000} rows={3} /></label><button className="button button-dark" type="submit" disabled={saving}>Send reply</button></form>
    </section>}
    <FormMessage text={notice} error={isError} />
  </section>;
}

function MemberPortalPage() {
  const [user, setUser] = useState<MemberAuthUser | null>(null);
  const [csrfToken, setCsrfToken] = useState('');
  const [profile, setProfile] = useState<MemberProfileData>({ display_name: '', phone: '', academic_program: '', semester: '' });
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');
  const [isError, setIsError] = useState(false);

  async function loadProfile() {
    const result = await api<MemberProfileData | null>('/api/v1/auth/profile');
    if (result.data) setProfile(result.data);
  }

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      try {
        const session = await api<MemberAuthUser>('/api/v1/auth/me');
        if (session.data.role !== 'member') {
          window.location.assign('/admin/');
          return;
        }
        const csrf = await api<{ csrf_token: string }>('/api/v1/auth/csrf');
        if (!active) return;
        setUser(session.data);
        setCsrfToken(csrf.data.csrf_token);
        const profileResult = await api<MemberProfileData | null>('/api/v1/auth/profile');
        if (active && profileResult.data) setProfile(profileResult.data);
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void restoreSession();
    return () => { active = false; };
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setMessage('Signing in…'); setIsError(false);
    const fields = Object.fromEntries(new FormData(form).entries());
    try {
      const session = await api<{ user?: MemberAuthUser; csrf_token?: string }>('/api/v1/auth/login', {
        method: 'POST', body: JSON.stringify({ login_id: fields.login_id, password: fields.password }),
      });
      if (!session.data.user || !session.data.csrf_token) throw new Error('Sign-in response was incomplete.');
      if (session.data.user.role !== 'member') {
        window.location.assign('/admin/');
        return;
      }
      setUser(session.data.user);
      setCsrfToken(session.data.csrf_token);
      await loadProfile();
      setMessage('Signed in to your member account.');
    } catch (cause) {
      setIsError(true);
      setMessage(cause instanceof Error ? cause.message : 'Sign-in failed.');
    }
  }


  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget).entries());
    setMessage('Saving your profile…'); setIsError(false);
    try {
      const result = await api<MemberProfileData>('/api/v1/auth/profile', {
        method: 'PUT',
        headers: { 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({
          display_name: fields.display_name,
          phone: fields.phone || null,
          academic_program: fields.academic_program || null,
          semester: fields.semester || null,
        }),
      });
      setProfile(result.data);
      setMessage('Your private profile was saved. It does not publish an entry in the member directory.');
    } catch (cause) {
      setIsError(true);
      setMessage(cause instanceof Error ? cause.message : 'Profile could not be saved.');
    }
  }


  async function signOut() {
    try {
      await api('/api/v1/auth/logout', { method: 'POST', headers: { 'X-CSRF-Token': csrfToken } });
    } catch { /* The server session may already have expired. */ }
    setUser(null); setCsrfToken(''); setProfile({ display_name: '', phone: '', academic_program: '', semester: '' });
    setMessage('You have signed out.'); setIsError(false);
  }

  return <div className="page-wrap"><div className="container member-portal">
    <SectionTitle eyebrow="Member account" title={user ? 'Your member profile' : 'Member sign in'}>
      Member accounts are created by a Super Administrator. Contact the society office to request access or a password update.
    </SectionTitle>
    {loading ? <LoadState error="" /> : user ? <>
      <div className="member-account-grid">
      <section className="form-card">
        <h2>Private profile</h2>
        <p className="muted">This information is not published to the public committee directory.</p>
        <form onSubmit={saveProfile}>
          <label className="field">User ID<input value={user.login_id} readOnly /></label>
          <label className="field">Display name<input name="display_name" value={profile.display_name} onChange={(event) => setProfile({ ...profile, display_name: event.target.value })} required minLength={2} maxLength={120} /></label>
          <label className="field">Phone<input name="phone" value={profile.phone || ''} onChange={(event) => setProfile({ ...profile, phone: event.target.value })} maxLength={40} /></label>
          <label className="field">Academic program<input name="academic_program" value={profile.academic_program || ''} onChange={(event) => setProfile({ ...profile, academic_program: event.target.value })} maxLength={120} /></label>
          <label className="field">Semester<input name="semester" value={profile.semester || ''} onChange={(event) => setProfile({ ...profile, semester: event.target.value })} maxLength={40} /></label>
          <button className="button button-dark" type="submit">Save profile</button>
          <FormMessage text={message} error={isError} />
        </form>
      </section>
      <aside className="form-card">
        <h2>Account access</h2>
        <p><strong>Role:</strong> Member</p>
        <p>Only a Super Administrator can change account passwords. Contact the society office if you need an update.</p>
        <button className="button button-outline-dark" type="button" onClick={signOut}>Sign out</button>
      </aside>
      </div>
      <MemberSupportTickets csrfToken={csrfToken} />
    </> : <div className="member-account-grid">
      <section className="form-card">
        <h2>Sign in</h2>
        <p className="muted">Self-signup is disabled. Your User ID and permanent password are provided by a Super Administrator.</p>
        <form onSubmit={signIn}>
          <TextField name="login_id" label="User ID" required autoComplete="username" maxLength={40} />
          <TextField name="password" label="Password" type="password" required autoComplete="current-password" maxLength={256} />
          <button className="button button-dark" type="submit">Sign in</button>
        </form>
        <FormMessage text={message} error={isError} />
      </section>
      <aside className="privacy-card"><h2>Account access</h2><p>Passwords are securely hashed. Account creation and password changes are managed by a Super Administrator.</p><Link className="text-link" to="/events">Explore public events →</Link></aside>
    </div>}
  </div></div>;
}

function NotFound() { return <div className="page-wrap container"><SectionTitle eyebrow="404" title="This page is not here">The page may have moved. Use the navigation to find what you need.</SectionTitle><Link className="button button-dark" to="/">Return home</Link></div>; }

function BackendAdminRedirect() {
  useEffect(() => {
    window.location.replace(apiUrl(`${window.location.pathname}${window.location.search}${window.location.hash}`));
  }, []);
  return <p className="page-wrap container" role="status">Opening the administration dashboard…</p>;
}

export default function App() {
  return <PublicSiteSettingsProvider><Shell><Routes>
    <Route path="/" element={<HomePage />} /><Route path="/about" element={<AboutPage />} /><Route path="/committee" element={<CommitteePage />} />
    <Route path="/events" element={<EventsPage />} /><Route path="/events/:slug" element={<EventDetailPage />} /><Route path="/gallery" element={<GalleryPage />} />
    <Route path="/news" element={<NewsPage />} /><Route path="/news/:slug" element={<NewsDetailPage />} /><Route path="/contact" element={<ContactPage />} />
    <Route path="/join" element={<JoinPage />} /><Route path="/member" element={<MemberPortalPage />} /><Route path="/technology" element={<Suspense fallback={<div className="page-wrap container" role="status">Loading technology directory?</div>}><TechnologyPage /></Suspense>} /><Route path="/admin/*" element={<BackendAdminRedirect />} /><Route path="*" element={<NotFound />} />
  </Routes></Shell></PublicSiteSettingsProvider>;
}

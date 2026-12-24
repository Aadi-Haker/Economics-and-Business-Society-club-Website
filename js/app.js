// Published records keep the standalone preview useful when no API server is available.
const eventsData = [{
  slug: 'shark-tank-4890b7c6',
  title: 'Shark Tank',
  description: 'Shark Tank (2082/83): A business pitch competition that provides students with a platform to present their innovative business ideas and entrepreneurial concepts to a panel of experienced judges. It encourages creativity, critical thinking, business skills, and helps students gain valuable feedback and exposure to the startup ecosystem.',
  starts_at: '2026-11-22T20:49:00',
  event_category: 'General',
  date: 'November 22, 2026',
  time: '8:49 PM',
  location: 'ccrc',
  category: 'past',
  image: 'assets/shark%20tank.jpeg',
  registration_open: true,
  remaining_capacity: null
}];

// Keep this manifest in sync with assets/members; static pages cannot enumerate asset folders.
const membersData = [
  { name: "Adhya Giri", role: "President", image: "assets/members/president.jpeg" },
  { name: "Bishowsan Shahi", role: "Club Executive Director", image: "assets/members/executive director.jpeg" },
  // { name: "Ambika Sah", role: "Vice President", image: "assets/members/vice president.jpeg" },
  { name: "Deepshika Giree", role: "Vice President", image: "assets/members/vice president(2).jpeg" },
  { name: "Adarsha Pant", role: "Secretary", image: "assets/members/secretary.jpeg" },
  { name: "Alisha Khadka", role: "Treasurer", image: "assets/members/treasure.jpeg" },
  // { name: "Preeti Yadav", role: "Executive Head", image: "assets/members/executive head.jpeg" },
  { name: "Kishan Yadav", role: "Program Incharge", image: "assets/members/program incharge.jpeg" },
  { name: "Aryan Jayswal", role: "Coordinator", image: "assets/members/coordinator.jpeg" },
  { name: "Yash Sharma", role: "IT Head", image: "assets/members/it head.jpeg" },
  { name: "Ashutosh Khatri", role: "IT Head", image: "assets/members/it head(2).jpeg" },
  { name: "Jenisha Neupane", role: "Content Creator", image: "assets/members/jenisha.jpeg" },
  // { name: "Ezra Kalikote", role: "Content Creator", image: "assets/members/content creator.jpeg" },
  { name: "Rocky Jaiswal", role: "Content Creator", image: "assets/members/content creator(2).jpeg" },
  { name: "Ankush Kr. Singh", role: "Communication Incharge", image: "assets/members/communication incharge.jpeg" },
  // { name: "Arpit Karki", role: "Advisor", image: "assets/members/advisor.jpeg" }
];
const standaloneMembersData = membersData.map(member => ({ ...member }));

const previewGalleryFiles = [
  "WhatsApp Image 2026-12-19 at 1.37.17 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.18 PM (1).jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.18 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.21 PM (1).jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.21 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.22 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.23 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.25 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.26 PM (1).jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.26 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.28 PM (1).jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.28 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.30 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.31 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.33 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.34 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.35 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.37 PM (1).jpeg",
  "WhatsApp Image 2026-12-19 at 1.37.37 PM.jpeg",
  "WhatsApp Image 2026-12-19 at 1.38.31 PM.jpeg"
];
const galleryData = previewGalleryFiles.map((file, index) => ({
  type: 'photo',
  title: `Shark Tank event moment ${index + 1}`,
  category: 'shark-tank-4890b7c6',
  url: encodeURI(`assets/Events/${file}`)
}));
const announcementsData = [];
let activeGalleryType = 'all';
let galleryTotal = galleryData.length;
let announcementsTotal = 0;
let activeMemberYear = 2083;
let homeMembersData = [...membersData];
let memberLoadSequence = 0;
const previewSubmissions = [];
let newsSearchTimer;
let gallerySearchTimer;
let activeEventDetailSlug = '';
let eventGalleryData = [];
let eventGalleryTotal = 0;
let eventGalleryLoadSequence = 0;

const technologyCategories = [
  "Frontend Technologies",
  "Backend Programming Languages",
  "Databases & Query Languages",
  "Web Servers & Reverse Proxies",
  "API Data Formats, Styling & Scripting Helpers",
  "DevOps, Containers, IaC & Automation"
];

const technologyData = [
  ["HTML", "Frontend Technologies", "The semantic markup language used to structure web documents.", "Accessible page structure, forms, and embedded media.", "CSS, JavaScript", "https://developer.mozilla.org/en-US/docs/Web/HTML", "Beginner"],
  ["CSS", "Frontend Technologies", "A styling language for layout, typography, color, and responsive presentation.", "Responsive interfaces, design systems, and animation.", "HTML, Sass", "https://developer.mozilla.org/en-US/docs/Web/CSS", "Beginner"],
  ["JavaScript", "Frontend Technologies", "A programming language supported by browsers and many server runtimes.", "Interactive web interfaces and application logic.", "HTML, TypeScript, Node.js", "https://developer.mozilla.org/en-US/docs/Web/JavaScript", "Beginner"],
  ["TypeScript", "Frontend Technologies", "JavaScript with a static type system that helps catch errors during development.", "Large browser applications and shared typed contracts.", "JavaScript, React", "https://www.typescriptlang.org/docs/", "Intermediate"],
  ["WebAssembly (Wasm)", "Frontend Technologies", "A portable binary instruction format designed to run efficiently in browsers and other runtimes.", "Compute-intensive browser modules and portable components.", "JavaScript, Rust, C++", "https://webassembly.org/", "Advanced"],
  ["JavaScript / Node.js", "Backend Programming Languages", "JavaScript executed on a server with the Node.js runtime and its package ecosystem.", "Network services, APIs, and JavaScript-based tooling.", "TypeScript, npm", "https://nodejs.org/docs/latest/api/", "Intermediate"],
  ["TypeScript", "Backend Programming Languages", "Typed JavaScript compiled to JavaScript for server-side runtimes.", "Typed services and shared models across client and server.", "Node.js, JavaScript", "https://www.typescriptlang.org/docs/", "Intermediate"],
  ["Python", "Backend Programming Languages", "A general-purpose language with a readable syntax and broad ecosystem.", "Web APIs, automation, data analysis, and machine learning.", "FastAPI, SQLAlchemy", "https://docs.python.org/3/", "Beginner"],
  ["PHP", "Backend Programming Languages", "A server-side scripting language widely used for web development.", "Dynamic websites and server-rendered applications.", "Composer, Laravel", "https://www.php.net/docs.php", "Beginner"],
  ["Java", "Backend Programming Languages", "A strongly typed, object-oriented language running on the Java Virtual Machine.", "Enterprise services, Android applications, and large systems.", "JVM, Spring", "https://docs.oracle.com/en/java/", "Intermediate"],
  ["Ruby", "Backend Programming Languages", "A dynamic object-oriented language designed for developer productivity.", "Web applications and automation scripts.", "Rails, Bundler", "https://www.ruby-lang.org/en/documentation/", "Intermediate"],
  ["Go (Golang)", "Backend Programming Languages", "A compiled language designed for simple concurrency and efficient services.", "Network services, command-line tools, and cloud infrastructure.", "Docker, Kubernetes", "https://go.dev/doc/", "Intermediate"],
  ["Rust", "Backend Programming Languages", "A systems language focused on memory safety and predictable performance.", "Systems software, command-line tools, and WebAssembly modules.", "Cargo, WebAssembly", "https://doc.rust-lang.org/book/", "Advanced"],
  ["Kotlin", "Backend Programming Languages", "A concise, statically typed language that runs on the JVM and other platforms.", "JVM services, Android apps, and multiplatform software.", "Java, Gradle", "https://kotlinlang.org/docs/home.html", "Intermediate"],
  ["Scala", "Backend Programming Languages", "A JVM language combining object-oriented and functional programming.", "Data-intensive services and distributed processing.", "Java, Apache Spark", "https://docs.scala-lang.org/", "Advanced"],
  ["C#", "Backend Programming Languages", "A modern, statically typed language in the .NET ecosystem.", "Web APIs, desktop software, and cloud services.", ".NET, ASP.NET Core", "https://learn.microsoft.com/dotnet/csharp/", "Intermediate"],
  ["SQL", "Databases & Query Languages", "A standardized language for defining, querying, and updating relational data.", "Structured data queries, joins, and transactions.", "PostgreSQL, MySQL", "https://www.iso.org/standard/76583.html", "Beginner"],
  ["PostgreSQL", "Databases & Query Languages", "An open-source relational database with strong SQL support and extensibility.", "Transactional application data, analytics, and geospatial data.", "SQL, Redis", "https://www.postgresql.org/docs/", "Intermediate"],
  ["MySQL", "Databases & Query Languages", "A widely used relational database management system.", "Transactional websites and business applications.", "SQL, PHP", "https://dev.mysql.com/doc/", "Beginner"],
  ["SQLite", "Databases & Query Languages", "A compact, embedded relational database stored in a local file.", "Local-first apps, prototypes, and lightweight installations.", "SQL, PostgreSQL", "https://www.sqlite.org/docs.html", "Beginner"],
  ["Microsoft SQL Server", "Databases & Query Languages", "Microsoft's relational database platform for enterprise workloads.", "Business systems, reporting, and Microsoft-stack applications.", "T-SQL, C#", "https://learn.microsoft.com/sql/sql-server/", "Intermediate"],
  ["NoSQL: Document", "Databases & Query Languages", "A database model that stores flexible, self-contained document records.", "Content catalogs and evolving semi-structured records.", "MongoDB, JSON", "https://www.mongodb.com/resources/basics/databases/document-databases", "Intermediate"],
  ["NoSQL: Key-Value", "Databases & Query Languages", "A simple data model that maps unique keys to values.", "Caching, sessions, and fast lookups.", "Redis, DynamoDB", "https://redis.io/docs/latest/develop/data-types/", "Beginner"],
  ["NoSQL: Graph", "Databases & Query Languages", "A data model representing entities as nodes and relationships as edges.", "Connected data, recommendations, and relationship traversal.", "Neo4j, Cypher", "https://neo4j.com/docs/getting-started/", "Intermediate"],
  ["MongoDB", "Databases & Query Languages", "A document-oriented database that stores records in BSON format.", "Flexible document data and horizontally scalable workloads.", "BSON, JSON", "https://www.mongodb.com/docs/", "Intermediate"],
  ["Redis", "Databases & Query Languages", "An in-memory data store supporting multiple data structures.", "Caching, queues, rate limits, and ephemeral state.", "Key-Value, SQL", "https://redis.io/docs/latest/", "Intermediate"],
  ["Cassandra", "Databases & Query Languages", "A distributed wide-column database built for high availability at scale.", "Large write-heavy datasets distributed across nodes.", "CQL, NoSQL", "https://cassandra.apache.org/doc/latest/", "Advanced"],
  ["Neo4j", "Databases & Query Languages", "A graph database for storing and querying connected data.", "Knowledge graphs, fraud analysis, and recommendations.", "Cypher, NoSQL: Graph", "https://neo4j.com/docs/", "Intermediate"],
  ["JSON", "Databases & Query Languages", "A text format for representing structured data as objects and arrays.", "Data interchange, configuration, and document storage.", "JavaScript, APIs", "https://www.json.org/", "Beginner"],
  ["BSON", "Databases & Query Languages", "A binary-encoded serialization format designed to extend JSON-like documents.", "MongoDB document storage and typed values.", "MongoDB, JSON", "https://bsonspec.org/spec.html", "Intermediate"],
  ["Cypher", "Databases & Query Languages", "A declarative query language for expressing graph patterns and operations.", "Reading and updating graph data in Neo4j.", "Neo4j, NoSQL: Graph", "https://neo4j.com/docs/cypher-manual/current/", "Intermediate"],
  ["Nginx", "Web Servers & Reverse Proxies", "A web server and reverse proxy known for efficient connection handling.", "TLS termination, static assets, and proxying API traffic.", "Docker, HTTP", "https://nginx.org/en/docs/", "Intermediate"],
  ["Apache HTTP Server", "Web Servers & Reverse Proxies", "A modular open-source web server with a long-standing ecosystem.", "Hosting websites and configuring server-side routing.", "HTTP, PHP", "https://httpd.apache.org/docs/", "Intermediate"],
  ["Caddy", "Web Servers & Reverse Proxies", "A web server with automatic HTTPS support and a simple configuration model.", "HTTPS-enabled sites and reverse-proxy deployments.", "TLS, Docker", "https://caddyserver.com/docs/", "Beginner"],
  ["Microsoft IIS", "Web Servers & Reverse Proxies", "A web server and application platform for Windows Server.", "Hosting ASP.NET and Windows-based web services.", "Windows Server, C#", "https://learn.microsoft.com/iis/", "Intermediate"],
  ["LiteSpeed", "Web Servers & Reverse Proxies", "A high-performance web server compatible with common Apache configurations.", "Web hosting and PHP application delivery.", "Apache HTTP Server, PHP", "https://docs.litespeedtech.com/", "Intermediate"],
  ["JSON", "API Data Formats, Styling & Scripting Helpers", "A lightweight text representation of structured values.", "Request and response bodies in REST APIs.", "REST, JavaScript", "https://www.json.org/", "Beginner"],
  ["XML", "API Data Formats, Styling & Scripting Helpers", "A tagged markup format for structured, extensible documents.", "Document exchange, feeds, and legacy service integrations.", "XSD, SOAP", "https://www.w3.org/XML/", "Intermediate"],
  ["GraphQL", "API Data Formats, Styling & Scripting Helpers", "A query language and runtime for APIs that return requested fields.", "Client-driven data selection across related resources.", "JSON, REST", "https://graphql.org/learn/", "Intermediate"],
  ["YAML", "API Data Formats, Styling & Scripting Helpers", "A human-readable data serialization format often used for configuration.", "Application configuration and infrastructure manifests.", "JSON, Docker Compose", "https://yaml.org/spec/1.2.2/", "Beginner"],
  ["Sass", "API Data Formats, Styling & Scripting Helpers", "A CSS preprocessor that adds variables, mixins, and other authoring features.", "Organizing large stylesheets before CSS compilation.", "CSS, SCSS", "https://sass-lang.com/documentation/", "Intermediate"],
  ["SCSS", "API Data Formats, Styling & Scripting Helpers", "The CSS-compatible syntax of Sass, supporting nested authoring features.", "Maintainable stylesheets that compile to standard CSS.", "Sass, CSS", "https://sass-lang.com/documentation/syntax/", "Intermediate"],
  ["Less", "API Data Formats, Styling & Scripting Helpers", "A CSS preprocessor that supports variables, mixins, and functions.", "Reusable style rules compiled into CSS.", "CSS, Sass", "https://lesscss.org/", "Intermediate"],
  ["PowerShell Scripting", "DevOps, Containers, IaC & Automation", "A cross-platform shell and scripting language with structured objects.", "Windows administration, deployment, and automation.", "Windows, YAML", "https://learn.microsoft.com/powershell/", "Intermediate"],
  ["Bash / Shell Scripting", "DevOps, Containers, IaC & Automation", "Shell languages used to automate command-line workflows on Unix-like systems.", "Build scripts, deployment tasks, and system administration.", "Linux, Docker", "https://www.gnu.org/software/bash/manual/", "Intermediate"],
  ["Dockerfile", "DevOps, Containers, IaC & Automation", "A declarative recipe for assembling a container image.", "Reproducible application packaging and deployment.", "Docker, Docker Compose", "https://docs.docker.com/reference/dockerfile/", "Intermediate"],
  ["HCL (Terraform)", "DevOps, Containers, IaC & Automation", "HashiCorp Configuration Language used to describe infrastructure as code.", "Provisioning repeatable cloud and platform resources.", "Terraform, YAML", "https://developer.hashicorp.com/terraform/language", "Advanced"],
  ["YAML (GitHub Actions)", "DevOps, Containers, IaC & Automation", "YAML workflow files that define automation jobs in GitHub Actions.", "Continuous integration, tests, and deployment workflows.", "GitHub Actions, Docker", "https://docs.github.com/actions", "Intermediate"],
  ["Kubernetes", "DevOps, Containers, IaC & Automation", "A platform for orchestrating containerized workloads across clusters.", "Service deployment, scaling, and workload management.", "Docker, YAML", "https://kubernetes.io/docs/home/", "Advanced"],
  ["Docker Compose", "DevOps, Containers, IaC & Automation", "A tool for defining and running multi-container applications.", "Local development stacks and composed services.", "Dockerfile, YAML", "https://docs.docker.com/compose/", "Beginner"]
].map(([name, category, description, useCase, related, docs, difficulty]) => ({ name, category, description, useCase, related, docs, difficulty }));

// Page Navigation
let lastRenderedLocation = null;

function navigateTo(pageId, { updateHistory = true } = {}) {
  const normalizedPageId = pageId === 'home-contact' ? 'home-contact' : pageId;
  const target = document.getElementById(normalizedPageId);
  const page = target?.closest('.page-section') || target;
  if (!page) return;
  document.querySelectorAll('.page-section').forEach(sec => sec.classList.remove('active'));
  if (page) page.classList.add('active');

  const activeNavPage = normalizedPageId === 'event-detail' ? 'events' : normalizedPageId === 'home-contact' ? 'home' : normalizedPageId;
  document.querySelectorAll('.nav-link').forEach(link => {
    link.classList.remove('active');
    if (link.dataset.page === activeNavPage) link.classList.add('active');
  });

  // Close mobile menu if open
  const mobileMenu = document.getElementById('mobile-menu');
  if (mobileMenu && !mobileMenu.classList.contains('hidden')) {
    mobileMenu.classList.add('hidden');
  }

  if (target && page && target !== page) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  else window.scrollTo({ top: 0, behavior: 'smooth' });

  const nextHash = `#${normalizedPageId}`;
  if (updateHistory && window.location.hash !== nextHash) {
    window.history.pushState({ standalonePage: normalizedPageId }, '', nextHash);
  }
  lastRenderedLocation = `${window.location.pathname}${window.location.hash}`;
}

function escapeHTML(value) {
  return String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[character]);
}

function renderHomeEvents() {
  const container = document.getElementById('home-events-grid');
  if (!container) return;
  const upcoming = eventsData.filter(item => item.category === 'upcoming').slice(0, 3);
  container.innerHTML = upcoming.length ? upcoming.map(item => `
    <article class="bg-white rounded-2xl p-6 shadow-sm border border-slate-100">
      <span class="text-xs font-bold text-amber-600 uppercase">${escapeHTML(item.date)}</span>
      <h3 class="text-lg font-bold text-slate-900 mt-1 mb-2">${escapeHTML(item.title)}</h3>
      <p class="text-sm text-slate-600 mb-4">${escapeHTML(item.location)} · ${escapeHTML(item.time)}</p>
      <button type="button" class="text-sm font-bold text-blue-800 hover:underline" data-open-events>View event details →</button>
    </article>
  `).join('') : '<p class="col-span-full py-8 text-center text-slate-600">No upcoming events have been announced.</p>';
  container.querySelectorAll('[data-open-events]').forEach(button => button.addEventListener('click', () => navigateTo('events')));
}

// Render Events
function renderEvents(filter = 'all') {
  const container = document.getElementById('events-grid');
  if (!container) return;
  const filtered = filter === 'all' ? eventsData : eventsData.filter(e => e.category === filter);

  container.innerHTML = filtered.length ? filtered.map(ev => {
    const isUpcoming = ev.category === 'upcoming';
    const isOngoing = ev.category === 'ongoing';
    const hasCapacity = ev.remaining_capacity === undefined || ev.remaining_capacity === null || ev.remaining_capacity > 0;
    const canRegister = (isUpcoming || isOngoing) && ev.registration_open && hasCapacity;
    return `
    <article class="standalone-event-card bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden hover:shadow-md transition flex flex-col">
      <div class="standalone-event-card-banner">
        <button type="button" class="standalone-event-image-button" data-open-event="${escapeHTML(getEventSlug(ev))}" aria-label="View details for ${escapeHTML(ev.title)}">
          <img src="${escapeHTML(ev.image || 'assets/group.jpeg')}" alt="${escapeHTML(ev.title)}" loading="lazy" decoding="async">
        </button>
        <span class="standalone-event-status ${isUpcoming ? 'upcoming' : isOngoing ? 'ongoing' : 'past'}">${isUpcoming ? 'Upcoming' : isOngoing ? 'Ongoing' : 'PAST'}</span>
      </div>
      <div class="standalone-event-card-body p-6 flex-1 flex flex-col">
        ${ev.event_category ? `<span class="card-kicker">${escapeHTML(ev.event_category)}</span>` : ''}
        ${isUpcoming || isOngoing ? `<div class="standalone-event-tags">
          <span class="standalone-event-tag">${isUpcoming ? 'Upcoming event' : 'Ongoing event'}</span>
          ${canRegister ? '<span class="standalone-event-tag open">Registration open</span>' : ''}
        </div>` : ''}
        <h2 class="standalone-event-card-title"><button type="button" data-open-event="${escapeHTML(getEventSlug(ev))}">${escapeHTML(ev.title)}</button></h2>
        <p class="standalone-event-description">${escapeHTML(ev.description)}</p>
        ${renderEventMetadata(ev)}
        ${getEventDuration(ev) ? `<p class="standalone-event-duration">Duration: ${escapeHTML(getEventDuration(ev))}</p>` : ''}
        <div class="standalone-event-actions">
          <button type="button" class="standalone-event-details-button" data-open-event="${escapeHTML(getEventSlug(ev))}">View event details <span aria-hidden="true">→</span></button>
          ${canRegister ? `<button type="button" class="standalone-event-register-button" data-register-event="${escapeHTML(getEventSlug(ev))}">Register Now <span aria-hidden="true">→</span></button>` : ev.category === 'upcoming' && ev.registration_open && !hasCapacity ? '<span class="standalone-registration-full">Registration is full.</span>' : ''}
          ${isUpcoming ? `<button type="button" class="standalone-event-membership-button" data-open-membership>Membership info</button>` : ''}
        </div>
      </div>
    </article>
  `;
  }).join('') : '<p class="col-span-full py-10 text-center text-slate-600">No events are available in this category.</p>';

  container.querySelectorAll('[data-open-event]').forEach(button => button.addEventListener('click', () => openEventDetail(button.dataset.openEvent)));
  container.querySelectorAll('[data-register-event]').forEach(button => button.addEventListener('click', () => openEventRegistration(button.dataset.registerEvent)));
  container.querySelectorAll('[data-open-membership]').forEach(button => button.addEventListener('click', () => navigateTo('join')));
}

function getEventSlug(event) {
  return String(event.slug || event.id);
}

function formatEventDate(event) {
  const date = new Date(event.starts_at || event.date || '');
  if (Number.isNaN(date.getTime())) return event.date || 'Date to be announced';
  return `${date.getUTCFullYear()}-${date.getUTCMonth() + 1}-${date.getUTCDate()}`;
}

function getEventDuration(event) {
  if (!event.ends_at) return '';
  const start = new Date(event.starts_at || event.date || '');
  const end = new Date(event.ends_at);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return '';
  const days = Math.max(1, Math.round((Date.UTC(end.getUTCFullYear(), end.getUTCMonth(), end.getUTCDate()) - Date.UTC(start.getUTCFullYear(), start.getUTCMonth(), start.getUTCDate())) / 86400000) + 1);
  return `${days} ${days === 1 ? 'day' : 'days'}`;
}

function renderEventMetadata(event) {
  return `<div class="standalone-event-metadata">
    <p><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#06a9c5" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"></rect><path d="M16 3v4M8 3v4M3 10h18"></path></svg><time datetime="${escapeHTML(event.starts_at || '')}">${escapeHTML(formatEventDate(event))}</time></p>
    <p><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#06a9c5" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 7v5l3 2"></path></svg><span>${escapeHTML(event.time || event.time_label || 'Time to be announced')}</span></p>
    <p><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#06a9c5" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"></path><circle cx="12" cy="10" r="2.5"></circle></svg><span>${escapeHTML(event.location)}</span></p>
  </div>`;
}

function getEventGallery(event) {
  const slug = getEventSlug(event).toLowerCase();
  return eventGalleryData.filter(item => ['photo', 'video'].includes(item.type) && String(item.category || '').toLowerCase() === slug);
}

function renderEventDetail(eventSlug) {
  const event = eventsData.find(item => getEventSlug(item) === String(eventSlug));
  const content = document.getElementById('event-detail-content');
  if (!event || !content) return;
  activeEventDetailSlug = String(eventSlug);

  const upcoming = event.category === 'upcoming';
  const ongoing = event.category === 'ongoing';
  const hasCapacity = event.remaining_capacity === undefined || event.remaining_capacity === null || event.remaining_capacity > 0;
  const canRegister = (upcoming || ongoing) && event.registration_open && hasCapacity;
  const eventMedia = getEventGallery(event);
  content.innerHTML = `
    <div class="standalone-event-detail-container">
      <a href="#events" class="standalone-event-back" data-back-to-events>← Back to Events</a>
      <div class="standalone-event-detail-tags">
        <span class="standalone-event-tag">${upcoming ? 'Upcoming event' : ongoing ? 'Ongoing event' : 'Past event'}</span>
        ${event.event_category ? `<span class="standalone-event-tag">${escapeHTML(event.event_category)}</span>` : ''}
        ${canRegister ? '<span class="standalone-event-tag open">Registration open</span>' : ''}
      </div>
      <h1 class="standalone-event-detail-title">${escapeHTML(event.title)}</h1>
      <div class="standalone-event-detail-banner">
        <img src="${escapeHTML(event.image || 'assets/group.jpeg')}" alt="${escapeHTML(event.title)} banner">
        <span class="standalone-event-status ${upcoming ? 'upcoming' : ongoing ? 'ongoing' : 'past'}">${upcoming ? 'Upcoming' : ongoing ? 'Ongoing' : 'Past'}</span>
      </div>
      <div class="standalone-event-detail-columns">
        <div class="standalone-event-detail-main">
          <section class="standalone-event-panel" aria-labelledby="event-about-heading">
            <span class="standalone-event-eyebrow">Event overview</span>
            <h2 id="event-about-heading">About the Event</h2>
            <p class="standalone-event-full-description">${escapeHTML(event.description || '')}</p>
          </section>
          <section class="standalone-event-panel" aria-labelledby="event-gallery-heading">
            <span class="standalone-event-eyebrow">Memories and moments</span>
            <h2 id="event-gallery-heading">Event Gallery</h2>
            ${eventMedia.length ? `<div class="standalone-event-gallery">${eventMedia.map(media => `<figure>${media.type === 'video' ? `<video controls preload="metadata"${media.thumbnail_url ? ` poster="${escapeHTML(media.thumbnail_url)}"` : ''} src="${escapeHTML(media.url)}" aria-label="${escapeHTML(media.title)}"></video>` : `<img src="${escapeHTML(media.url)}" alt="${escapeHTML(media.title)}" loading="lazy">`}<figcaption>${escapeHTML(media.title)}</figcaption></figure>`).join('')}</div>${eventGalleryData.length < eventGalleryTotal ? '<button type="button" class="standalone-event-gallery-more" data-load-event-gallery>Load more event media</button>' : ''}` : '<p class="standalone-event-gallery-empty">Event photos and videos will appear here when they are added to the gallery under this event’s name.</p>'}
          </section>
        </div>
        <aside class="standalone-event-details-panel" aria-labelledby="event-details-heading">
          <span class="standalone-event-eyebrow">Plan your visit</span>
          <h2 id="event-details-heading">Event Details</h2>
          ${renderEventMetadata(event)}
          ${getEventDuration(event) ? `<p class="standalone-event-duration">Duration: ${escapeHTML(getEventDuration(event))}</p>` : ''}
          ${event.remaining_capacity !== undefined && event.remaining_capacity !== null && upcoming ? `<p class="standalone-event-capacity">${Number(event.remaining_capacity)} spaces remaining</p>` : ''}
          ${canRegister ? `<button type="button" class="standalone-event-register-button detail-register-button" data-register-event="${escapeHTML(getEventSlug(event))}">Register Now <span aria-hidden="true">→</span></button>` : upcoming ? `<p class="standalone-registration-full">${event.remaining_capacity === 0 ? 'Registration is full.' : 'Registration is currently closed.'}</p>` : ''}
        </aside>
      </div>
    </div>`;

  content.querySelector('[data-back-to-events]')?.addEventListener('click', event => {
    event.preventDefault();
    navigateTo('events');
  });
  content.querySelector('[data-register-event]')?.addEventListener('click', button => openEventRegistration(button.currentTarget.dataset.registerEvent));
  content.querySelector('[data-load-event-gallery]')?.addEventListener('click', event => {
    const button = event.currentTarget;
    button.disabled = true;
    loadEventGallery(eventSlug, true).finally(() => { button.disabled = false; });
  });
}

function openEventDetail(eventSlug) {
  eventGalleryLoadSequence += 1;
  eventGalleryData = [];
  eventGalleryTotal = 0;
  renderEventDetail(eventSlug);
  navigateTo('event-detail');
  loadEventGallery(eventSlug);
}

async function loadEventGallery(eventSlug, append = false) {
  const sequence = ++eventGalleryLoadSequence;
  const offset = append ? eventGalleryData.length : 0;
  if (!append) {
    eventGalleryData = [];
    eventGalleryTotal = 0;
  }
  const params = new URLSearchParams({ category: eventSlug, offset: String(offset), limit: '30' });
  try {
    const response = await requestApi(`/api/v1/gallery?${params}`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Event gallery media could not be loaded.');
    if (sequence !== eventGalleryLoadSequence || activeEventDetailSlug !== eventSlug) return;
    const records = (Array.isArray(result.data) ? result.data : []).map(item => ({
      type: item.type,
      title: item.title,
      description: item.description,
      category: item.category,
      url: item.media_url,
      thumbnail_url: item.thumbnail_url
    }));
    if (append) eventGalleryData.push(...records);
    else eventGalleryData = records;
    eventGalleryTotal = Number(result.pagination?.total) || 0;
    renderEventDetail(eventSlug);
  } catch (_) {
    if (sequence === eventGalleryLoadSequence && activeEventDetailSlug === eventSlug) {
      eventGalleryData = galleryData.filter(item => String(item.category || '').toLowerCase() === String(eventSlug).toLowerCase());
      eventGalleryTotal = eventGalleryData.length;
      renderEventDetail(eventSlug);
    }
  }
}

function openEventRegistration(eventSlug) {
  const selectedEvent = eventsData.find(item => getEventSlug(item) === String(eventSlug));
  const dialog = document.getElementById('event-registration-dialog');
  const title = document.getElementById('event-registration-title');
  const form = document.getElementById('event-registration-form');
  const message = document.getElementById('event-registration-message');
  if (!selectedEvent || !dialog || !title || !form || !message) return;

  title.textContent = `Register for ${selectedEvent.title}`;
  form.dataset.eventSlug = getEventSlug(selectedEvent);
  form.reset();
  resetEmailValidation(form);
  message.textContent = '';
  message.className = '';
  if (!dialog.open) dialog.showModal();
  document.getElementById('event-registration-name')?.focus();
}

// Return short, role-based details for the flip-card back panel.
function getMemberInfo(member) {
  if (member.biography) return member.biography;
  const details = {
    "President": "Sets the club vision, leads executive meetings, and represents CCRC EBS.",
    "Vice President": "Supports leadership priorities, plans activities, and coordinates member teams.",
    "Treasurer": "Manages budgets, financial records, reimbursements, and spending reports.",
    "Club Executive Director": "Aligns club programs, policies, and teams with strategic goals.",
    "Executive Head": "Oversees daily execution and helps teams deliver successful initiatives.",
    "Secretary": "Maintains minutes, records, correspondence, and official club documentation.",
    "Program Incharge": "Plans event schedules, coordinates speakers, and manages program logistics.",
    "Coordinator": "Connects members, tracks responsibilities, and keeps club activities moving.",
    "IT Head": "Maintains digital platforms, online updates, and technical support for the club.",
    "Content Creator": "Creates visuals, captions, announcements, and promotional content.",
    "Communication Incharge": "Manages messaging, outreach, and updates across club channels.",
    "Advisor": "Provides mentorship, guidance, and institutional support to the executive board."
  };

  if (member.name === "Ambika Sah") {
    return "Supports presidential priorities and helps coordinate cross-team initiatives.";
  }
  if (member.name === "Deepshika Giree") {
    return "Supports event planning, member coordination, and executive follow-through.";
  }
  if (member.name === "Yash Sharma") {
    return "Leads website and systems support, digital updates, and club technology.";
  }
  if (member.name === "Ashutosh Khatri") {
    return "Supports digital content, online platforms, and club technology operations.";
  }

  return details[member.role] || "Contributes to club planning, teamwork, and community initiatives.";
}

function toggleMemberFlip(card) {
  card.classList.toggle('is-flipped');
  card.setAttribute('aria-pressed', card.classList.contains('is-flipped') ? 'true' : 'false');
}

// Render Members
function renderMembers() {
  const search = (document.getElementById('member-search')?.value || '').toLowerCase();
  const roleSelect = document.getElementById('member-filter');
  const container = document.getElementById('members-grid');
  if (!container) return;

  if (roleSelect && roleSelect.options.length === 1) {
    const roles = [...new Set(membersData.map(member => member.role))];
    roleSelect.innerHTML += roles.map(role => `<option value="${escapeHTML(role)}">${escapeHTML(role)}</option>`).join('');
  }

  const roleFilter = roleSelect?.value || 'all';
  const filtered = membersData.filter(m => {
    const matchesSearch = m.name.toLowerCase().includes(search) || m.role.toLowerCase().includes(search);
    const matchesRole = roleFilter === 'all' || m.role === roleFilter;
    return matchesSearch && matchesRole;
  });

  container.innerHTML = filtered.length ? filtered.map(m => `
    <article class="member-card">
      <button type="button" class="member-flip" data-toggle-member-flip
              aria-pressed="false" aria-label="Show information about ${escapeHTML(m.name)}">
        <span class="member-flip-inner">
          <span class="member-face member-face--front">
            <img src="${escapeHTML(encodeURI(m.image))}" alt="Portrait of ${escapeHTML(m.name)}" loading="lazy" decoding="async">
          </span>
          <span class="member-face member-face--back">
            <strong>${escapeHTML(m.name)}</strong>
            <em>${escapeHTML(m.role)}</em>
            <small>${escapeHTML(getMemberInfo(m))}</small>
            <span class="member-back-hint">Click to return</span>
          </span>
        </span>
      </button>
      <span class="member-badge">CCRC EBS</span>
      <h2 class="member-name">${escapeHTML(m.name)}</h2>
      <p class="member-role">${escapeHTML(m.role)}</p>
    </article>
  `).join('') : '<p class="member-empty">No members match your search.</p>';
  container.querySelectorAll('[data-toggle-member-flip]').forEach(button => {
    button.addEventListener('click', () => toggleMemberFlip(button));
  });
}

function renderHomeMembers() {
  const container = document.getElementById('home-members-grid');
  if (!container) return;

  container.innerHTML = (homeMembersData || membersData).slice(0, 5).map(m => `
    <article class="home-member-card">
      <button type="button" class="home-member-flip" data-toggle-member-flip
              aria-pressed="false" aria-label="Show information about ${escapeHTML(m.name)}">
        <span class="home-member-flip-inner">
          <span class="home-member-face home-member-face--front">
            <img src="${escapeHTML(encodeURI(m.image))}" alt="Portrait of ${escapeHTML(m.name)}" loading="lazy" decoding="async">
          </span>
          <span class="home-member-face home-member-face--back">
            <strong>${escapeHTML(m.name)}</strong>
            <em>${escapeHTML(m.role)}</em>
            <small>${escapeHTML(getMemberInfo(m))}</small>
            <span class="home-member-back-hint">Click to return</span>
          </span>
        </span>
      </button>
      <h3 class="home-member-name">${escapeHTML(m.name)}</h3>
      <p class="home-member-role">${escapeHTML(m.role)}</p>
    </article>
  `).join('');
  container.querySelectorAll('[data-toggle-member-flip]').forEach(button => {
    button.addEventListener('click', () => toggleMemberFlip(button));
  });
}

// Render Gallery
function renderGallery(filter = 'all') {
  const container = document.getElementById('gallery-grid');
  if (!container) return;
  activeGalleryType = filter;
  const search = (document.getElementById('gallery-search')?.value || '').trim().toLowerCase();
  const category = document.getElementById('gallery-category-filter')?.value || 'all';
  const filtered = galleryData.filter(item => {
    const matchesType = filter === 'all' || item.type === filter;
    const matchesCategory = category === 'all' || item.category === category;
    const matchesSearch = `${item.title} ${item.description || ''} ${item.category || ''}`.toLowerCase().includes(search);
    return matchesType && matchesCategory && matchesSearch;
  });

  container.replaceChildren();
  filtered.forEach(item => {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'group relative rounded-2xl overflow-hidden shadow-sm cursor-pointer bg-slate-900 h-64 text-left';
    card.setAttribute('aria-label', `View ${item.title}`);
    card.addEventListener('click', () => openLightbox(item.type, item.url, item.title));

    const image = document.createElement('img');
    image.src = item.type === 'photo' ? item.url : (item.thumbnail_url || 'assets/group.jpeg');
    image.alt = item.title;
    image.loading = 'lazy';
    image.className = 'w-full h-full object-cover group-hover:scale-105 transition duration-300 opacity-90';

    const caption = document.createElement('span');
    caption.className = 'absolute inset-x-0 bottom-0 bg-slate-950/80 p-5 text-white font-semibold';
    caption.textContent = item.type === 'video' ? `▶ ${item.title}` : item.title;
    card.append(image, caption);
    container.append(card);
  });
  if (!filtered.length) {
    const empty = document.createElement('p');
    empty.className = 'col-span-full py-10 text-center text-slate-600';
    empty.textContent = 'No approved media is available in this category yet.';
    container.append(empty);
  }
}

async function loadGallery(filter = activeGalleryType, append = false) {
  activeGalleryType = filter;
  const params = new URLSearchParams({ offset: append ? String(galleryData.length) : '0', limit: '30' });
  const search = document.getElementById('gallery-search')?.value.trim();
  const category = document.getElementById('gallery-category-filter')?.value;
  if (search) params.set('search', search);
  if (category && category !== 'all') params.set('category', category);
  if (filter !== 'all') params.set('type', filter);
  try {
    const response = await requestApi(`/api/v1/gallery?${params}`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Gallery media could not be loaded.');
    const records = result.data.map(item => ({
      type: item.type,
      title: item.title,
      description: item.description,
      category: item.category,
      url: item.media_url,
      thumbnail_url: item.thumbnail_url
    }));
    if (append) galleryData.push(...records);
    else galleryData.splice(0, galleryData.length, ...records);
    galleryTotal = result.pagination.total;
    document.getElementById('gallery-load-more')?.classList.toggle('hidden', galleryData.length >= galleryTotal);
    renderGallery(filter);
    if (activeEventDetailSlug && document.getElementById('event-detail')?.classList.contains('active')) {
      renderEventDetail(activeEventDetailSlug);
    }
  } catch (_) {
    renderGallery(filter);
  }
}

async function loadGalleryCategories() {
  try {
    const response = await requestApi('/api/v1/gallery/categories');
    if (!response.ok) return;
    const result = await response.json();
    const categoryFilter = document.getElementById('gallery-category-filter');
    const selected = categoryFilter.value;
    categoryFilter.replaceChildren(new Option('All categories', 'all'));
    result.data.forEach(name => categoryFilter.add(new Option(name, name)));
    categoryFilter.value = result.data.includes(selected) ? selected : 'all';
  } catch (_) {
    // Keep the all-categories filter usable if the public category list is unavailable.
  }
}

// Lightbox Modal
function openLightbox(type, src, title) {
  const modal = document.getElementById('lightbox-modal');
  const content = document.getElementById('lightbox-content');
  const caption = document.getElementById('lightbox-caption');

  content.replaceChildren();
  if (type === 'photo') {
    const image = document.createElement('img');
    image.src = src;
    image.alt = title;
    image.className = 'max-h-[75vh] mx-auto rounded-xl';
    content.append(image);
  } else {
    const video = document.createElement('video');
    video.src = src;
    video.controls = true;
    video.playsInline = true;
    video.className = 'max-h-[75vh] max-w-full mx-auto rounded-xl';
    video.setAttribute('aria-label', title);
    content.append(video);
  }
  caption.textContent = title;
  modal.classList.remove('hidden');
}

function closeLightbox() {
  const modal = document.getElementById('lightbox-modal');
  document.getElementById('lightbox-content').replaceChildren();
  modal.classList.add('hidden');
}

function createAnnouncementCard(item) {
  const article = document.createElement('article');
  article.className = 'rounded-2xl border border-slate-200 bg-slate-50 p-6 shadow-sm';
  const category = document.createElement('p');
  category.className = 'text-xs font-bold uppercase tracking-wide text-blue-800';
  category.textContent = `${item.category}${item.is_featured ? ' · Featured' : ''}`;
  const title = document.createElement('h3');
  title.className = 'mt-2 text-lg font-bold text-slate-900';
  title.textContent = item.title;
  const date = document.createElement('p');
  date.className = 'mt-2 text-xs text-slate-500';
  date.textContent = item.published_at ? new Date(item.published_at).toLocaleDateString() : '';
  const summary = document.createElement('p');
  summary.className = 'mt-3 text-sm text-slate-600';
  summary.textContent = item.summary || item.body;
  const details = document.createElement('details');
  details.className = 'mt-4 border-t border-slate-200 pt-3';
  const more = document.createElement('summary');
  more.className = 'cursor-pointer text-sm font-semibold text-blue-800';
  more.textContent = 'Read announcement';
  const body = document.createElement('p');
  body.className = 'mt-3 whitespace-pre-line text-sm text-slate-600';
  body.textContent = item.body;
  details.append(more, body);
  article.append(category, title, date, summary, details);
  return article;
}

function renderAnnouncements() {
  const container = document.getElementById('announcements-grid');
  if (!container) return;
  container.replaceChildren();
  announcementsData.slice(0, 3).forEach(item => container.append(createAnnouncementCard(item)));
  if (!announcementsData.length) {
    const empty = document.createElement('p');
    empty.className = 'col-span-full py-8 text-center text-slate-600';
    empty.textContent = 'No announcements have been published yet.';
    container.append(empty);
  }
}

function renderNews() {
  const container = document.getElementById('news-grid');
  if (!container) return;
  container.replaceChildren();
  announcementsData.forEach(item => container.append(createAnnouncementCard(item)));
  document.getElementById('news-count').textContent = `Showing ${announcementsData.length} of ${announcementsTotal} announcements`;
  document.getElementById('news-empty').classList.toggle('hidden', announcementsData.length > 0);
  document.getElementById('news-load-more').classList.toggle('hidden', announcementsData.length >= announcementsTotal);
}

async function loadAnnouncements(append = false) {
  const params = new URLSearchParams({ offset: append ? String(announcementsData.length) : '0', limit: '12' });
  const search = document.getElementById('news-search')?.value.trim();
  const category = document.getElementById('news-category-filter')?.value;
  if (search) params.set('search', search);
  if (category && category !== 'all') params.set('category', category);
  try {
    const response = await requestApi(`/api/v1/announcements?${params}`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Announcements could not be loaded.');
    if (append) announcementsData.push(...result.data);
    else announcementsData.splice(0, announcementsData.length, ...result.data);
    announcementsTotal = result.pagination.total;
    renderAnnouncements();
    renderNews();
  } catch (_) {
    renderAnnouncements();
    renderNews();
  }
}

async function loadAnnouncementCategories() {
  try {
    const response = await requestApi('/api/v1/announcements/categories');
    if (!response.ok) return;
    const result = await response.json();
    const categoryFilter = document.getElementById('news-category-filter');
    result.data.forEach(name => categoryFilter.add(new Option(name, name)));
  } catch (_) {
    // Keep the all-categories filter usable if the public category list is unavailable.
  }
}

async function openAnnouncementDetail(slug) {
  const content = document.getElementById('announcement-detail-content');
  if (!content) return;
  content.textContent = 'Loading announcement…';
  content.setAttribute('aria-busy', 'true');
  navigateTo('announcement-detail');
  try {
    const response = await requestApi(`/api/v1/announcements/${encodeURIComponent(slug)}`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok || !result.data || typeof result.data.title !== 'string') {
      throw new Error('Announcement could not be loaded.');
    }
    const article = createAnnouncementCard(result.data);
    const details = article.querySelector('details');
    if (details) details.open = true;
    content.replaceChildren(article);
  } catch (_) {
    content.textContent = 'This announcement is unavailable. Please return to News and try again later.';
  } finally {
    content.setAttribute('aria-busy', 'false');
  }
}

// Forms Handling
async function submitJson(path, payload) {
  if (!(await ensureApiAvailable())) return savePreviewSubmission(path);
  let response;
  try {
    response = await requestApi(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  } catch (error) {
    if (error instanceof TypeError) return savePreviewSubmission(path);
    throw error;
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = result.detail;
    const validation = Array.isArray(detail) ? detail[0] : null;
    const message = typeof detail === 'string'
      ? detail
      : detail?.message || validation?.msg?.replace(/^Value error,\s*/, '') || 'The request could not be saved. Please try again later.';
    const error = new Error(message);
    error.field = detail?.field || validation?.loc?.at(-1);
    error.status = response.status;
    throw error;
  }
  return result;
}

function displayFormMessage(element, message, success) {
  element.textContent = message;
  element.classList.remove('hidden', 'text-green-700', 'text-red-700', 'bg-green-50');
  element.classList.add(success ? 'text-green-700' : 'text-red-700');
  if (success) {
    element.classList.add('bg-green-50');
    element.style.setProperty('color', '#000', 'important');
  } else {
    element.style.removeProperty('color');
  }
}

function showEmailValidation(input, reveal = false) {
  if (reveal) input.dataset.emailTouched = 'true';
  if (input.dataset.emailTouched !== 'true') return !input.value.trim() || !isEmailSyntaxValid(input.value);
  const invalid = !input.value.trim() || !isEmailSyntaxValid(input.value);
  const error = document.querySelector(`[data-email-error-for="${input.id}"]`);
  input.setAttribute('aria-invalid', invalid ? 'true' : 'false');
  input.setCustomValidity(invalid ? 'Please enter a valid email address.' : '');
  error?.classList.toggle('hidden', !invalid);
  return invalid;
}

function isEmailSyntaxValid(value) {
  const input = document.createElement('input');
  input.type = 'email';
  input.value = String(value || '').trim();
  return !!input.value && input.validity.valid;
}

function resetEmailValidation(form) {
  form.querySelectorAll('input[type="email"]').forEach(input => {
    delete input.dataset.emailTouched;
    input.setCustomValidity('');
    input.removeAttribute('aria-invalid');
    document.querySelector(`[data-email-error-for="${input.id}"]`)?.classList.add('hidden');
  });
}

function initializeEmailValidation() {
  document.querySelectorAll('input[type="email"]').forEach(input => {
    input.addEventListener('input', () => showEmailValidation(input));
    input.addEventListener('blur', () => showEmailValidation(input, true));
    input.addEventListener('invalid', event => {
      event.preventDefault();
      showEmailValidation(input, true);
    });
  });
}

async function handleFullJoin(e) {
  e.preventDefault();
  const msg = document.getElementById('full-join-msg');
  const button = e.target.querySelector('[type="submit"]');
  const formData = new FormData(e.target);
  const payload = Object.fromEntries(formData.entries());
  payload.privacy_agreement = formData.has('privacy_agreement');
  button.disabled = true;
  try {
    const result = await submitJson('/api/v1/applications', payload);
    displayFormMessage(msg, result.preview_only
      ? `Preview only: this application was not sent to CCRC EBS. Reference ID: ${result.data.application_id}.`
      : `Application stored successfully. Your reference ID is ${result.data.application_id}. Save it to check your application status.`, true);
    document.getElementById('application-track-id').value = result.data.application_id;
    document.getElementById('application-tracker').open = true;
    e.target.reset();
    resetEmailValidation(e.target);
  } catch (error) {
    displayFormMessage(msg, error.message, false);
  } finally {
    button.disabled = false;
  }
}

async function handleContactForm(e) {
  e.preventDefault();
  const form = e.currentTarget;
  const msg = form.querySelector('#contact-msg');
  const button = form.querySelector('[type="submit"]');
  form.querySelectorAll('[aria-invalid="true"]').forEach(control => control.removeAttribute('aria-invalid'));
  form.querySelectorAll('[data-field-error]').forEach(error => {
    error.textContent = '';
    error.classList.add('hidden');
  });
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.full_name = String(payload.full_name || '').trim();
  payload.email = String(payload.email || '').trim().toLowerCase();
  payload.subject = String(payload.subject || '').trim();
  payload.message = String(payload.message || '').trim();
  const errors = {};
  if (payload.full_name.length < 2) errors.full_name = 'Please enter a valid name.';
  if (!isEmailSyntaxValid(payload.email)) errors.email = 'Please enter a valid email address.';
  if (payload.subject.length < 3) errors.subject = 'Please enter a subject with at least 3 characters.';
  if (payload.message.length < 15) errors.message = 'Please enter a message with at least 15 characters.';
  Object.entries(errors).forEach(([field, message]) => showContactFieldError(form, field, message));
  if (Object.keys(errors).length) {
    displayFormMessage(msg, 'Please correct the highlighted fields and try again.', false);
    form.elements[Object.keys(errors)[0]].focus();
    return;
  }
  if (!payload.submit_token) {
    displayFormMessage(msg, 'Form protection is loading. Please wait a moment and try again.', false);
    return;
  }
  button.disabled = true;
  try {
    const result = await submitJson('/api/v1/contact', payload);
    displayFormMessage(msg, result.preview_only
      ? `Preview only: this message was not sent to CCRC EBS. Reference number: ${result.data.reference_id}.`
      : `Message stored. Your reference number is ${result.data.reference_id}.`, true);
    form.reset();
    resetEmailValidation(form);
    form.querySelectorAll('[aria-invalid="true"]').forEach(control => control.removeAttribute('aria-invalid'));
    form.querySelectorAll('[data-field-error]').forEach(error => error.classList.add('hidden'));
  } catch (error) {
    if (error.field && form.elements[error.field]) showContactFieldError(form, error.field, error.message);
    displayFormMessage(msg, error.field ? 'Please correct the highlighted fields and try again.' : error.message, false);
  } finally {
    button.disabled = false;
  }
}

function showContactFieldError(form, field, message) {
  const control = form.elements[field];
  const error = form.querySelector(`[data-field-error="${field}"]`);
  if (control) control.setAttribute('aria-invalid', 'true');
  if (error) {
    error.textContent = message;
    error.classList.remove('hidden');
  }
}

async function loadContactChallenge(form) {
  if (!(await ensureApiAvailable())) {
    form.elements.submit_token.value = 'standalone-preview';
    return;
  }
  const response = await requestApi('/api/v1/contact/challenge', { headers: { Accept: 'application/json' } });
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.data?.submit_token) throw new Error('Form protection is unavailable. Please refresh the page.');
  form.elements.submit_token.value = result.data.submit_token;
}

function initializeContactForm() {
  const form = document.getElementById('contact-form');
  if (!form) return;
  loadContactChallenge(form).catch(error => {
    const message = form.querySelector('#contact-msg');
    if (message) displayFormMessage(message, error.message, false);
  });
  form.querySelectorAll('input:not([type="hidden"]), textarea').forEach(control => {
    control.addEventListener('input', () => {
      control.removeAttribute('aria-invalid');
      const error = form.querySelector(`[data-field-error="${control.name}"]`);
      if (error) {
        error.textContent = '';
        error.classList.add('hidden');
      }
    });
  });
}

async function handleEventRegistration(e, eventSlug) {
  e.preventDefault();
  const form = e.currentTarget;
  const message = form.querySelector('[role="status"]');
  const button = form.querySelector('[type="submit"]');
  eventSlug = eventSlug || form.dataset.eventSlug;
  if (!eventSlug) {
    message.textContent = 'Select an event before submitting your registration.';
    message.classList.add('text-red-700');
    return;
  }
  message.classList.remove('text-green-700', 'text-red-700');
  button.disabled = true;
  try {
    const result = await submitJson(`/api/v1/events/${encodeURIComponent(eventSlug)}/register`, {
      full_name: form.elements.full_name.value,
      email: form.elements.email.value,
      class: form.elements.class.value.trim(),
      section: form.elements.section.value.trim(),
      stream: form.elements.stream.value,
      phone: form.elements.phone.value || null
    });
    message.textContent = result.preview_only
      ? `Preview only: this registration was not sent to CCRC EBS. Reference: ${result.data.reference_id}.`
      : `Registration confirmed. Your reference is ${result.data.reference_id}.`;
    message.classList.add('text-green-700');
    form.reset();
    resetEmailValidation(form);
  } catch (error) {
    message.textContent = error.message;
    message.classList.add('text-red-700');
  } finally {
    button.disabled = false;
  }
}

async function trackApplication() {
  const reference = document.getElementById('application-track-id').value.trim();
  const message = document.getElementById('application-track-msg');
  if (!reference) {
    displayFormMessage(message, 'Enter the application reference ID first.', false);
    return;
  }
  if (!(await ensureApiAvailable())) {
    const previewRecord = getPreviewSubmissions().find(item => item.reference_id === reference && item.type === 'application');
    displayFormMessage(message, previewRecord
      ? 'Preview only: this application was not sent to CCRC EBS.'
      : 'No matching local preview submission was found.', !!previewRecord);
    return;
  }
  try {
    const response = await requestApi(`/api/v1/applications/${encodeURIComponent(reference)}/status`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Application status could not be found.');
    displayFormMessage(message, `Application status: ${result.data.status}.`, true);
  } catch (error) {
    displayFormMessage(message, error.message, false);
  }
}

async function loadPublicContent() {
  try {
    const [eventsResponse, yearsResponse] = await Promise.all([
      requestApi('/api/v1/events?period=all&limit=100'),
      requestApi('/api/v1/member-years').catch(() => null)
    ]);
    if (!eventsResponse.ok) throw new Error('Public content could not be loaded');
    const eventsResult = await eventsResponse.json();
    const memberYears = yearsResponse?.ok ? (await yearsResponse.json()).data : null;
    activeMemberYear = Number(memberYears?.active_year) || 2083;
    const availableYears = Array.isArray(memberYears?.years) && memberYears.years.length
      ? memberYears.years.map(Number).filter(year => Number.isInteger(year))
      : [activeMemberYear];
    const yearSelect = document.getElementById('member-year-filter');
    if (yearSelect) {
      yearSelect.replaceChildren(...availableYears.sort((a, b) => b - a).map(year => {
        const option = document.createElement('option');
        option.value = String(year);
        option.textContent = `BS ${year}${year === activeMemberYear ? ' · Current' : ''}`;
        option.selected = year === activeMemberYear;
        return option;
      }));
    }
    const membersResponse = await requestApi(`/api/v1/members?limit=100&bs_year=${activeMemberYear}`);
    if (!membersResponse.ok) throw new Error('Member directory could not be loaded');
    const membersResult = await membersResponse.json();
    eventsData.splice(0, eventsData.length, ...eventsResult.data.map(item => {
      const start = new Date(item.starts_at);
      return {
        slug: item.slug,
        title: item.title,
        starts_at: item.starts_at,
        ends_at: item.ends_at,
        event_category: item.event_category,
        date: start.toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' }),
        time: item.time_label || start.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }),
        location: item.location,
        category: item.category,
        image: item.image_url || 'assets/group.jpeg',
        description: item.description,
        registration_open: item.registration_open,
        remaining_capacity: item.remaining_capacity
      };
    }));
    membersData.splice(0, membersData.length, ...membersResult.data.map(item => ({
      slug: item.slug,
      name: item.full_name,
      role: item.position,
      image: item.photo_url || 'assets/group.jpeg',
      biography: item.biography,
      academic_program: item.academic_program,
      semester: item.semester
    })));
    homeMembersData = [...membersData];
    const roleSelect = document.getElementById('member-filter');
    if (roleSelect?.options.length) roleSelect.replaceChildren(roleSelect.options[0].cloneNode(true));
    renderEvents('all');
    renderHomeEvents();
    renderMembers();
    renderHomeMembers();
    loadHomepageStats(document.querySelector('[data-home-stats]'), [
      { title: 'Committee members', metric: 'members' },
      { title: 'Upcoming events', metric: 'events' },
      { title: 'Gallery moments', metric: 'gallery' },
      { title: 'Society established', body: '2025', metric: 'manual' },
    ]);
    await Promise.all([loadGalleryCategories(), loadGallery('all'), loadAnnouncementCategories(), loadAnnouncements()]);
  } catch (_) {
    // Keep the original editorial content available if the API is unreachable.
    renderEvents('all');
    renderHomeEvents();
    renderMembers();
    renderHomeMembers();
    loadHomepageStats(document.querySelector('[data-home-stats]'), [
      { title: 'Committee members', metric: 'members' },
      { title: 'Upcoming events', metric: 'events' },
      { title: 'Gallery moments', metric: 'gallery' },
      { title: 'Society established', body: '2025', metric: 'manual' },
    ]);
    await Promise.all([loadGalleryCategories(), loadGallery('all'), loadAnnouncementCategories(), loadAnnouncements()]);
  }
  restorePublicDeepLink();
}

async function loadMembersForYear(year) {
  const sequence = ++memberLoadSequence;
  const container = document.getElementById('members-grid');
  if (container) container.innerHTML = '<p class="member-empty">Loading members…</p>';
  try {
    if (!(await ensureApiAvailable())) {
      membersData.splice(0, membersData.length, ...(year === 2083 ? standaloneMembersData.map(member => ({ ...member })) : []));
      renderMembers();
      return;
    }
    const response = await requestApi(`/api/v1/members?limit=100&bs_year=${encodeURIComponent(year)}`);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Member directory could not be loaded');
    if (sequence !== memberLoadSequence) return;
    membersData.splice(0, membersData.length, ...(result.data || []).map(item => ({
      slug: item.slug,
      name: item.full_name,
      role: item.position,
      image: item.photo_url || 'assets/group.jpeg',
      biography: item.biography,
      academic_program: item.academic_program,
      semester: item.semester
    })));
    const roleSelect = document.getElementById('member-filter');
    if (roleSelect?.options.length) roleSelect.replaceChildren(roleSelect.options[0].cloneNode(true));
    renderMembers();
  } catch (error) {
    if (sequence !== memberLoadSequence) return;
    if (container) container.innerHTML = `<p class="member-empty">${escapeHTML(error.message || 'Member directory could not be loaded.')}</p>`;
  }
}

function renderTechnologyHub() {
  const grid = document.getElementById('technology-grid');
  const categorySelect = document.getElementById('technology-category');
  const searchInput = document.getElementById('technology-search');
  const categories = document.getElementById('technology-categories');
  if (!grid || !categorySelect || !searchInput || !categories) return;

  const activeCategory = categorySelect.value;
  const query = searchInput.value.trim().toLowerCase();
  const filtered = technologyData.filter(technology => {
    const categoryMatches = activeCategory === 'all' || technology.category === activeCategory;
    const searchMatches = [technology.name, technology.category, technology.description, technology.useCase, technology.related]
      .join(' ').toLowerCase().includes(query);
    return categoryMatches && searchMatches;
  });

  document.getElementById('technology-count').textContent = `Showing ${filtered.length} of ${technologyData.length} technologies`;
  document.getElementById('technology-empty').classList.toggle('hidden', filtered.length > 0);
  grid.replaceChildren();
  filtered.forEach(technology => {
    const card = document.createElement('article');
    card.className = 'rounded-2xl border border-slate-200 bg-white p-6 shadow-sm';
    const category = document.createElement('p');
    category.className = 'text-xs font-bold uppercase tracking-wide text-blue-800';
    category.textContent = technology.category;
    const title = document.createElement('h2');
    title.className = 'mt-2 text-xl font-bold text-slate-900';
    title.textContent = technology.name;
    const difficulty = document.createElement('p');
    difficulty.className = 'mt-2 text-xs font-semibold text-slate-500';
    difficulty.textContent = `${technology.difficulty} level`;
    const description = document.createElement('p');
    description.className = 'mt-3 text-sm text-slate-600';
    description.textContent = technology.description;
    const details = document.createElement('details');
    details.className = 'mt-4 border-t border-slate-100 pt-4 text-sm';
    const summary = document.createElement('summary');
    summary.className = 'cursor-pointer font-semibold text-slate-800';
    summary.textContent = 'Use cases and related technologies';
    const useCase = document.createElement('p');
    useCase.className = 'mt-3 text-slate-600';
    useCase.textContent = `Common use: ${technology.useCase}`;
    const related = document.createElement('p');
    related.className = 'mt-2 text-slate-600';
    related.textContent = `Related: ${technology.related}`;
    const docs = document.createElement('a');
    docs.className = 'mt-3 inline-block font-semibold text-blue-800 underline';
    docs.href = technology.docs;
    docs.target = '_blank';
    docs.rel = 'noopener noreferrer';
    docs.textContent = 'Official documentation';
    details.append(summary, useCase, related, docs);
    card.append(category, title, difficulty, description, details);
    grid.append(card);
  });

  categories.replaceChildren();
  technologyCategories.forEach(categoryName => {
    const count = technologyData.filter(technology => technology.category === categoryName).length;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'rounded-full border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100';
    button.textContent = `${categoryName} · ${count}`;
    button.addEventListener('click', () => {
      categorySelect.value = categorySelect.value === categoryName ? 'all' : categoryName;
      renderTechnologyHub();
    });
    categories.append(button);
  });
}

function renderSiteContent(items) {
  document.querySelectorAll('[data-cms-section]').forEach(section => {
    const records = items.filter(item => item.section === section.dataset.cmsSection);
    const grid = section.querySelector('[data-cms-grid]');
    grid.replaceChildren();
    section.classList.toggle('hidden', records.length === 0);
    records.forEach(item => {
      const card = document.createElement('article');
      card.className = 'rounded-2xl border border-slate-200 bg-white p-6 shadow-sm';
      const kind = document.createElement('p');
      kind.className = 'text-xs font-bold uppercase tracking-wide text-blue-800';
      kind.textContent = item.content_type;
      const title = document.createElement('h3');
      title.className = 'mt-2 text-xl font-bold text-slate-900';
      title.textContent = item.title;
      const body = document.createElement('p');
      body.className = 'mt-3 whitespace-pre-line text-sm leading-7 text-slate-600';
      body.textContent = item.body;
      card.append(kind, title);
      if (item.image_url) {
        const image = document.createElement('img');
        image.className = 'mt-4 max-h-72 w-full rounded-xl object-cover';
        image.src = item.image_url;
        image.alt = item.title;
        image.loading = 'lazy';
        card.append(image);
      }
      card.append(body);
      grid.append(card);
    });
  });
}

async function loadSiteContent() {
  try {
    const response = await requestApi('/api/v1/site-content?limit=100', { headers: { Accept: 'application/json' } });
    if (!response.ok) throw new Error('Public site content is unavailable');
    const payload = await response.json();
    renderSiteContent(payload.data || []);
  } catch (_) {
    renderSiteContent([]);
  }
}

function safePublicDestination(value) {
  if (typeof value !== 'string' || /[\s\\\u0000-\u001f]/.test(value)) return null;
  if (/^#[A-Za-z][A-Za-z0-9_-]{0,80}$/.test(value)) return { href: value, internal: true };
  if (value.startsWith('/') && !value.startsWith('//')) return { href: value, internal: true };
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && !url.username && !url.password) return { href: url.href, internal: false };
  } catch (_) { /* Invalid links are omitted instead of inserted into the page. */ }
  return null;
}

function homepagePageId(url) {
  if (typeof url !== 'string') return null;
  const path = url.split(/[?#]/, 1)[0].replace(/\/$/, '') || '/';
  return ({ '/': 'home', '/home': 'home', '/about': 'about', '/events': 'events', '/committee': 'members', '/members': 'members', '/gallery': 'gallery', '/join': 'join', '/news': 'news', '/contact': 'home-contact', '/technology': 'technology' })[path] || null;
}

function pageIdFromPathname(pathname) {
  const path = pathname.replace(/\/+$/, '') || '/';
  if (path.startsWith('/events/')) return 'events';
  if (path.startsWith('/news/')) return 'news';
  return homepagePageId(path) || 'home';
}

function restorePublicDeepLink() {
  const parts = window.location.pathname.replace(/\/+$/, '').split('/').filter(Boolean);
  if (parts.length !== 2 || !['events', 'news'].includes(parts[0])) return;
  let slug;
  try {
    slug = decodeURIComponent(parts[1]);
  } catch (_) {
    return;
  }
  if (parts[0] === 'events') {
    if (eventsData.some(event => getEventSlug(event) === slug)) openEventDetail(slug);
    return;
  }
  openAnnouncementDetail(slug);
}

function setPublicAction(element, label, destination, className) {
  if (!element) return;
  const target = safePublicDestination(destination);
  if (!label || !target) { element.setAttribute('hidden', ''); return; }
  element.removeAttribute('hidden');
  if (className) element.className = className;
  const anchor = document.createElement('a');
  anchor.className = element.className;
  anchor.textContent = label;
  anchor.href = target.href;
  if (target.internal) {
    const pageId = target.href.startsWith('#') ? target.href.slice(1) : homepagePageId(target.href);
    if (pageId) anchor.addEventListener('click', event => { event.preventDefault(); navigateTo(pageId); });
  } else {
    anchor.target = '_blank'; anchor.rel = 'noopener noreferrer';
  }
  element.replaceWith(anchor);
}

function setHomeText(section, field, value) {
  const element = section.querySelector(`[data-home-field="${field}"]`);
  if (!element || typeof value !== 'string') return;
  if (field === 'body' && section.dataset.homeSection === 'patron') {
    const paragraphs = value.split(/\n\s*\n/).map(text => text.trim()).filter(Boolean).map(text => {
      const paragraph = document.createElement('p'); paragraph.textContent = text; return paragraph;
    });
    element.replaceChildren(...paragraphs);
  } else element.textContent = value;
}

function renderHomepageCards(section, cards) {
  const list = section.querySelector(`[data-home-cards="${section.dataset.homeSection}"]`);
  if (!list) return;
  list.replaceChildren();
  (Array.isArray(cards) ? cards : []).forEach(cardData => {
    if (section.dataset.homeSection === 'hero') {
      const proof = document.createElement('span');
      proof.append(document.createTextNode(cardData.title || ''));
      if (cardData.body) { const description = document.createElement('small'); description.textContent = cardData.body; proof.append(description); }
      list.append(proof);
      return;
    }
    const card = document.createElement('article');
    card.className = 'p-7 rounded-2xl bg-slate-50 border border-slate-100 hover:border-blue-200 transition';
    const imageTarget = section.dataset.homeSection === 'values' ? safePublicDestination(cardData.image_url) : null;
    if (imageTarget && !imageTarget.href.startsWith('#')) {
      const image = document.createElement('img');
      image.className = 'w-full h-48 object-cover rounded-xl mb-4';
      image.src = imageTarget.href;
      image.alt = typeof cardData.image_alt === 'string' ? cardData.image_alt : '';
      image.loading = 'lazy';
      card.append(image);
    }
    const title = document.createElement('h3'); title.className = 'text-lg font-bold text-slate-900 mb-2'; title.textContent = cardData.title || '';
    const body = document.createElement('p'); body.className = 'text-sm text-slate-600'; body.textContent = cardData.body || '';
    card.append(title, body); list.append(card);
  });
}

function createHomepageSection(key) {
  const section = document.createElement('section');
  section.dataset.homeSection = key;
  if (key === 'intro') {
    section.className = 'py-16 bg-white';
    const content = document.createElement('div'); content.className = 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center';
    [['eyebrow', 'text-blue-800 font-bold text-sm uppercase tracking-wider'], ['title', 'text-3xl font-extrabold text-slate-900 mt-2'], ['body', 'text-slate-600 max-w-3xl mx-auto mt-4']].forEach(([field, className]) => { const element = document.createElement(field === 'title' ? 'h2' : 'p'); element.className = className; element.dataset.homeField = field; content.append(element); });
    const action = document.createElement('button'); action.dataset.homeCta = 'primary'; action.className = 'text-blue-800 font-bold mt-4'; content.append(action);
    section.append(content);
  } else if (key === 'stats') {
    section.className = 'py-12 bg-blue-900 text-white';
    const copy = document.createElement('div'); copy.className = 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center mb-8';
    [['eyebrow', 'text-amber-300 font-bold text-sm uppercase tracking-wider'], ['title', 'text-3xl font-extrabold mt-2'], ['body', 'text-white/80 mt-3']].forEach(([field, className]) => { const element = document.createElement(field === 'title' ? 'h2' : 'p'); element.className = className; element.dataset.homeField = field; copy.append(element); });
    const list = document.createElement('div'); list.className = 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-2 md:grid-cols-4 gap-6 text-center'; list.dataset.homeStats = '';
    section.append(copy, list);
  } else if (key === 'gallery') {
    section.className = 'py-16 bg-white';
    const content = document.createElement('div'); content.className = 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8';
    [['eyebrow', 'text-blue-800 font-bold text-sm uppercase tracking-wider'], ['title', 'text-3xl font-extrabold text-slate-900 mt-2']].forEach(([field, className]) => { const element = document.createElement(field === 'title' ? 'h2' : 'p'); element.className = className; element.dataset.homeField = field; content.append(element); });
    const grid = document.createElement('div'); grid.className = 'grid grid-cols-1 md:grid-cols-3 gap-6 mt-6'; grid.dataset.homeGallery = '';
    const action = document.createElement('button'); action.dataset.homeCta = 'primary'; action.className = 'text-blue-800 font-bold mt-4';
    content.append(grid, action); section.append(content);
  }
  return section;
}

const homepageStatsCards = new WeakMap();
const homepageStatsRequests = new WeakMap();
const managedHomepageStats = new WeakSet();

function localApiUrl(path) {
  const configuredBase = window.EBS_API_URL || '';
  const isIdePreview = ['localhost', '127.0.0.1'].includes(window.location.hostname) && window.location.port === '63343';
  const base = configuredBase || (isIdePreview ? 'http://127.0.0.1:8000' : '');
  return `${base.replace(/\/+$/, '')}${path}`;
}

let apiAvailabilityPromise;

function ensureApiAvailable() {
  if (window.location.protocol === 'file:') return Promise.resolve(false);
  if (!apiAvailabilityPromise) {
    apiAvailabilityPromise = fetch(localApiUrl('/api/v1/health/live'), { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(response => response.ok ? response.json() : null)
      .then(payload => payload?.data?.status === 'ok')
      .catch(() => false);
  }
  return apiAvailabilityPromise;
}

async function requestApi(path, options = {}) {
  if (!(await ensureApiAvailable())) throw new TypeError('The public API is unavailable in this standalone preview.');
  return fetch(localApiUrl(path), options);
}

function getPreviewSubmissions() {
  try {
    const stored = JSON.parse(localStorage.getItem('ccrc-standalone-preview-submissions') || '[]');
    return Array.isArray(stored) ? stored : [...previewSubmissions];
  } catch (_) {
    return [...previewSubmissions];
  }
}

function savePreviewSubmission(path) {
  const type = path.includes('/applications') ? 'application' : path.includes('/events/') ? 'event-registration' : 'contact';
  const referenceId = `PREVIEW-${Date.now().toString(36).toUpperCase()}-${Math.random().toString(36).slice(2, 6).toUpperCase()}`;
  const submissions = [...getPreviewSubmissions(), { type, reference_id: referenceId, created_at: new Date().toISOString() }].slice(-20);
  previewSubmissions.push(submissions[submissions.length - 1]);
  try {
    localStorage.setItem('ccrc-standalone-preview-submissions', JSON.stringify(submissions));
  } catch (_) { /* The in-memory preview still works when browser storage is disabled. */ }
  return { data: { application_id: referenceId, reference_id: referenceId }, preview_only: true };
}

async function loadHomepageStats(container, cards, managed = false) {
  if (!container) return;
  if (managedHomepageStats.has(container) && !managed) return;
  if (managed) managedHomepageStats.add(container);
  const requestId = (homepageStatsRequests.get(container) || 0) + 1;
  homepageStatsRequests.set(container, requestId);
  homepageStatsCards.set(container, cards || []);
  const endpoints = ['/api/v1/members?limit=1', '/api/v1/events?limit=1&period=upcoming', '/api/v1/gallery?limit=1'];
  const totals = await Promise.all(endpoints.map(async path => {
    try { const response = await requestApi(path, { cache: 'no-store', headers: { Accept: 'application/json' } }); if (!response.ok) return null; const payload = await response.json(); return Number.isFinite(payload.pagination?.total) ? payload.pagination : null; }
    catch (_) { return null; }
  }));
  if (homepageStatsRequests.get(container) !== requestId) return;
  container.replaceChildren();
  const withPlus = pagination => pagination ? pagination.total_label || `${pagination.total}+` : '—';
  const liveValues = {
    members: totals[0] ? withPlus(totals[0]) : `${membersData.length}+`,
    events: Number.isFinite(totals[1]?.total) ? String(totals[1].total) : String(eventsData.filter(item => item.category === 'upcoming').length),
    gallery: totals[2] ? withPlus(totals[2]) : `${galleryData.length}+`,
  };
  (cards || []).forEach(item => {
    const metric = document.createElement('div');
    const value = document.createElement('strong'); value.className = 'block text-3xl font-extrabold';
    value.textContent = item.metric === 'manual' ? item.body || '—' : liveValues[item.metric] || '—';
    const label = document.createElement('span'); label.className = 'block mt-1 text-sm'; label.textContent = item.title === 'Published gallery moments' ? 'Gallery moments' : item.title || '';
    metric.append(value, label); container.append(metric);
  });
}

function refreshHomepageStats() {
  const container = document.querySelector('[data-home-stats]');
  const cards = container && homepageStatsCards.get(container);
  if (cards) loadHomepageStats(container, cards, managedHomepageStats.has(container));
}

function applyHomepageSettings(settings) {
  if (!settings.home_page_configured || !Array.isArray(settings.home_page?.sections)) return;
  const home = document.getElementById('home');
  if (!home) return;
  const sections = settings.home_page.sections.filter(section => section.key !== 'join');
  const configuredKeys = new Set(sections.map(section => section.key));
  home.querySelectorAll('[data-home-section]').forEach(element => {
    if (!configuredKeys.has(element.dataset.homeSection)) element.remove();
  });
  const orderedElements = [];
  [...sections].sort((a, b) => a.order - b.order).forEach(config => {
    let element = home.querySelector(`[data-home-section="${config.key}"]`);
    if (!element) { element = createHomepageSection(config.key); home.append(element); }
    element.hidden = config.visible === false;
    element.dataset.homeLayout = config.layout || 'standard';
    element.classList.toggle('homepage-layout-centered', config.layout === 'centered');
    element.classList.toggle('homepage-layout-split', config.layout === 'split');
    ['eyebrow', 'title', 'body', 'primary_cta_label'].forEach(field => setHomeText(element, field, config[field] || ''));
    if (config.key === 'hero') {
      const image = safePublicDestination(config.image_url);
      if (image && image.href.startsWith('/')) element.style.backgroundImage = `url(${JSON.stringify(new URL(image.href, location.origin).href).slice(1, -1)})`;
      else if (image) element.style.backgroundImage = `url(${JSON.stringify(image.href).slice(1, -1)})`;
      else element.style.backgroundImage = 'none';
    }
    const patronImage = element.querySelector('[data-home-image="patron"]');
    if (patronImage) {
      const image = safePublicDestination(config.image_url);
      if (image) { patronImage.src = image.href; patronImage.alt = config.image_alt || ''; patronImage.hidden = false; }
      else patronImage.hidden = true;
    }
    if (!['hero', 'patron'].includes(config.key)) {
      let sectionImage = element.querySelector('[data-managed-section-image]');
      const image = safePublicDestination(config.image_url);
      if (image) {
        if (!sectionImage) {
          sectionImage = document.createElement('img');
          sectionImage.dataset.managedSectionImage = '';
          sectionImage.className = 'homepage-section-image w-full max-h-80 object-cover rounded-2xl my-6';
          sectionImage.loading = 'lazy';
          element.insertBefore(sectionImage, element.firstChild);
        }
        sectionImage.src = image.href;
        sectionImage.alt = config.image_alt || '';
        sectionImage.hidden = false;
      } else if (sectionImage) sectionImage.remove();
    }
    renderHomepageCards(element, config.cards);
    if (config.key === 'contact' && config.cards?.[0]) {
      const title = element.querySelector('[data-home-card-title="0"]'); if (title) title.textContent = config.cards[0].title || '';
      const body = element.querySelector('[data-home-card-body="0"]'); if (body) body.textContent = config.cards[0].body || '';
    }
    const primary = element.querySelector('[data-home-cta="primary"]');
    const secondary = element.querySelector('[data-home-cta="secondary"]');
    if (primary) setPublicAction(primary, config.primary_cta_label, config.primary_cta_url, primary.className);
    if (secondary) setPublicAction(secondary, config.secondary_cta_label, config.secondary_cta_url, secondary.className);
    const stats = element.querySelector('[data-home-stats]');
    if (stats) loadHomepageStats(stats, config.cards, true);
    if (config.key === 'gallery') renderHomepageGallery(element.querySelector('[data-home-gallery]'));
    orderedElements.push(element);
  });
  orderedElements.forEach(element => home.append(element));
}

function renderHomepageGallery(container) {
  if (!container) return;
  renderHomepageGalleryPreview(container);
  requestApi('/api/v1/gallery?offset=0&limit=3', { headers: { Accept: 'application/json' } }).then(response => response.ok ? response.json() : null).then(payload => {
    if (!payload || !Array.isArray(payload.data)) return;
    container.replaceChildren();
    payload.data.forEach(item => {
      const url = safePublicDestination(item.media_url);
      if (!url) return;
      const card = document.createElement('article'); card.className = 'rounded-xl overflow-hidden border border-slate-200 bg-white';
      if (item.type === 'video') { const video = document.createElement('video'); video.src = url.href; video.controls = true; video.preload = 'metadata'; card.append(video); }
      else { const image = document.createElement('img'); image.src = url.href; image.alt = item.title || ''; image.loading = 'lazy'; image.className = 'w-full h-52 object-cover'; card.append(image); }
      const title = document.createElement('p'); title.className = 'p-3 font-semibold'; title.textContent = item.title || ''; card.append(title); container.append(card);
    });
  }).catch(() => undefined);
}

function renderHomepageGalleryPreview(container) {
  if (!container) return;
  container.replaceChildren();
  galleryData.slice(0, 3).forEach(item => {
    const card = document.createElement('article'); card.className = 'rounded-xl overflow-hidden border border-slate-200 bg-white';
    const image = document.createElement('img'); image.src = item.url; image.alt = item.title; image.loading = 'lazy'; image.className = 'w-full h-52 object-cover';
    const title = document.createElement('p'); title.className = 'p-3 font-semibold'; title.textContent = item.title;
    card.append(image, title); container.append(card);
  });
}

function applyPublicNavigation(items) {
  const desktop = document.getElementById('desktop-site-navigation');
  const mobile = document.getElementById('mobile-menu');
  if (!desktop || !mobile || !Array.isArray(items)) return;
  desktop.replaceChildren(); mobile.replaceChildren();
  items.filter(item => item && item.visible && typeof item.label === 'string').forEach(item => {
    const target = safePublicDestination(item.url);
    if (!target) return;
    const createLink = (mobileLink) => {
      const link = document.createElement('a');
      link.textContent = item.label;
      link.href = target.href;
      link.className = mobileLink ? (target.href === '/join' ? 'nav-join block mt-3 text-center py-2.5 rounded-full bg-amber-500 text-slate-950 font-bold' : 'block py-2 text-slate-200 hover:text-amber-400 font-medium') : (target.href === '/join' ? 'nav-link nav-join hover:text-amber-400 transition' : 'nav-link hover:text-amber-400 transition');
      if (target.internal) {
        const pageId = target.href.startsWith('#') ? target.href.slice(1) : homepagePageId(target.href);
        if (pageId) {
          link.dataset.page = pageId;
          if (mobileLink) link.classList.add('nav-link');
          link.addEventListener('click', event => { event.preventDefault(); navigateTo(pageId); mobile.classList.add('hidden'); document.getElementById('mobile-menu-btn')?.setAttribute('aria-expanded', 'false'); });
        }
      } else { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
      return link;
    };
    desktop.append(createLink(false)); mobile.append(createLink(true));
  });
}

function applyFooterLinks(items) {
  const nav = document.getElementById('public-footer-navigation');
  if (!nav || !Array.isArray(items)) return;
  const heading = nav.querySelector('h2');
  nav.replaceChildren(...(heading ? [heading] : []));
  items.filter(item => item && item.visible && typeof item.label === 'string').forEach(item => {
    const target = safePublicDestination(item.url); if (!target) return;
    const link = document.createElement('a'); link.href = target.href; link.textContent = item.label;
    if (target.internal) {
      const pageId = target.href.startsWith('#') ? target.href.slice(1) : homepagePageId(target.href);
      if (pageId) link.addEventListener('click', event => { event.preventDefault(); navigateTo(pageId); });
    } else { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
    nav.append(link);
  });
}

async function loadPublicSiteSettings() {
  try {
    const preview = new URLSearchParams(location.search).get('preview') === 'homepage';
    let response = preview
      ? await requestApi('/api/v1/admin/public-homepage/preview', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      : await requestApi('/api/v1/site-settings', { headers: { Accept: 'application/json' } });
    if (!response.ok && preview) response = await requestApi('/api/v1/site-settings', { headers: { Accept: 'application/json' } });
    if (!response.ok) return;
    const payload = await response.json();
    const settings = payload.data || {};
    if (settings.site_name) {
      document.title = `${settings.site_name} | Official Website`;
      document.querySelectorAll('[data-site-setting="site_name"]').forEach(element => { element.textContent = settings.site_name; });
    }
    ['site_tagline', 'contact_address', 'footer_description', 'footer_navigation_heading', 'footer_contact_heading'].forEach(key => {
      const value = settings[key];
      if (typeof value === 'string') {
        document.querySelectorAll(`[data-site-setting="${key}"]`).forEach(element => { element.textContent = value; });
      }
    });
    ['contact_email', 'contact_phone', 'college_url'].forEach(key => {
      const value = settings[key];
      document.querySelectorAll(`[data-site-setting-link="${key}"]`).forEach(link => {
        if (typeof value !== 'string' || !value.trim()) {
          link.closest('#contact-email-entry, #contact-phone-entry, [data-footer-phone-row], .ebs-footer-contact-row')?.setAttribute('hidden', '');
          link.setAttribute('hidden', '');
          return;
        }
        link.removeAttribute('hidden');
        if (key === 'contact_email') { link.textContent = value; link.href = `mailto:${value}`; }
        else if (key === 'contact_phone') { link.textContent = value; link.href = `tel:${value.replace(/\s+/g, '')}`; }
        else { const target = safePublicDestination(value); if (target) { link.href = target.href; link.target = target.internal ? '_self' : '_blank'; link.rel = 'noopener noreferrer'; } else link.setAttribute('hidden', ''); }
      });
    });
    ['logo_url', 'college_logo_url'].forEach(key => {
      const value = safePublicDestination(settings[key]);
      if (!value) return;
      document.querySelectorAll(`[data-site-setting-image="${key}"]`).forEach(image => { image.src = value.href; });
    });
    ['facebook_url', 'instagram_url'].forEach(key => document.querySelectorAll(`[data-site-social="${key}"]`).forEach(link => {
      const target = safePublicDestination(settings[key]);
      if (target && !target.internal) { link.href = target.href; link.removeAttribute('hidden'); } else link.setAttribute('hidden', '');
    }));
    if (/^#[0-9a-f]{6}$/i.test(settings.primary_color || '')) document.documentElement.style.setProperty('--navy', settings.primary_color);
    if (/^#[0-9a-f]{6}$/i.test(settings.accent_color || '')) document.documentElement.style.setProperty('--gold', settings.accent_color);
    if (typeof settings.contact_email === 'string' && !settings.contact_email.trim()) document.getElementById('contact-email-entry')?.setAttribute('hidden', '');
    if (typeof settings.contact_phone === 'string' && !settings.contact_phone.trim()) document.getElementById('contact-phone-entry')?.setAttribute('hidden', '');
    const copyright = (settings.footer_copyright || '').replaceAll('{year}', String(new Date().getFullYear()));
    if (copyright) document.querySelectorAll('[data-site-setting="footer_copyright"]').forEach(element => { element.textContent = copyright; });
    const credit = document.querySelector('[data-site-credit]');
    if (credit) {
      if (settings.footer_credit_text) credit.textContent = settings.footer_credit_text; else credit.setAttribute('hidden', '');
      const target = safePublicDestination(settings.footer_credit_url);
      if (target) { credit.href = target.href; credit.target = target.internal ? '_self' : '_blank'; credit.rel = 'noopener noreferrer'; }
      else credit.setAttribute('hidden', '');
    }
    applyPublicNavigation(settings.navigation_items);
    applyFooterLinks(settings.footer_links);
    applyHomepageSettings(settings);
    if (settings.preview_mode) {
      let banner = document.getElementById('homepage-preview-banner');
      if (!banner) { banner = document.createElement('aside'); banner.id = 'homepage-preview-banner'; banner.className = 'fixed top-20 left-0 right-0 z-40 bg-amber-100 text-slate-900 text-center font-bold px-4 py-3 shadow'; banner.setAttribute('role', 'status'); document.body.prepend(banner); }
      banner.textContent = 'Draft preview — only signed-in website managers can view this unpublished version.';
    }
    if (typeof settings.contact_address === 'string' && !settings.contact_address.trim()) {
      document.getElementById('contact-address-entry')?.setAttribute('hidden', '');
    }
  } catch (_) {
    // Keep the static public contact details available when the settings API is offline.
  }
}

// Initialize on DOM load
document.addEventListener('DOMContentLoaded', () => {
  renderHomepageGalleryPreview(document.querySelector('[data-home-gallery]'));
  renderEvents('all');
  renderHomeEvents();
  renderMembers();
  renderHomeMembers();
  renderGallery('all');
  renderAnnouncements();
  renderTechnologyHub();
  loadPublicContent();
  loadSiteContent();
  loadPublicSiteSettings();
  window.setInterval(refreshHomepageStats, 30_000);
  window.addEventListener('focus', refreshHomepageStats);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') refreshHomepageStats();
  });

  document.addEventListener('click', event => {
    if (event.defaultPrevented) return;
    const clickedElement = event.target instanceof Element ? event.target : event.target.parentElement;
    const pageButton = clickedElement?.closest('[data-navigate-page]');
    if (pageButton) {
      event.preventDefault();
      navigateTo(pageButton.dataset.navigatePage);
      return;
    }
    const pageLink = clickedElement?.closest('a[href^="#"]');
    if (!pageLink) return;
    const pageId = pageLink.getAttribute('href').slice(1);
    const target = document.getElementById(pageId);
    const section = target?.closest('.page-section') || target;
    if (!section?.classList.contains('page-section')) return;
    event.preventDefault();
    navigateTo(pageId);
  });
  document.querySelectorAll('[data-event-filter]').forEach(button => {
    button.addEventListener('click', () => renderEvents(button.dataset.eventFilter));
  });
  document.querySelectorAll('[data-gallery-filter]').forEach(button => {
    button.addEventListener('click', () => loadGallery(button.dataset.galleryFilter));
  });
  document.getElementById('member-search')?.addEventListener('input', renderMembers);
  document.getElementById('member-filter')?.addEventListener('change', renderMembers);
  document.getElementById('contact-form')?.addEventListener('submit', handleContactForm);
  document.getElementById('membership-form')?.addEventListener('submit', handleFullJoin);
  document.getElementById('application-track-button')?.addEventListener('click', trackApplication);
  document.getElementById('lightbox-close')?.addEventListener('click', closeLightbox);

  document.getElementById('technology-search')?.addEventListener('input', renderTechnologyHub);
  document.getElementById('technology-category')?.addEventListener('change', renderTechnologyHub);
  document.getElementById('member-year-filter')?.addEventListener('change', event => {
    loadMembersForYear(Number(event.currentTarget.value));
  });
  document.getElementById('gallery-search')?.addEventListener('input', () => {
    window.clearTimeout(gallerySearchTimer);
    gallerySearchTimer = window.setTimeout(() => loadGallery(activeGalleryType), 250);
  });
  document.getElementById('gallery-category-filter')?.addEventListener('change', () => loadGallery(activeGalleryType));
  document.getElementById('gallery-load-more')?.addEventListener('click', () => loadGallery(activeGalleryType, true));
  document.getElementById('news-search')?.addEventListener('input', () => {
    window.clearTimeout(newsSearchTimer);
    newsSearchTimer = window.setTimeout(() => loadAnnouncements(), 250);
  });
  document.getElementById('news-category-filter')?.addEventListener('change', () => loadAnnouncements());
  document.getElementById('news-load-more')?.addEventListener('click', () => loadAnnouncements(true));

  document.getElementById('event-registration-close')?.addEventListener('click', () => {
    document.getElementById('event-registration-dialog')?.close();
  });
  document.getElementById('event-registration-dialog')?.addEventListener('click', event => {
    if (event.target === event.currentTarget) event.currentTarget.close();
  });
  document.getElementById('event-registration-form')?.addEventListener('submit', event => handleEventRegistration(event));
  initializeContactForm();
  initializeEmailValidation();

  const mobileBtn = document.getElementById('mobile-menu-btn');
  if (mobileBtn) {
    mobileBtn.addEventListener('click', () => {
      const menu = document.getElementById('mobile-menu');
      menu.classList.toggle('hidden');
      mobileBtn.setAttribute('aria-expanded', String(!menu.classList.contains('hidden')));
    });
  }

  const restoreHashRoute = () => {
    const currentLocation = `${window.location.pathname}${window.location.hash}`;
    if (currentLocation === lastRenderedLocation) return;
    const pageId = window.location.hash.slice(1) || pageIdFromPathname(window.location.pathname);
    navigateTo(document.getElementById(pageId) ? pageId : 'home', { updateHistory: false });
  };
  window.addEventListener('popstate', restoreHashRoute);
  window.addEventListener('hashchange', restoreHashRoute);
  restoreHashRoute();
});

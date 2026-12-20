# Public Homepage Audit and Manager Mapping

## Audited entry-page inventory

The production React landing page is `frontend/src/App.tsx` (`HomePage`, `SiteHeader`, and `Footer`). The project also retains a standalone root `index.html`/`js/app.js` implementation. Both now consume the same published homepage and allowlisted public-site settings API.

| Visible element | Managed controls | Data source / safety |
| --- | --- | --- |
| Header identity and navigation | Site name, logo URL/upload, ordered link labels/targets, visibility; responsive/mobile menu follows the same links | Public site settings; only root-relative or HTTPS links; external links open in a new tab |
| Hero | Eyebrow, heading, copy, background/section image and alt text, two CTA labels/targets, three proof-point cards | Homepage section `hero`; image upload uses generated media filename, signature/MIME/dimension validation |
| Introduction | Eyebrow, heading, copy, image, primary CTA | Homepage section `intro` |
| What we do / features | Eyebrow, heading, description, image, up to 8 cards with icon, title and description | Homepage section `values`; safe text rendering only |
| Statistics | Section text, image, and up to 8 labels with an explicit member/event/gallery live metric or manual-value source; unavailable live totals display as `—` | Homepage section `stats`; metric source is independent of card order and live values are not invented |
| Upcoming events | Section heading/eyebrow/image and CTA; event cards remain database-backed and are managed in Events | Homepage section `events` plus approved event API |
| News and announcements | Section heading/eyebrow/image and CTA; announcement cards remain managed in Announcements | Homepage section `news` plus approved announcement API |
| Patron message | Eyebrow, heading, multi-paragraph copy, portrait/image and alt text | Homepage section `patron`; text is rendered as text, not HTML |
| Member / leadership preview | Eyebrow, heading, copy, image and committee CTA; profiles/year membership remain managed in Members | Homepage section `members` plus public member API |
| Gallery preview | Eyebrow, heading, image and CTA; latest published photos/videos remain managed in Gallery | Homepage section `gallery` plus public gallery API |
| Join call-to-action | Eyebrow, heading, copy, image and CTA | Homepage section `join` |
| Contact block | Eyebrow, heading, copy, contact card title/body and CTA; email, phone, address, social links are public settings | Homepage section `contact` plus allowlisted public settings; submission storage/workflow remains in Contact |
| Footer | Site logo/name/tagline, description, ordered links, navigation/contact headings, email/phone/address, social/college destinations and logo, copyright, and credit text/destination | Allowlisted public settings; optional links are safely hidden when unset |

`standard`, `centered`, and `split` are the currently supported responsive layout variants; section order and visibility are saved with the content. Content blocks that are database-backed (events, announcements, members, gallery and contact submissions) are not duplicated into the homepage JSON.

## Authorization and publishing

- Both Admin and Super Administrator accounts with `site_content:manage` can edit and publish the supported homepage and public-only settings. Backend permission checks remain authoritative; hiding a dashboard control is not the security boundary.
- Save stores a private draft; the public settings API only returns the published value. Preview uses an authenticated, `private, no-store` endpoint. Publish writes the new public config immediately and records actor, timestamp, changed sections, and changed field names in the audit log.
- HTML/JavaScript is not accepted. Rich text, arbitrary layout code, hidden platform secrets, account/role administration, audit deletion, and other system-level actions are not part of this manager.
- Uploaded media is streamed and stored under generated names. JPEG/PNG/WebP are accepted, image decoding and dimensions remain safety-checked, and hosting volume, bandwidth, request-size, and proxy/CDN/serverless timeouts still apply.
- No schema migration was needed. Defaults preserve the existing public page until the first homepage publish. Invalid persisted homepage JSON falls back to safe defaults.

## Known scope limits

The manager supports fixed application-owned sections, not arbitrary page creation or a drag-anything builder. It does not provide scheduled publishing, approval chains, per-edit revision snapshots, comparisons, rollback history, a searchable media library, SEO controls, favicon changes, or full typography/spacing customization. Public content changes take effect after publish; no CDN cache invalidation integration is present.
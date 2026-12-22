"""Self-hosted email syntax, DNS and disposable-domain checks."""

import dns.exception
import dns.resolver
from disposable_email_domains import blocklist
from email_validator import EmailNotValidError, validate_email


class EmailDomainError(ValueError):
    pass


def validate_contact_email(value: str) -> str:
    """Validate contact address syntax and domain routing without mailbox guesses.

    DNS failures caused by timeouts or unavailable recursive resolvers use a
    syntax-only fallback so legitimate custom domains are not rejected merely
    because a transient DNS lookup failed.
    """
    try:
        normalized = validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise EmailDomainError("Please enter a valid email address.") from exc

    domain = normalized.rsplit("@", 1)[1].rstrip(".")
    if (
        domain in blocklist
        or domain in {"example.com", "example.net", "example.org", "localhost"}
        or domain.endswith((".example", ".invalid", ".localhost", ".test"))
    ):
        raise EmailDomainError("Please enter a valid email address.")

    resolver = dns.resolver.Resolver()
    resolver.timeout = 1.5
    resolver.lifetime = 3.0
    try:
        try:
            answers = resolver.resolve(domain, "MX")
            if not answers or all(str(answer.exchange) == "." for answer in answers):
                raise EmailDomainError("Please enter a valid email address.")
        except dns.resolver.NoAnswer:
            # RFC 5321 implicit-MX fallback: the domain itself may receive mail.
            try:
                resolver.resolve(domain, "A")
            except dns.resolver.NoAnswer:
                resolver.resolve(domain, "AAAA")
    except dns.resolver.NXDOMAIN:
        raise EmailDomainError("Please enter a valid email address.") from None
    except dns.resolver.NoAnswer:
        raise EmailDomainError("Please enter a valid email address.") from None
    except (dns.exception.Timeout, dns.resolver.NoNameservers, OSError):
        # Syntax and disposable-domain checks remain useful during DNS outages;
        # DNS cannot prove that a particular mailbox exists in any case.
        pass

    return normalized

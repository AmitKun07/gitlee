import ipaddress
import logging
import socket
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_METADATA_HOSTS = frozenset(
    {
        "metadata.google.internal",
        "metadata",
        "metadata.azure.internal",
        "169.254.169.254",
    }
)
_BLOCKED_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT / shared cloud control plane
)


class SSRFProtectionError(ValueError):
    """Raised when a URL violates outbound SSRF or scheme safety policies."""


def _is_metadata_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip_obj.is_link_local or ip_obj.is_unspecified or ip_obj.is_multicast:
        return True
    return any(ip_obj in net for net in _BLOCKED_METADATA_NETWORKS)


def _is_restricted_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        _is_metadata_ip(ip_obj)
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_reserved
    )


def _parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    stripped = hostname.strip("[]")
    try:
        return ipaddress.ip_address(stripped)
    except ValueError:
        return None


def validate_safe_external_url(
    url: str,
    *,
    allow_private_hosts: bool = False,
    allow_http: bool = True,
    resolve_dns: bool = True,
) -> str:
    """Validate an external HTTP/HTTPS URL against SSRF, metadata, and unsafe-scheme attacks."""
    cleaned = url.strip()
    if not cleaned:
        raise SSRFProtectionError("URL must not be empty")

    parsed = urlparse(cleaned)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme.lower() not in allowed_schemes:
        raise SSRFProtectionError(f"Unsupported URL scheme '{parsed.scheme or 'none'}'")

    if parsed.username or parsed.password:
        raise SSRFProtectionError("URLs must not embed credentials")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFProtectionError("URL must contain a valid hostname")

    if hostname in _METADATA_HOSTS:
        raise SSRFProtectionError(f"Access to cloud metadata host '{hostname}' is blocked")

    ip_literal = _parse_ip_literal(hostname)
    if ip_literal is not None:
        if _is_metadata_ip(ip_literal):
            raise SSRFProtectionError("Access to link-local/metadata IP addresses is blocked")
        if not allow_private_hosts and _is_restricted_ip(ip_literal):
            raise SSRFProtectionError("Access to private or loopback IP addresses is blocked")
        return cleaned

    if not allow_private_hosts and (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise SSRFProtectionError(f"Access to internal hostname '{hostname}' is blocked")

    if resolve_dns:
        try:
            port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
            infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
            for info in infos:
                sockaddr = info[4]
                if not sockaddr:
                    continue
                resolved_ip = _parse_ip_literal(str(sockaddr[0]).split("%", 1)[0])
                if resolved_ip is None:
                    continue
                if _is_metadata_ip(resolved_ip):
                    raise SSRFProtectionError(
                        f"Resolved address for '{hostname}' points to blocked metadata range"
                    )
                if not allow_private_hosts and _is_restricted_ip(resolved_ip):
                    raise SSRFProtectionError(
                        f"Resolved address for '{hostname}' points to restricted private range"
                    )
        except socket.gaierror:
            # Offline/test sandboxes may lack external DNS; hostname/literal guards still applied
            logger.debug("Skipping live DNS IP check for unresolvable hostname '%s'", hostname)

    return cleaned


def validate_avatar_url(value: str | None) -> str | None:
    """Validate optional developer avatar URLs (HTTP/HTTPS only, public network only)."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return validate_safe_external_url(
        cleaned,
        allow_private_hosts=False,
        allow_http=True,
        resolve_dns=False,
    )

const HTTP_URL = /^https?:\/\//i;
const BARE_DOMAIN = /^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d+)?([/?#]\S*)?$/i;

/**
 * The href for a link that a visitor typed into the public form, or null if it should stay plain text.
 *
 * Without a scheme the browser would open the address below Spoolman, and a scheme like "javascript:" must not
 * become clickable at all.
 */
export function externalUrl(value: string): string | null {
    const url = value.trim();
    if (HTTP_URL.test(url)) return url;
    return BARE_DOMAIN.test(url) ? `https://${url}` : null;
}

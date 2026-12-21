import dayjs from "dayjs";

export function formatDateTime(value?: string | null): string {
    if (!value) return "—";
    return dayjs(value).format("DD.MM.YYYY HH:mm");
}

export function formatDate(value?: string | null): string {
    if (!value) return "—";
    return dayjs(value).format("DD.MM.YYYY");
}

export function formatFileSize(bytes: number): string {
    if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} KB`;
    return `${(bytes / 1024 / 1024).toLocaleString("de-DE", {maximumFractionDigits: 1})} MB`;
}

export function buildStatusUrl(publicId: string): string {
    return `${window.location.origin}/request/status/${publicId}`;
}

export function buildLoginUrl(ref?: string | null): string {
    if (!ref) return "/";
    return `/?ref=${encodeURIComponent(ref)}`;
}

export function normalizeTextareaUrls(value?: string): string | undefined {
    if (!value) return undefined;
    return value
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .join("\n");
}

"""Pattern definitions and parsing heuristics for log analysis.

This module is the project's rulebook. It intentionally keeps parsing
heuristics, severity mapping, and regex-based findings in one place so the
scanner can stay focused on streaming and aggregation.
"""

from __future__ import annotations

import re
from datetime import datetime

# Severity order is encoded both as human-readable names and as sortable ranks
# because later stages need stable ordering in JSON, PDF, and verification.
PRIORITY_RANK = {"Fatal": 0, "Serious": 1, "Normal": 2}
PRIORITY_ORDER = ("Fatal", "Serious", "Normal")

# Android logcat lines often encode severity as a single letter near the start
# of the line, while many server logs use full words such as ERROR or WARN.
ANDROID_LEVEL_REGEX = re.compile(
    r"^(?P<stamp>\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:[.,]\d{3,6})?)\s+\d+\s+\d+\s+(?P<level>[VDIWEF])\b"
)
WORD_LEVEL_REGEX = re.compile(r"\b(FATAL|PANIC|CRITICAL|ERROR|WARN|WARNING|INFO|DEBUG|TRACE)\b", re.I)

ANDROID_LEVEL_MAP = {
    "V": "TRACE",
    "D": "DEBUG",
    "I": "INFO",
    "W": "WARN",
    "E": "ERROR",
    "F": "FATAL",
}

ISSUE_RULES = [
    # Fatal rules come first because they represent the strongest signals of a
    # crash or unrecoverable failure.
    {
        "id": "fatal_process_abort",
        "title": "Explicit fatal crash markers were emitted",
        "priority": "Fatal",
        "regex": re.compile(r"(fatal exception|fatal signal|abort message|panic|segmentation fault|core dumped|sigsegv)", re.I),
        "summary": "The log contains explicit crash markers that usually indicate process termination rather than degraded behavior.",
    },
    {
        "id": "out_of_memory",
        "title": "Out-of-memory condition was recorded",
        "priority": "Fatal",
        "regex": re.compile(r"(out\s+of\s+memory|java\.lang\.outofmemoryerror|memoryerror|oom killer)", re.I),
        "summary": "The log contains a direct memory-exhaustion signal that can terminate the process or make it unusable.",
    },
    {
        "id": "unhandled_traceback",
        "title": "Unhandled traceback or stack trace was recorded",
        "priority": "Fatal",
        "regex": re.compile(r"(traceback \(most recent call last\)|exception in thread|fatal exception)", re.I),
        "summary": "The log contains an unhandled traceback-style record, which is treated as a fatal interruption unless disproved elsewhere.",
    },
    {
        "id": "startup_failure",
        "title": "Startup or initialization failed",
        "priority": "Fatal",
        "regex": re.compile(r"(startup failed|boot failed|application failed to start|failed to start (system|server|application|service process))", re.I),
        "summary": "The log contains a direct startup-failure message, so the system may never have reached a healthy ready state.",
    },
    {
        "id": "hardware_bus_failure",
        "title": "TWI or I2C bus communication repeatedly failed",
        "priority": "Serious",
        "regex": re.compile(r"((twi|i2c).*(timeout when sending 9th scl clk|bus error state|xfer failed|transfer failed))", re.I),
        "summary": "The same low-level bus repeatedly reports timeout, bus-error, or transfer-failure signals, indicating a persistent device communication fault.",
    },
    {
        "id": "binder_remote_failure",
        "title": "Binder transaction failures indicate a dead or unavailable remote service",
        "priority": "Serious",
        "regex": re.compile(r"(failed binder transaction|deadobjectexception|transaction failed \d+/-\d+)", re.I),
        "summary": "Binder IPC calls are failing repeatedly, which means at least one dependent Android service is unavailable or dying during use.",
    },
    {
        "id": "camera_video_pipeline_errors",
        "title": "Camera or video pipeline emits repeated error-level events",
        "priority": "Serious",
        "regex": re.compile(
            r"(tp9951_regs|v4l2cameradevice|cameraflashlight: deviceclosed: couldn't find camera|awcamrecorder is not init|parse_camera_msg|os_state_buff|vin :\[err\]|\[vin_dev_i2c_err\]|sensor_(read|write) error)",
            re.I,
        ),
        "summary": "The camera/back-car video path repeatedly emits error-level driver, buffer, or state messages, so camera pipeline health is degraded.",
    },
    {
        "id": "network_authorization_blocked",
        "title": "Network access is blocked or unauthorized",
        "priority": "Serious",
        "regex": re.compile(r"(network is not connected and is not authorized|authentication failed|login failed|invalid token|not authorized|unauthorized|forbidden)", re.I),
        "summary": "The log records repeated network-access or authorization failures, so online functionality cannot be treated as healthy.",
    },
    {
        "id": "generic_connectivity_failure",
        "title": "Connectivity failures were recorded",
        "priority": "Serious",
        "regex": re.compile(r"(connection refused|connection reset|broken pipe|network is unreachable|host unreachable|dns lookup failed)", re.I),
        "summary": "The log records repeated connectivity failures between components or external dependencies.",
    },
    {
        "id": "generic_timeout",
        "title": "Repeated timeout behavior was recorded",
        "priority": "Serious",
        "regex": re.compile(r"(timeout|timed out|deadline exceeded|read timeout|write timeout)", re.I),
        "summary": "The same operation is timing out repeatedly, which points to persistent instability rather than one slow request.",
        "exclude_if_matched": {"hardware_bus_failure"},
    },
    {
        "id": "http_5xx",
        "title": "HTTP 5xx server errors were recorded",
        "priority": "Serious",
        "regex": re.compile(r"((http|status|response|code)[^\n]{0,20}\b5\d{2}\b|\b5\d{2}\s+(internal server error|bad gateway|service unavailable|gateway timeout))", re.I),
        "summary": "The log contains explicit HTTP 5xx context, which usually means server-side request failure rather than local formatting noise.",
    },
    {
        "id": "dns_resolution_failure",
        "title": "Name resolution failures were recorded",
        "priority": "Normal",
        "regex": re.compile(r"(failed to resolve name|name or service not known|temporary failure in name resolution)", re.I),
        "summary": "The log records DNS or name-resolution failures, which are actionable but do not by themselves prove a full application crash.",
    },
    {
        "id": "adb_socket_missing",
        "title": "ADB debugging socket could not be opened",
        "priority": "Normal",
        "regex": re.compile(r"(adbdebuggingmanager:.*no such file or directory)", re.I),
        "summary": "The debug socket is missing, which affects debugging features but is not sufficient evidence of a product-wide outage.",
    },
    {
        "id": "audit_rate_limit",
        "title": "Audit logging is dropping events due to rate limits",
        "priority": "Normal",
        "regex": re.compile(r"(audit_lost=\d+|rate limit exceeded)", re.I),
        "summary": "The audit subsystem is losing or rate-limiting events, so some later diagnostics may be incomplete.",
    },
    {
        "id": "device_id_failure",
        "title": "Device-ID lookup failed with NullPointerException",
        "priority": "Normal",
        "regex": re.compile(r"(failed to obtain device id|nullpointerexception: attempt to invoke virtual method)", re.I),
        "summary": "A dependent component failed while resolving a device identifier, but the log does not prove this is a system-wide blocker.",
    },
    {
        "id": "resource_release_warning",
        "title": "A resource was not released cleanly",
        "priority": "Normal",
        "regex": re.compile(r"(resource failed to call surface\.release)", re.I),
        "summary": "A resource-cleanup warning was emitted, which is worth follow-up but lower priority than the persistent error clusters.",
    },
    {
        "id": "window_manager_stale_session",
        "title": "WindowManager saw stale or missing window sessions",
        "priority": "Normal",
        "regex": re.compile(r"(windowmanager: failed looking up window|setonbackinvokedcallback\(\): no window state)", re.I),
        "summary": "WindowManager could not find a window/session for a callback, which is actionable UI noise but not evidence of a full outage.",
    },
    {
        "id": "process_stat_enoent",
        "title": "ProcessCpuTracker saw short-lived missing proc entries",
        "priority": "Normal",
        "regex": re.compile(r"(processcputracker: failed to stat\(/proc/.*enoent)", re.I),
        "summary": "ProcessCpuTracker tried to stat processes that had already exited. This is common diagnostic noise unless correlated with a crash loop.",
    },
    {
        "id": "reverse_arm_warning",
        "title": "Reverse-arm state warnings repeat frequently",
        "priority": "Normal",
        "regex": re.compile(r"(\[nwd_car\].*reverse_arm|reverse_arm irq)", re.I),
        "summary": "Reverse-arm state changes and IRQ logs repeat at high volume. They are useful context for back-car behavior but do not prove an outage by themselves.",
    },
    {
        "id": "context_user_warning",
        "title": "System process broadcasts without a qualified user",
        "priority": "Normal",
        "regex": re.compile(r"(calling a method in the system process without a qualified user)", re.I),
        "summary": "The system process sends broadcasts without an explicit user. This is a framework warning and should be reviewed after higher-severity failures.",
    },
    {
        "id": "battery_absent_status",
        "title": "Battery status repeatedly reports no battery",
        "priority": "Normal",
        "regex": re.compile(r"(healthd\s*: battery none)", re.I),
        "summary": "The platform repeatedly reports no battery in healthd logs. This is likely environment or hardware-state context, not the primary failure.",
    },
]

# These tokens are treated as strong mojibake hints during scan and verify.
MOJIBAKE_PATTERNS = [
    "\ufffd",
    "\u951f\u65a4\u62f7",
    "\u8312\u9a74\u9646",
]

TIMESTAMP_PATTERNS = [
    (
        re.compile(r"^(\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:[.,]\d{3,6})?)"),
        ["%m-%d %H:%M:%S.%f", "%m-%d %H:%M:%S"],
        True,
    ),
    (
        re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:,\d{3}|\.\d{3,6})?)"),
        ["%Y-%m-%d %H:%M:%S,%f", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"],
        False,
    ),
    (
        re.compile(r"^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})"),
        ["%Y/%m/%d %H:%M:%S"],
        False,
    ),
    (
        re.compile(r"^(\d{2}-[A-Za-z]{3}-\d{4} \d{2}:\d{2}:\d{2})"),
        ["%d-%b-%Y %H:%M:%S"],
        False,
    ),
]

# Used as a fallback when no explicit parser rule matches but the line still
# looks suspicious enough to be tracked as a recurring signature.
ERROR_HINT_TOKENS = (
    "fatal",
    "panic",
    "exception",
    "failed",
    "timeout",
    "deadobjectexception",
    "unauthorized",
    "forbidden",
    "denied",
    "refused",
    "unreachable",
    "traceback",
)


def normalize_signature(text: str) -> str:
    """Collapse volatile values so similar noisy lines group together."""
    normalized = text.strip().lower()
    normalized = re.sub(r"0x[0-9a-f]+", "<hex>", normalized)
    normalized = re.sub(r"\b\d+\b", "<num>", normalized)
    normalized = re.sub(r"[a-f0-9]{8,}", "<id>", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized[:220]


def extract_level(text: str) -> str | None:
    """Best-effort extraction of a normalized log severity level."""
    match = ANDROID_LEVEL_REGEX.match(text)
    if match:
        return ANDROID_LEVEL_MAP[match.group("level").upper()]

    match = WORD_LEVEL_REGEX.search(text)
    if not match:
        return None
    level = match.group(1).upper()
    if level == "WARNING":
        return "WARN"
    if level == "CRITICAL":
        return "FATAL"
    if level == "PANIC":
        return "FATAL"
    return level


def parse_timestamp(text: str, default_year: int | None = None) -> datetime | None:
    """Parse several common timestamp layouts used in mobile and server logs."""
    for pattern, formats, needs_year in TIMESTAMP_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        raw = match.group(1).replace(",", ".")
        for fmt in formats:
            try:
                parsed = datetime.strptime(raw, fmt)
                if needs_year and default_year is not None:
                    parsed = parsed.replace(year=default_year)
                return parsed
            except ValueError:
                continue
    return None


def format_timestamp(value: datetime | None) -> str | None:
    """Serialize timestamps in a stable human-readable form for JSON/PDF."""
    if value is None:
        return None
    if value.microsecond:
        return value.isoformat(sep=" ", timespec="milliseconds")
    return value.isoformat(sep=" ", timespec="seconds")


def has_mojibake(text: str) -> bool:
    """Flag lines that likely contain decoding anomalies or garbled output."""
    if "\ufffd" in text:
        return True
    lower = text.lower()
    return any(pattern.lower() in lower for pattern in MOJIBAKE_PATTERNS)


def is_error_like_line(text: str) -> bool:
    """Decide whether an unmatched line is still worth tracking as an error."""
    lowered = text.lower()
    if any(
        benign in lowered
        for benign in (
            "lcd ok",
            " success!",
            "online: 0x",
            "feature disabled not found in /vendor/etc/gralloc/capabilities.xml",
            "feature afbc_write_non_sparse not found in /vendor/etc/gralloc/capabilities.xml",
            "feature afbc_tiled_headers not found in /vendor/etc/gralloc/capabilities.xml",
            "unable to match the desired swap behavior",
        )
    ):
        return False
    level = extract_level(text)
    if level in {"WARN", "ERROR", "FATAL"}:
        return True
    return any(token in lowered for token in ERROR_HINT_TOKENS)


def classify_signature(text: str) -> str:
    """Assign a coarse severity to a recurring unmatched signature."""
    lowered = text.lower()
    if any(
        benign in lowered
        for benign in (
            "adbdebuggingmanager",
            "audit_lost=",
            "rate limit exceeded",
            "feature disabled not found in /vendor/etc/gralloc/capabilities.xml",
            "feature afbc_write_non_sparse not found in /vendor/etc/gralloc/capabilities.xml",
            "feature afbc_tiled_headers not found in /vendor/etc/gralloc/capabilities.xml",
            "unable to match the desired swap behavior",
            "send command",
            " success!",
            "lcd ok",
            "online: 0x",
            "windowmanager: failed looking up window",
            "setonbackinvokedcallback(): no window state",
            "processcputracker: failed to stat",
        )
    ):
        return "Normal"
    if any(token in lowered for token in ("fatal exception", "fatal signal", "panic", "segmentation fault", "out of memory", "outofmemoryerror", "traceback (most recent call last)")):
        return "Fatal"
    if any(
        token in lowered
        for token in (
            "failed binder transaction",
            "deadobjectexception",
            "timeout",
            "failed",
            "unauthorized",
            "forbidden",
            "connection refused",
            "network is unreachable",
            "bus error",
            "xfer failed",
        )
    ):
        return "Serious"
    level = extract_level(text)
    if level == "FATAL":
        return "Fatal"
    if level == "ERROR":
        return "Serious"
    return "Normal"


def synthesize_signature_title(text: str) -> str:
    """Turn a raw recurring line into a readable fallback finding title."""
    lowered = text.lower()
    if "failed binder transaction" in lowered or "deadobjectexception" in lowered:
        return "Binder transaction failures observed"
    if "failed to resolve name" in lowered:
        return "Name resolution failures observed"
    if "network is not connected and is not authorized" in lowered:
        return "Network access remains disconnected or unauthorized"
    if "adbdebuggingmanager" in lowered and "no such file or directory" in lowered:
        return "ADB debugging socket is repeatedly missing"
    if "nullpointerexception" in lowered:
        return "NullPointerException observed in supporting component"
    if "surface.release" in lowered:
        return "Resource-release warning observed"
    if "rate limit exceeded" in lowered or "audit_lost=" in lowered:
        return "Audit logs are being rate-limited"

    cleaned = text.strip()
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[1].strip()
    if len(cleaned) > 80:
        cleaned = cleaned[:77] + "..."
    return cleaned or "Recurring error signature observed"


def priority_basis(priority: str, count: int) -> str:
    """Explain why a finding landed in a given severity bucket."""
    if priority == "Fatal":
        return f"Classified as Fatal because the log contains an explicit crash-style marker. Matched lines: {count}."
    if priority == "Serious":
        return f"Classified as Serious because the failure repeats and affects a core path, but the log does not prove a full system-wide crash. Matched lines: {count}."
    return f"Classified as Normal because the issue is actionable noise or a secondary symptom without direct evidence of total failure. Matched lines: {count}."

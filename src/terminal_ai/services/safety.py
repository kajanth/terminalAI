"""Command safety classifier.

Assigns a risk level to a generated shell command and surfaces actionable reasons.
"""

import re
from enum import Enum


class RiskLevel(Enum):
    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# (compiled_pattern, risk_level, human-readable reason)
# Rules are evaluated in order; the highest severity match wins.
_RISK_RULES: list[tuple[re.Pattern, RiskLevel, str]] = [
    # ── CRITICAL ────────────────────────────────────────────────────────────────
    (re.compile(r"\brm\s+.*-[a-zA-Z]*r[a-zA-Z]*f\b|\brm\s+.*-[a-zA-Z]*f[a-zA-Z]*r\b"), RiskLevel.CRITICAL, "Recursive force delete (rm -rf)"),
    (re.compile(r"\bmkfs\b", re.I), RiskLevel.CRITICAL, "Filesystem format (mkfs)"),
    (re.compile(r"\bdd\s+if=", re.I), RiskLevel.CRITICAL, "Raw disk write (dd)"),
    (re.compile(r":\(\)\{:\|:&\};:", re.I), RiskLevel.CRITICAL, "Fork bomb"),
    (re.compile(r">\s*/dev/(sda|sdb|sdc|hda|nvme\d)", re.I), RiskLevel.CRITICAL, "Overwrite block device"),
    (re.compile(r"\bshred\b.*/boot\b", re.I), RiskLevel.CRITICAL, "Shred /boot"),
    # ── HIGH ────────────────────────────────────────────────────────────────────
    (re.compile(r"\bsudo\b", re.I), RiskLevel.HIGH, "Requires elevated privileges (sudo)"),
    (re.compile(r"\bsu\s+-?[a-zA-Z]*\b", re.I), RiskLevel.HIGH, "Switch user (su)"),
    (re.compile(r"curl\b.*\|\s*(ba)?sh\b", re.I), RiskLevel.HIGH, "Remote code execution (curl | sh)"),
    (re.compile(r"wget\b.*-O\s*-.*\|\s*(ba)?sh\b", re.I), RiskLevel.HIGH, "Remote code execution (wget | sh)"),
    (re.compile(r"\bchmod\s+-R\s+777\b", re.I), RiskLevel.HIGH, "World-writable recursive chmod"),
    (re.compile(r">\s*/etc/(?!hosts\.d/)", re.I), RiskLevel.HIGH, "Overwrite system config in /etc"),
    (re.compile(r"\baptables\b.*\s-F\b|\bnftables\b.*flush\b", re.I), RiskLevel.HIGH, "Flush firewall rules"),
    (re.compile(r"\bkill\b\s+-9\s+-1\b", re.I), RiskLevel.HIGH, "Kill all processes (kill -9 -1)"),
    (re.compile(r"\bpkill\b\s+-9\s+-1\b", re.I), RiskLevel.HIGH, "Kill all processes (pkill)"),
    # ── MEDIUM ──────────────────────────────────────────────────────────────────
    (re.compile(r"\brm\s+", re.I), RiskLevel.MEDIUM, "File deletion (rm)"),
    (re.compile(r"\bkill\b", re.I), RiskLevel.MEDIUM, "Process termination"),
    (re.compile(r"\bchmod\b", re.I), RiskLevel.MEDIUM, "Permission change"),
    (re.compile(r"\bchown\b", re.I), RiskLevel.MEDIUM, "Ownership change"),
    (re.compile(r"\bcrontab\b", re.I), RiskLevel.MEDIUM, "Cron modification"),
    (re.compile(r"\bsystemctl\b\s+(stop|disable|kill|mask)\b", re.I), RiskLevel.MEDIUM, "Service stop/disable"),
    (re.compile(r"\bnpm\s+(publish|unpublish)\b", re.I), RiskLevel.MEDIUM, "Package registry publish"),
    (re.compile(r"\bgit\s+(push\s+.*--force|-f)\b", re.I), RiskLevel.MEDIUM, "Force push (git)"),
    # ── LOW ─────────────────────────────────────────────────────────────────────
    (re.compile(r"\bmv\b", re.I), RiskLevel.LOW, "File move (irreversible without backup)"),
    (re.compile(r"\btruncate\b", re.I), RiskLevel.LOW, "File truncation"),
    (re.compile(r"\bgit\s+reset\b", re.I), RiskLevel.LOW, "Git reset"),
]

RISK_COLORS: dict[RiskLevel, str] = {
    RiskLevel.SAFE: "green",
    RiskLevel.LOW: "yellow",
    RiskLevel.MEDIUM: "dark_orange",
    RiskLevel.HIGH: "red",
    RiskLevel.CRITICAL: "bold red",
}

RISK_ICONS: dict[RiskLevel, str] = {
    RiskLevel.SAFE: "✓",
    RiskLevel.LOW: "⚠",
    RiskLevel.MEDIUM: "⚠",
    RiskLevel.HIGH: "✗",
    RiskLevel.CRITICAL: "☠",
}

# Ordered from most to least severe
_SEVERITY_ORDER = [
    RiskLevel.CRITICAL,
    RiskLevel.HIGH,
    RiskLevel.MEDIUM,
    RiskLevel.LOW,
    RiskLevel.SAFE,
]


class SafetyClassifier:
    """Classifies shell commands by risk level."""

    def classify(self, command: str) -> tuple[RiskLevel, list[str]]:
        """Return the highest risk level and all matched reasons for a command.

        Args:
            command: Shell command string to evaluate.

        Returns:
            (RiskLevel, list[str]) – level and list of triggered reason strings.
        """
        highest = RiskLevel.SAFE
        reasons: list[str] = []

        for pattern, level, reason in _RISK_RULES:
            if pattern.search(command):
                if _SEVERITY_ORDER.index(level) < _SEVERITY_ORDER.index(highest):
                    highest = level
                if reason not in reasons:
                    reasons.append(reason)

        return highest, reasons

    def is_safe_to_auto_execute(self, command: str) -> bool:
        """Return True only if the command is SAFE or LOW risk."""
        level, _ = self.classify(command)
        return level in (RiskLevel.SAFE, RiskLevel.LOW)

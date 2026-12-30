# Security and withdrawals

Use [GitHub private vulnerability reporting](https://github.com/timanovsky/fontcommons/security/advisories/new)
for suspected malicious files once the repository is public and reporting is enabled.
During the private-source phase, use the contact listed on the website if
available, or contact the publisher privately. Use issues for ordinary
catalog corrections only.
Provide the family, URL, observed hash and time. Never post a suspect file,
credentials or a temporary signed redirect in an issue.

## Operating policy

The checked-in source list is trusted configuration. Only maintainers
should edit it after checking provenance, terms and automated access.
The verifier resolves approved HTTPS names to public IPv4 addresses,
pins each connection and checks each redirect. It does not forward
credentials. Files must match an exact length and hash. The checker
uses a fresh temporary directory per fetch and never installs a font.

A nonroot, networkless container runs ClamAV with signatures less than
48 hours old. The job tests both a clean file and a harmless marker
with a local control signature before starting the scan. It scans the original and, for archives, the extracted
members. Encrypted archives, ambiguous paths, unexpected members and
over-limit content are rejected. Only declared font files and bounded
documentation are inspected, plus six inert fontconfig XML files in the
exact DejaVu 2.37 ZIP. The verifier never applies these settings. Archive
paths are never used as extraction destinations. OpenType validation is a separate gate.
A format rejection alone is not a malware verdict. Font rendering,
parsing, dependencies and CI runners remain part of the trust boundary.

On main pushes, a successful inspection from the most recent successful
main release can cover the same package for up to 24 hours. The verifier
checks the release commit, package and family records, licenses, policy,
installed tools and signature files before reuse. It reapplies blocks and
runs the scanner controls every time. Only file and notice pairs pinned to
Git commits on `raw.githubusercontent.com` can reuse prior download checks.
Other URLs must pass fresh checks. Reuse preserves the original inspection
age and limits snapshot expiry to 48 hours from the oldest reused check.
Scheduled and manually dispatched runs always start fresh.

Only connection failures and HTTP error responses qualify for retaining
an official link during an outage. A changed file or license, rejected
redirect, failed inspection or blocklist match cannot reuse a prior check.
The continuity record binds the selected face, package, publisher URL,
license and member hashes. It contains no font data. Only successful main
release runs supply evidence. Pull request and preview builds do not.

## Incident response

1. Add affected SHA-256 digests, package IDs or stable URLs to
   [the blocklist](catalog/blocked.json) and rebuild on main. If a scan
   cannot run during an incident, unpublish the site immediately. Remove
   affected retained artifacts. Check shared archives and matching digests.
2. Check the publisher, provenance, license, archived checks and any
   downstream use. Reject stale results and inherited permissions.
   Previous downloads and downstream copies cannot be recalled.
3. Require a new independent review and a fresh scan before removing
   a block. Never roll back a security block when reverting site code.

The initial PT Serif regular digest is withheld because OpenType Sanitizer
rejected its legacy kerning subtable during [verification](https://github.com/timanovsky/fontcommons/actions/runs/52747847823).
The current PT Serif listing uses a separately verified Google release.
The rejected digest remains blocked.

Downloads go directly to upstream hosts. Match the file hash before
use. An unchanged digest proves identity, not safety. Scans can miss
threats, and upstream content may change between checks.

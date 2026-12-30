# Security and withdrawals

Report suspected malicious downloads and vulnerabilities through
[GitHub private vulnerability reporting](https://github.com/timanovsky/fontcommons/security/advisories/new).
If that form is unavailable, stop using the file and contact the publisher
privately about suspect downloads. Use public issues only for ordinary
catalog corrections. Give the family ID, stable publisher URL, observed
hash and time. Never post a suspect file, credentials or a temporary
signed redirect in an issue.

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

Only a maintainer-triggered release from main can publish. Each release
checks every download and notice. The site keeps links visible until a
later release updates or withdraws them. Review the last successful check
date on each listing. Urgent withdrawals require immediate release or
unpublishing the site.

Proposed code runs on disposable read-only PR jobs without repository
secrets. The separate base-branch catalog status workflow reads Git tree
IDs through GitHub's API and never checks out contributor code. When
the catalog differs, a maintainer reviews and dispatches a check against
the exact PR head. Only affected packages are inspected. These partial
results cannot be published.

Only connection failures and HTTP error responses qualify for retaining
an official link during an outage. A changed file or license, rejected
redirect, failed inspection or blocklist match cannot reuse a prior check.
The continuity record binds the selected face, package, publisher URL,
license and member hashes. It contains no font data. Only successful main
release runs supply evidence. Pull request and preview builds do not.

## Incident response

1. Add affected SHA-256 digests, package IDs or stable URLs to
   [the blocklist](catalog/blocked.json) and dispatch **Release directory** on main. If a scan
   cannot run during an incident, unpublish the site immediately. Remove
   affected retained artifacts. Check shared archives and matching digests.
2. Check the publisher, provenance, license, archived checks and any
   downstream use. Reject stale results and inherited permissions.
   Previous downloads and downstream copies cannot be recalled.
3. Require a new independent review and a fresh scan before removing
   a block. Never roll back a security block when reverting site code.

The initial PT Serif regular digest is withheld because OpenType Sanitizer
rejected its legacy kerning subtable during verification.
The current PT Serif listing uses a separately verified Google release.
The rejected digest remains blocked.

Downloads go directly to upstream hosts. Match the file hash before
use. An unchanged digest confirms file identity. Scans can miss
threats, and upstream content may change between checks.

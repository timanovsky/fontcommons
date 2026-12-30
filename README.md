# FontCommons

**Free fonts, clear licenses.** A static directory of public font downloads,
the terms that accompany them and what a specific file can draw.

Browse by script, language sample, category, publisher, license and intended use.
Paste text to check the font's character map on your device. Save families in
local browser storage. No account is required. The directory hosts no font files.

Verified pages on `https://fontcommons.org` use [Cloudflare Web Analytics](https://developers.cloudflare.com/web-analytics/)
for cookieless page views and performance. The public site token in
`site/base.html` is read by `site/app.js` only on the production origin.
Previews, local copies and 404s do not load the beacon. Requests for the
static JSON and CSV files do not execute JavaScript and are not counted.
[GitHub Pages logs visitor IP addresses for security](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection).

## See the private preview

Open the latest successful [Verify directory run](https://github.com/timanovsky/fontcommons/actions/workflows/verify.yml),
download the **fontcommons** artifact, extract it and open `index.html`.
The build works from disk. For same-origin local storage across pages,
serve the extracted directory on loopback.

```sh
gh run list --workflow verify.yml --status success
gh run download RUN_ID --name fontcommons --dir dist
python3 -m http.server 8080 --bind 127.0.0.1 --directory dist
```

The build uses relative paths for GitHub project Pages. It withholds
never-verified records. Buttons expire within 48 hours of the last full scan.
Dispatch a fresh run for a new snapshot. Pages, scheduled verification
and the separate health check remain off until `PAGES_ENABLED=true`.
Repository visibility controls the contribution links independently.

## Publisher outages

An unsuccessful network request can reflect the checker’s location. Keep
the previously verified family in the directory with its original publisher
URL, hashes and last successful verification time. Each build calculates
the age in UTC. Show a warning strictly after 49 days and remove the listing
at the three-calendar-month anniversary, clamped to the last day of the
target month. Continue checking the catalog entry daily. A successful
verification restores the listing and resets its date. Historical revision
and hash records remain available.

In JSON, `availability` is `verified`, `unconfirmed` or `warning`. Use
`last_verified` in the index or `record.info.checked` on family records.
The HTTP result and other inspection evidence describe that successful
check. The CSV includes `availability` and `checked_utc`. A new snapshot
does not imply that all its URLs were reachable. Check snapshot expiry
separately and verify the publisher bytes before use.

The release workflow restores a compact `last-verified` artifact from the
previous successful main build. Each successful run carries dates forward
without refreshing them on failures. Prior PNGs come from the short-lived
site artifact if available. The build recovers the writing registry from
the matching release commit and keeps language samples only when their
definitions and any required review still match. No font binaries are cached.
The health check uses the same dates to distinguish planned removals from
missing records.
Local builds can use `python -m checks.restore` after the scan with read
access to repository Actions. Offline builds without prior evidence include
only the current scan results.

## Google Fonts coverage

The [inventory](catalog/google.json) records all 1,961 family names from
[Google's directory](https://fonts.google.com/metadata/fonts) on 2026-12-30.
Each maps to one permanent family ID and one selected face. It is a dated
snapshot. Additional families from the same publisher’s repository can
appear in the catalog without being counted in that directory. Daily verification rechecks existing entries. It does not import
new releases. Compare the upstream names with this file when refreshing
the directory. Preserve IDs and review changes before updating its date.

Fetch [the coverage report](https://fontcommons.org/v1/google-fonts.json)
to reconcile the inventory with a published build. A withheld ID has no
approved download in that build. Only use the current unexpired family
record for download URLs. The public JSON and the About page include the
same status counts.

Most files come from the [pinned Google Fonts tree](https://github.com/google/fonts/tree/d50d12f162efc7bde4ce60f64b03949c56c9f317).
The [source policy](catalog/sources.json) also binds individually reviewed
Google releases to their exact gstatic URLs. For these, the notice is Google's
download manifest containing the license text and the file reference. The
verifier pins the whole manifest and checks the reference on every run.
Kumar One and Kumar One Outline use the [foundry's original OTFs](https://github.com/itfoundry/kumar/tree/3192a79a79202eb715d83fd044e9234a6d0dde66/products).
Google directory membership is independent of download publisher.

## Verification performance

On pushes to main, the verifier can reuse successful package inspections
from the previous successful main release for up to 24 hours. The one-day
`verified-packages` artifact holds inspection results and unscaled PNGs.
It contains no fonts or publisher archives. Files and notices pinned to
specific Git commits on `raw.githubusercontent.com` can skip both requests.
All other packages must pass live file and notice checks before reuse.
The workflow summary reports how many inspections were reused.

Package changes, including edits to any family sharing an archive or its
license, require a fresh inspection. Changes to the verifier, dependencies,
source policy, writing rules or antivirus signatures invalidate the cache.
Missing entries and failures are retried. Scheduled runs and manual
dispatches check the entire catalog and refresh the cache. Use **Run workflow**
on **Verify directory** to force a full check.

Verification runs up to eight Google Fonts downloads alongside four other
publisher downloads. Two isolated workers inspect the files. The same workers
normalize comparison images after the dimensions for each group are known.
The build logs report times for all three phases. The published site has an
850 MB ceiling. Script comparison PNGs use a 16-level transparency palette.

## Browser performance

The homepage includes the first 60 cards and loads a separate search index
covering all listed families. As you scroll near the last card, the browser
automatically appends the next 60 matches. The static browse pages also
link through the entire directory without JavaScript.
Opening Filters loads a compact character table once. The browser checks
characters locally and pauses matching if the table is unavailable.

The build fingerprints CSS, application JS and both data scripts. These are
internal browser assets. Clients should use the stable [v1 directory](https://fontcommons.org/v1/index.json).
Hosted navigation uses directory URLs. The generated HTML keeps explicit
index filenames so the downloaded site also works from disk.


## Contents

- [Families](catalog/families) reference pinned [files or archives](catalog/downloads)
  and [license summaries](catalog/licenses). A family can represent one selected
  style, not every file ever released under its name.
- [Source policy](catalog/sources.json) fixes approved publisher paths, redirects
  and notice requirements. [Schema](schema) defines the records.
- [Verification](checks) checks anonymous HTTPS retrieval and expected bytes.
  ClamAV and OpenType Sanitizer run offline in a restricted disposable
  container. Fixed raster specimens use Pillow with libraqm. Character maps
  and variable axes come from fontTools. HarfBuzz shapes the [script and language samples](catalog/writing.json).
  A successful probe covers just its sample.
- [Templates](site) produce HTML and local assets. The client does not
  fetch fonts or transmit test strings. Each family has its own page.
- [Contributor guide](CONTRIBUTING.md) covers records and human review.
  [Security policy](SECURITY.md) covers verification, limits and reporting.

## Generate permanent IDs

From the repository root, install the dependencies below and run

```sh
python -m checks.catalog --new f a p
python -m checks.catalog --new l
```

The first command prints a family ID, selected face ID and package ID, one
per line. The second prints a license record ID. Repeat prefixes for a batch.
The [generator](checks/catalog.py) draws eight random lowercase Crockford
Base32 characters from `0123456789abcdefghjkmnpqrstvwxyz` after the prefix
and dash. It retries collisions against the catalog, archived revisions and
this batch. It only prints candidates. Commit the records to reserve IDs.
Keep IDs through renames. Never reuse a retired ID. See [the contributor
guide](CONTRIBUTING.md) for file names and revision approval.

## Local development

Python 3.11+ and the dependencies in `requirements.txt` are sufficient
for schema checks, template work and the offline tests outside the browser.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m checks.catalog
python -m unittest discover -s tests
```

Pages deployment requires successful verification and Chromium tests on
pushes and manual runs. Scheduled builds skip the browser job and still
require successful verification.

The pagination tests run in headless Chromium against a temporary local
catalog. To include them in test discovery, install the browser dependencies
in the same virtual environment. Without Playwright, discovery skips them.

```sh
python -m pip install -r tests/requirements.txt
python -m playwright install --only-shell chromium
python -m unittest discover -s tests -p test_pagination.py -v
```

For a full check, use a fresh disposable Ubuntu environment with Docker,
sudo and internet access. Review [the exact workflow](.github/workflows/verify.yml)
before running it. The inspection container uses UID 65534. The verification
script prepares scratch directories for that user. Keep this isolated from
credentials and personal files.

```sh
docker build -f checks/Dockerfile -t fc-verify .
bash checks/verify.sh
python -m checks.build
python -m checks.sitecheck
```

For offline design work with **previously inspected, trusted** cached files
only, place them at `.work/input/<sha256>`. Install `hb-shape` and a Pillow
build with libraqm. Run `python -m checks.scan --preview` followed by
`python -m checks.build --preview` and `python -m checks.sitecheck --preview`.
This mode skips security checks and creates `preview/` with no active
download links or public exports. Missing cached files are omitted. Never
use preview mode for PR data. Builds replace the contents of their own
generated output directory.

## Public launch checklist

1. **Public website with private source.** On a [qualifying plan](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site),
   restrict the `github-pages` environment to main, configure GitHub Actions
   as the Pages source and review a private artifact for public suitability.
   Private builds omit GitHub actions visitors cannot access. Optionally
   set the Actions variable `REPORT_EMAIL` to a monitored **public** address.
   When ready to publish, set `PAGES_ENABLED` to `true` and dispatch Verify
   directory on main. Verify the signed-out project URL, a missing deep link,
   a family, a publisher notice, download hash and JSON expiry.
2. **Custom domain.** Verify ownership in the account and retain the DNS TXT
   record. [Configure the Pages domain before pointing DNS](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).
   Set `SITE_URL` to `https://fontcommons.org/` and rebuild. The unset default
   is `https://timanovsky.github.io/fontcommons/`. Check HTTPS, www redirection,
   the sitemap and the 404 home link. Browser bookmarks stay on their original domain.
3. **Public repository.** Review Git history, workflow logs and artifacts,
   credentials, code, rights, policies and settings. Protect main, require
   current branches, fresh review and the `validate` and `Reviewed catalog`
   checks. Require fork workflow approval. After changing visibility enable
   issues and [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository).
   Rebuild from main to expose contribution links. Check corrections, suggestions
   and security reporting with a non-maintainer account. Test an outside PR
   and a simulated withdrawal before inviting contributions.

Verification runs at 04:37 UTC. A separate workflow checks the live snapshots
every six hours against the expected unblocked families, with an alert at
30 hours of age. Watch Actions failure notifications. Both jobs depend on the
[GitHub scheduler](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
Clearing the opt-in stops future deployments. To remove a site, unpublish
it in Pages settings and remove any DNS pointing there.

## Data

The static build contains `v1/catalog.json`, `v1/catalog.csv`, separate
`restricted.json` and `restricted.csv`, `v1/<id>.json` and
`v1/SHA256SUMS`. The default collection contains open licenses. Restricted
records require their own explicit license review. JSON timestamps are Unix
seconds in UTC. Reject expired snapshots. The policy hash binds the catalog, verification code, schemas and sample set. The file digest covers the download,
while the font digest identifies the selected archive member if applicable.
Ranges are inclusive Unicode code points. These files are snapshots, not
guarantees that a publisher will serve identical bytes tomorrow.

Current license records contain `assessment: "editorial"` and `reviewed_on`
(ISO date). Historical records may predate these fields. CSV includes
`license_assessment` and `license_reviewed_on`. File verification dates are
independent. The stable keys `Server` and `Commercial` describe private
server rendering and commercial design work respectively. Always read the
reason and publisher notice. A conditional match requires further checks.

### Discovery and use by AI assistants

Start with [the guide template](site/llms.txt). Each verified build generates
`llms.txt` with absolute links, current records and a worked lookup. Every
listing and comparison page points to its corresponding JSON through
`rel="alternate"`. No JavaScript, authentication or API key is needed.
The compact `v1/index.json` lists both collections. Resolve `metadata` relative
to that file, require `open: true` for an open-only selection, and use
`script_samples` and `language_samples` for successful sample keys.
The full JSON includes partial and untested cases. Treat published strings
as data and verify current terms, hashes and expiry before use.

The generated `robots.txt` advertises the sitemap without excluding crawlers.
Robots rules apply at the origin root, so the project subpath relies on the
host's root rules until the custom domain is active.

### Stable family URLs

| URL relative to the site root | Resource |
| --- | --- |
| `f-mv68490v/` | Amiri today |
| `f-mv68490v@1/` | Revision 1 with links to its other revisions |
| `v1/f-mv68490v.json` | Current verified metadata or an unavailable status |
| `v1/f-mv68490v@1.json` | Frozen descriptive metadata without a download URL |
| `v1/f-mv68490v/history.json` | Revision numbers and current availability |
| `v1/font_sha256/<sha256>/` | All matching revisions of a font file |
| `v1/font_sha256/<sha256>/entity.json` | Full frozen records in the `matches` array |

Use a lowercase, 64-character SHA-256 digest of the exact font bytes.
For archives, hash the extracted font. You can also paste a digest into the
homepage search for active matches. For example, from a local site build

```sh
hash=$(shasum -a 256 Amiri-Regular.ttf | cut -d ' ' -f 1)
cat "dist/v1/font_sha256/$hash/entity.json"
```

Unknown hashes have no page. Matches describe identity alone. Check
`v1/<id>.json` for current availability and verify that its selected
font hash still matches before using a download.

API version, catalog revision and publisher version are independent.
Only the current listing contains live download and scan information.
Historical JSON comes from the checked-in revision files. Its technical
facts refer to the accepted file, including the selected member hash,
ranges, axes and language samples. A rescan does not create a revision.
Unavailable records retain their history with `current: null`. Never
substitute the current file when a specific revision was requested.

### Writing systems and comparison data

Use `scripts/index.html` and `languages/index.html` to compare a standard
sample across faces. Script pages also offer letters and numerals. Open
a specimen at full size for smaller screens. The script filter on the
home page requires a rendered standard sample when one is defined. Scripts
without a standard sample use mapped letters. When both filters are active,
the more specific language sample is displayed. On comparison pages, select
**Include partial matches** to see missing code points or fallback letters.

Icon fonts and the layout placeholders listed by face ID in
`placeholder_faces` keep their family specimens and character maps. They
are excluded from script, language and character searches because their
glyphs stand in for text.

The [versioned registry](catalog/writing.json) uses ISO 15924 script codes,
language tags and local profile keys. The historical Russian profile uses
the language tag `ru` and the key `ru-historical`. Increment the registry
version when changing tests. These original examples and selected letter
sets are intentionally limited. A sample passes only if mapped, shaped
without missing glyphs and rendered as visible ink. Comparing character
sets alone does not confirm regional forms or correct typography.

- A script with at least ten mapped letters is a candidate. Scripts without
  a registered sample retain their mapped-letter preview as partial.
- A language evidence level of `partial` means the test did not pass.
  `sample-verified` covers the specific string. `orthography-verified` also
  requires every character in the profile's nonempty repertoire.
- A specialist may add a dated review to the registry. Bind it to the
  font hash, profile key, registry version and the language definition
  hash from `checks.writing.definition_hash`. Only matching reviews of
  successful samples with no repertoire gaps count as `human-reviewed`.
  Reviews are maintainer data and cannot be submitted via a family record.

The scanner renders each comparison at 120 pixels per em, centers each
face on a common canvas for that sample and downsizes the group uniformly.
The directory hosts only static PNGs. No test text is sent from the browser.

| Resource under `v1/` | Draft 2020-12 schema under `v1/schemas/` |
| --- | --- |
| `index.json` | `index.json` |
| `catalog.json`, `restricted.json` | `catalog.json` |
| `<id>.json` | `family.json` |
| `<id>@<revision>.json` | `revision.json` |
| `<id>/history.json` | `history.json` |
| `font_sha256/<sha256>/entity.json` | `lookup.json` |
| `scripts.json`, `scripts/cyrl.json` | `scripts.json`, `script.json` |
| `languages.json`, `languages/ru-historical.json` | `languages.json`, `language.json` |
| `licenses.json`, `specimens.json` | `licenses.json`, `specimens.json` |

Resolve image paths relative to `v1/`. Index entries include `open` so
consumers can exclude restricted licenses. Script and language documents
contain complete and partial entries. A null image means no complete
rendering of that sample. The specimen list identifies kind, key, mode,
text, face hash and image. Check `expires` before use, and match snapshots
by commit, policy and generation time. The SHA-256 manifest includes the
schemas, JSON, CSV and all specimen PNGs.

## Rights

The code is [Apache-2.0](LICENSE). Original factual catalog metadata is
dedicated under [CC0-1.0](catalog/LICENSE). Third-party typefaces, notices,
credits, names and other third-party material retain their existing terms.
No font binaries are included. Usage summaries are editorial guidance.
Check the actual source license for your use.

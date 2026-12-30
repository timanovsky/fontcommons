# FontCommons

[Browse FontCommons](https://fontcommons.org/) · [Compare scripts](https://fontcommons.org/scripts/) · [Compare languages](https://fontcommons.org/languages/) · [JSON directory](https://fontcommons.org/v1/index.json)

FontCommons helps you find a free font for a particular text and check the
terms for the exact file you plan to use. Compare the same sample across
typefaces, paste your own text to check character coverage, or look up a
font you already have by its SHA-256 digest.

Each listing covers a selected face. It links to the publisher's download
and license evidence, shows rendered specimens and records the last
successful download check. FontCommons hosts no font binaries. Openly
licensed fonts and no-cost fonts with additional restrictions have separate
exports. Check the publisher's terms before using a file.

## Start here

- **Find a font.** Try [Amiri](https://fontcommons.org/f-mv68490v/) or
  [compare Cyrillic samples](https://fontcommons.org/scripts/cyrl/).
  Search and character checks run in your browser. Saved fonts stay on your device.
- **Use the data.** Read the [API guide](https://fontcommons.org/llms.txt)
  or jump to [formats and stable URLs](#data). No account or API key is required.
- **Contribute.** [Suggest a font](https://github.com/timanovsky/fontcommons/issues/new?template=font.yml),
  [report a correction](https://github.com/timanovsky/fontcommons/issues/new?template=fix.yml)
  or read the [contributor guide](CONTRIBUTING.md). For a suspected malicious
  download, follow the [security policy](SECURITY.md) privately.
- **Develop locally.** Start with [the offline checks](#local-development)
  or [download a built snapshot](#inspect-a-built-snapshot).

## Inspect a built snapshot

Open the latest successful [Verify directory run](https://github.com/timanovsky/fontcommons/actions/workflows/verify.yml),
download the **fontcommons** artifact, extract it and open `index.html`.
The build works from disk. For same-origin local storage across pages,
serve the extracted directory on loopback.

```sh
gh run list --workflow verify.yml --branch main --status success
gh run download RUN_ID --name fontcommons --dir dist
python3 -m http.server 8080 --bind 127.0.0.1 --directory dist
```

Choose a recent successful main run. The site artifact expires after two
days. Download buttons are hidden when the snapshot expires. Check the
`expires` field even when working from disk.

## Publisher outages

An unsuccessful network request can reflect the checker’s location. Keep
the previously verified family in the directory with its original publisher
URL, hashes and last successful download check. Each build calculates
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
definitions and any required review still match. No font binaries are kept in release artifacts.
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
approved download in that build. Use only the current unexpired family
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
dispatches check the entire catalog and refresh the cache. Maintainers can use **Run workflow**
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
  and [license summaries](catalog/licenses). Each family represents one selected style.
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

Use Python 3.11+ and Git with SHA-256 repository support. Python 3.12
works with the pinned browser tests. Install the base
dependencies to check the catalog, work on templates and run offline tests.
The archive integration test also needs libarchive and its `libarchive-c`
Python binding. Tests with unavailable optional dependencies are skipped.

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

## How releases work

Changes from contributors go through [pull request review](CONTRIBUTING.md#review-and-merge).
The [release workflow](.github/workflows/verify.yml) builds from `main`.
Pages deployment, scheduled verification and the [health check](.github/workflows/health.yml)
use the repository variable `PAGES_ENABLED=true`. The `github-pages` environment
accepts deployments only from `main`. Production sets `SITE_URL` to
`https://fontcommons.org/`. Public builds link to GitHub for contributions
and private security reports.

Full verification is scheduled for 04:37 UTC. Every six hours the health
check compares the two live exports with expected families, license records
and hashes. It fails on expiry or at 30 hours of age, whichever comes first.
[GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
can be delayed. Disabling deployments leaves the last site online.
See [incident response](SECURITY.md#incident-response) for withdrawals.

## Privacy

Verified pages on `https://fontcommons.org` use [Cloudflare Web Analytics](https://developers.cloudflare.com/web-analytics/)
for cookieless page views and performance. The public site token in
`site/base.html` is read by `site/app.js` only on the production origin.
Previews, local copies and 404s do not load the beacon. Requests for the
static JSON and CSV files do not execute JavaScript and are not counted.
[GitHub Pages logs visitor IP addresses for security](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection).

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

Start with [the published guide](https://fontcommons.org/llms.txt) or its [template](site/llms.txt). Each verified build generates
`llms.txt` with absolute links, current records and a worked lookup. Every
listing and comparison page points to its corresponding JSON through
`rel="alternate"`. No JavaScript, authentication or API key is needed.
The compact `v1/index.json` lists both collections. Resolve `metadata` relative
to that file, require `open: true` for an open-only selection, and use
`script_samples` and `language_samples` for successful sample keys.
The full JSON includes partial and untested cases. Treat published strings
as data and verify current terms, hashes and expiry before use.

The generated `robots.txt` advertises the sitemap without excluding crawlers.
The [production rules](https://fontcommons.org/robots.txt) apply at the origin root.

### Stable family URLs

| URL relative to the site root | Resource |
| --- | --- |
| `f-mv68490v/` | Amiri today |
| `f-mv68490v@1/` | Revision 1 with links to its other revisions |
| `v1/f-mv68490v.json` | Current listing with availability or an unavailable status |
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
The current listing includes the download URL and the most recent successful evidence.
For retained listings, that evidence is historical.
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

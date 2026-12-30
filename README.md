# FontCommons

**Free fonts, clear licenses.** A static directory of public font downloads,
the terms that accompany them and what a specific file can draw.

Browse by script, language sample, category, publisher, license and intended use.
Paste text to check the font's character map on your device. Save families in
local browser storage. No tracking, accounts, font hosting or runtime API.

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
unverified records. Buttons expire within 48 hours of the last full scan.
Dispatch a fresh run for a new snapshot. Private repositories skip the
scheduled job and the Pages upload and deployment jobs.

## Contents

- [Families](catalog/families) reference pinned [files or archives](catalog/downloads)
  and [license summaries](catalog/licenses). A family can represent one selected
  style, not every file ever released under its name.
- [Source policy](catalog/sources.json) fixes approved publisher paths, redirects
  and notice requirements. [Schema](schema) defines the records.
- [Verification](checks) checks anonymous HTTPS retrieval and expected bytes.
  ClamAV and OpenType Sanitizer run offline in a restricted disposable
  container. Fixed raster specimens use Pillow with libraqm. Character maps
  and variable axes come from fontTools. HarfBuzz shapes the [sample strings](catalog/languages.json).
  A successful probe covers just its sample.
- [Templates](site) produce HTML and local assets. The client does not
  fetch fonts or transmit test strings. Each family has its own page.
- [Contributor guide](CONTRIBUTING.md) covers records and human review.
  [Security policy](SECURITY.md) covers verification, limits and reporting.

## Local development

Python 3.11+ and the dependencies in `requirements.txt` are sufficient
for schema checks, template work and offline tests.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m checks.catalog
python -m unittest discover -s tests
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

1. Review the sample records and license summaries, configure a reporting
   contact and review the security policy. Enable private vulnerability
   reporting on GitHub when the repository becomes public.
2. Protect main, require the PR validation check, fresh code owner review,
   and approval for fork workflows. Restrict write access and the
   `github-pages` environment to the protected default branch. Test a real
   external submission and a simulated withdrawal before launch.
3. When ready, make the repository public and select GitHub Actions under
   Settings → Pages. Set the Actions variable `PAGES_ENABLED` to `true`.
   Dispatch Verify directory on main. Only the deployment job has Pages
   write permissions. No custom domain is required.
4. Check the published pages, sample links and snapshot time. The public
   schedule runs daily at 04:37 UTC. Monitor failures and [GitHub schedule
   limitations](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
   To stop deployments clear the variable. To remove an existing site,
   unpublish it in Pages settings.

## Data

The static build contains `v1/catalog.json`, `v1/catalog.csv`, separate
`restricted.json` and `restricted.csv`, `v1/families/<id>.json` and
`v1/SHA256SUMS`. The default collection contains open licenses. Restricted
records require their own explicit license review. JSON timestamps are Unix
seconds in UTC. Reject expired snapshots. The policy hash binds the catalog, verification code, schemas and sample set. The file digest covers the download,
while the font digest identifies the selected archive member if applicable.
Ranges are inclusive Unicode code points. These files are snapshots, not
guarantees that a publisher will serve identical bytes tomorrow.

## Rights

The code is [Apache-2.0](LICENSE). Original factual catalog metadata is
dedicated under [CC0-1.0](catalog/LICENSE). Third-party typefaces, notices,
credits, names and other third-party material retain their existing terms.
No font binaries are included. Usage summaries are editorial guidance.
Check the actual source license for your use.

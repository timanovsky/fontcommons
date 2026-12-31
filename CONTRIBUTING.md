# Contributing to FontCommons

Use [Suggest a font](https://github.com/timanovsky/fontcommons/issues/new?template=font.yml)
or open a pull request. Use [Report a correction](https://github.com/timanovsky/fontcommons/issues/new?template=fix.yml) for mistakes.
See [SECURITY.md](SECURITY.md) for potential malicious downloads.

## Review and merge

Contribute from a fork and open a pull request against `main`. Keep your
branch up to date. Only [@timanovsky](https://github.com/timanovsky), the
[code owner](.github/CODEOWNERS), can supply the required approval. New
reviewable changes dismiss an existing approval. Resolve review conversations
and wait for the required checks. GitHub uses squash merges.

| Check | When it runs |
| --- | --- |
| `validate` | Every PR. Checks revision history and classifies the diff. Validates proposed data against trusted schemas for non-documentation changes. |
| `test` and `browser` | Run the proposed regression and Chromium tests, with a skip for documentation-only changes. |
| `Reviewed catalog` | Automatic when the catalog tree matches main. Otherwise the owner dispatches the review for the exact head commit. |

GitHub requests an advisory Copilot review when an eligible pull request
is ready for review and again on each subsequent push. See the
[review instructions](.github/copilot-instructions.md).
The owner can push directly. Force pushes and
deletion of `main` are blocked for everyone.

For code or documentation changes, describe the behavior, include relevant
tests and follow the [local development instructions](README.md#local-development).
Keep these changes separate from submissions of font data.

## Font submissions

Provide a public publisher page, direct anonymous HTTPS file URL, current
license evidence, designer, original spelling and a short specimen. No
login, payment, checkout, tracking credentials, acceptance gate, referrer
workaround or unofficial mirror. Check that the publisher allows direct
links and automated checks. Never upload binaries, archives or screenshots.

1. Run `python -m checks.catalog --new f a p` before editing. This prints
   unused candidate IDs in order. Use `catalog/families/<f-id>.json`, set
   `face_id` to the a-ID and `download` to the p-ID. Create the matching
   `catalog/downloads/<p-id>.json`. See [Amiri](catalog/families/f-mv68490v.json)
   and [its package](catalog/downloads/p-ybp1269d.json). Reuse the existing
   package ID for a shared ZIP like [IPAex](catalog/downloads/p-8e9apfbh.json). Include all
   member paths and hashes. A family references its selected font member.
   Start with JSON in `catalog/families` and `catalog/downloads`.
   Verified revisions are added separately during review.
2. Pin the file and notice SHA-256 independently. Prefer a full commit or
   versioned release URL. A published HTML terms page needs a separate
   maintainer-approved policy for dynamic text. IPA and C-DAC pin the
   normalized text inside the publisher’s main element in `catalog/sources.json`.
   Review changed text and packaged terms before updating that digest.
   Use stable publisher links,
   never expiring CDN redirects.
3. Supply a short, non-sensitive specimen the file can actually draw. Include
   aliases for local spellings and transliterations. Provide upstream credits.
   Describe uncertain permissions explicitly in the PR.
4. Run `python -m checks.catalog` and `python -m unittest discover -s tests`.
   Agree to CC0 for your original factual metadata. Code contributions are
   under the project license. Do not copy third-party descriptions.

The verifier accepts TTF, OTF and ZIP. Reviewed publisher URLs can also
supply WOFF icon fonts or 7z and tar.gz archives. Archive processing uses the
verification container with python3-libarchive-c. List every member hash,
including documentation. For collections, additional web formats, new
upstream repositories, new source revisions and new terms, open an issue first. Maintainers review source and license policy
changes independently. Google Fonts paths are checked against the upstream
directory in the family source URL. For reviewed Google download manifests,
the family, license and gstatic URL must also match the source policy.
Reserve IDs in the dated Google inventory when refreshing that directory.
Use [the coverage report](https://fontcommons.org/v1/google-fonts.json) to
confirm which entries passed the published build. Maintainers can generate new license
record IDs with `python -m checks.catalog --new l`. Keep the original license
identifier in `id` and the generated ID in `catalog_id`.

After pinning revisions, run `python -m checks.audit` for an offline release
check. It checks every current family against its latest snapshot, compares
font hashes across packages, checks specimen coverage and variation axes,
compares bundled LICENSE files with pinned notice hashes,
and reports package bytes and counts by license and format as JSON.
The offline regression suite runs this audit before the release downloads.
Changed packages require a fresh sandbox scan before publication.

IDs are random and permanent. The generator checks current records, past
revisions and the current batch. It does not reserve an ID on another branch.
Check the merge diff for collisions. Keep existing IDs on corrections or
renames. Do not change an old revision or reuse an ID.

## Maintainer checklist

- Review the diff, origin and terms independently of contributor claims.
  Verify any new license interpretation with a second reviewer. Keep
  unrelated code and policy changes out of a data submission.
- Inspect changes to workflows before allowing a fork run. The standard
  `validate` job checks records against the base branch's schemas without
  fetching submitted URLs. Review code and documentation changes separately.
  The test jobs execute proposed code with read-only permissions. Never
  run contributor code with elevated privileges or secrets.
- For catalog changes, use **Actions → Review contribution → Run workflow** on main with the PR
  number and full 64-character head commit from
  `gh api repos/timanovsky/fontcommons/pulls/NUMBER --jq .head.sha`.
  The workflow on main checks the SHA and imports only JSON from the proposed snapshot.
  Inspect the output. Confirm **every changed family** is verified and each
  notice matches the actual license. The scanner may exclude individual
  families while still producing a site. Reject unexplained exclusions.
  Repeat after any change. Require up-to-date branches before merge.
  The workflow inspects only the affected packages, including shared
  archive members. Changes with no affected families run offline checks.
  Review policy and source changes separately against trusted upstream evidence.
  The manual workflow records the result as `Reviewed catalog` on that head.
  A first pass can report missing revision files. Prepare them as below, then
  rerun against the updated head. Withdrawals use the separate blocklist
  procedure in SECURITY.md. The data workflow rejects family deletions.
- Before merging a new family or material correction, verify the final
  candidate in a disposable environment using the README's Docker build
  and `bash checks/verify.sh`. Run `python -m checks.revisions f-mv68490v`
  with the affected family ID(s) there. This writes only new snapshots
  for successfully verified, changed records. Review and commit the
  resulting `catalog/revisions/<id>@<number>.json` files with the change.
  A new snapshot is needed for family, file, or license changes. Rescans
  and specimen regeneration alone never advance the revision number.
- After an [explicit release](README.md#how-releases-work), check the pages and exports.
  Attribution, script quality, coverage and permissions all need human
  review. A passing antivirus check cannot establish these.

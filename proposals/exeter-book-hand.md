# Proposal: Exeter Book Hand

Status: research only; not a catalog submission or an approval of this source.

[The Digital Exeter Book Hand](https://exeterbookhand.com/) describes EBH as a
facsimile of the tenth-century Exeter Book hand, with Facsimile, Alternates,
Initials and Runes designs. The project credits Ruby Wai-Ying Ku. Its
[source repository](https://github.com/rubywku/exeterbookhand) describes the
designs and says the font set is licensed under SIL OFL 1.1. The
[pinned notice](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/OFL.md)
names the four designs as Reserved Font Names. The project website links to
the repository and provides the same license identification.

The following publisher-controlled raw files at commit
`d6de2446e32708fd3b1160c77d6fd551f117488b` returned HTTP 200 to anonymous
requests on 2026-12-31. SHA-256 values are of the response bytes, not scan
results. No binary files are included in this proposal.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [OFL.md](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/OFL.md) | 4493 | `c6fd90e9873a2477fd22f58c93be754359a53493c5d2caace794bb98085a9104` |
| [EBH Alternates.otf](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/fonts/otf/EBH%20Alternates.otf) | 59528 | `f76677eed33eb46ada0310278eed3673b7d89ac2f4dea034e152eaaa27ca9d73` |
| [EBH Facsimile.otf](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/fonts/otf/EBH%20Facsimile.otf) | 74932 | `8959ff2496b85b1349ab16cb3a8a193d7a3b5f93d3004b0fcbf51f39b988632b` |
| [EBH Initials.otf](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/fonts/otf/EBH%20Initials.otf) | 73580 | `e773e1164de709547388ac75d8cf2386082421934c8926bc292884f5d7756f54` |
| [EBH Runes.otf](https://raw.githubusercontent.com/rubywku/exeterbookhand/d6de2446e32708fd3b1160c77d6fd551f117488b/fonts/otf/EBH%20Runes.otf) | 10760 | `5f4214a06fa591a103aaae9a5f92d7f819e0526172db1bd522ccc0f53a08dd4a` |

Searches of the catalog, source policies, Google inventory and revision
records found no Exeter Book Hand, EBH or `rubywku` match. No open PRs or
matching open issues were found on 2026-12-31.

## License and hosting review

The notice identifies the font software as OFL 1.1, a license already in the
catalog. Its named Reserved Font Names matter for modified distributions; the
OFL also requires its copyright and license notice to accompany redistributed
copies and prohibits selling the font by itself. The upstream website and
repository identify the same license. This is a preliminary assessment, not
the independent second review required for a new license interpretation.

GitHub [documents raw file URLs](https://docs.github.com/en/repositories/creating-and-managing-repositories/repository-limits)
and its [acceptable use policy](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)
prohibits excessive automated activity. These facts do not by themselves
establish that the planned frequency of checks or all publisher terms are
acceptable. Source-policy review is tracked in [issue #3](https://github.com/timanovsky/fontcommons/issues/3).

The existing catalog passes `python -m checks.catalog` and
`python -m checks.audit`; neither result verifies the proposed files. The
required disposable verification cannot run on the research machine because
Docker is not installed. No alternative scan or preview is substituted.

## Outstanding before submission

- Independently review the publisher, direct-link and automated-check
  permissions, source policy and license interpretation. OFL permission alone
  does not establish hosting or automated-check policy.
- Decide how to represent the four designs and inspect their metadata and
  coverage; choose accurate, drawable specimens and upstream credits.
- Independently confirm file and notice hashes, create records and IDs under
  the approved policy, and complete all catalog, audit and regression checks.
- Run the required disposable-environment verification and fresh sandbox scan,
  inspect results, and prepare verified revisions. No scan has been performed
  or claimed here.

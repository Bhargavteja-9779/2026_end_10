# Journal comparison

Data collected 24 December 2026. Timelines are kept separate: **FD** = submission to first decision, **DR** = submission to
decision after review, **SA** = submission to acceptance, **AO** = acceptance to online publication (days).

How the figures were obtained

* **Elsevier journals**: official figures on each journal's ScienceDirect "Insights" page or journal home page. The site refuses
  automated page fetches from this environment, so the figures were read through a web-search index of those pages. Two snapshots
  often exist (the older one shows the 2024 Impact Factor, the newer one the 2025 Impact Factor); both are given as *newer / older*.
* **Springer Nature, Wiley, Taylor & Francis**: these publishers deposit received and accepted dates in Crossref. SA is the median over
  up to 100 of the most recent 2026 articles with both dates (`crossref_received_accepted_sample.csv`, one row per article).
* Quartiles: only stated where a source naming JCR was found; otherwise "unverified". Clarivate JCR itself needs a login.

| # | Journal | Publisher | IF (2025 / 2024) | FD | DR | SA | AO | n sampled | Meets SA <= 72? | Fit |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Smart Agricultural Technology** | Elsevier | 7.1 / 5.7 | 5 / 12 | - / 47 | **69 / 72** | - / 2 | publisher figure; own sample n = 62: median 90.5 | **Yes (published figure)** | Strong |
| 2 | Results in Engineering | Elsevier | 9.4 / 7.9 | 6 / 5 | 32 / 32 | 76 / 74 | 2 / 3 | publisher | No | Broad |
| 3 | Energy Conversion and Management: X | Elsevier | 8.8 / 7.6 | - / 2 | - / 32 | 81 / 78 | 4 / 4 | publisher | No | Energy only |
| 4 | Journal of the Energy Institute | Elsevier | 6.2 (year unclear) | - | - | 73 | - | publisher | No (by 1 day) | Combustion focus |
| 5 | Chaos, Solitons & Fractals | Elsevier | 5.7 / 5.6 | - / 7 | - / 44 | - / 82 | - / 10 | publisher | No | Weak |
| 6 | Energy Conversion and Management | Elsevier | 11.8 / 10.9 | - | 43 / 34 | 107 / 87 | 8 / 9 | publisher | No | Energy only |
| 7 | Process Safety and Environmental Protection | Elsevier | 7.9 / 7.8 | - / 7 | - / 45 | 89 / 97 | - / 3 | publisher | No | Weak |
| 8 | Case Studies in Thermal Engineering | Elsevier | 6.6 / 6.4 | 17 / 7 | 53 / 48 | 104 / 96 | - / 2 | publisher | No | Weak |
| 9 | Solar Energy | Elsevier | 7.9 / 6.6 | - | - / 51 | 102 / 108 | 9 / 9 | publisher | No | Solar only |
| 10 | Energy and AI | Elsevier | 9.7 / - | 6 | 57 | 116 | 5 | publisher | No | Good for energy ML |
| 11 | Agricultural Water Management | Elsevier | 7.8 / 6.5 | - / 4 | - / 61 | - / 126 | - / 7 | publisher | No | Strong |
| 12 | Measurement | Elsevier | 6.1 / 5.6 | - / 6 | - / 54 | 126 / 114 | - / 3 | publisher | No | Moderate |
| 13 | Energy Reports | Elsevier | 6.6 / 5.1 | 14 / 15 | 56 / 95 | 125 / 113 | 9 / 10 | publisher | No | Energy only |
| 14 | Ecological Informatics | Elsevier | 8.5 / 7.3 | - / 2 | - / 43 | 154 / 160 | - / 4 | publisher | No | Good |
| 15 | Computers and Electronics in Agriculture | Elsevier | 10.3 / 8.9 | - / 18 | - / 73 | 172 / 188 | - / 10 | publisher | No | Strong |
| 16 | J. King Saud Univ. - Computer and Information Sciences | Springer Nature | not collected | n/a | n/a | 74 | n/a | 99 | No (by 2 days) | Generic CS |
| 17 | Energy Informatics | Springer Nature | not collected | n/a | n/a | 78 | n/a | 71 | No | Energy only |
| 18 | npj Climate and Atmospheric Science | Springer Nature | not collected | n/a | n/a | 95 | n/a | 99 | No | Moderate |
| 19 | Earth Systems and Environment | Springer Nature | not collected | n/a | n/a | 114 | n/a | 99 | No | Moderate |
| 20 | Energy Science & Engineering | Wiley | not collected | n/a | n/a | 118 | n/a | 95 | No | Energy only |
| 21 | Int. Journal of Digital Earth | Taylor & Francis | not collected | n/a | n/a | 124 | n/a | 100 | No | Remote sensing |
| 22 | GIScience & Remote Sensing | Taylor & Francis | not collected | n/a | n/a | 135 | n/a | 99 | No | Remote sensing |
| 23 | Scientific Reports | Springer Nature | not collected | n/a | n/a | 141 | n/a | 98 | No | Broad |
| 24 | Precision Agriculture | Springer Nature | not collected | n/a | n/a | 192 | n/a | 98 | No | Strong |
| 25 | IEEE Access | IEEE | - / 3.6 | - | - | unverified; IEEE quotes 4-6 weeks submission to *publication* | - | none | Probably | Broad; Q1 not verified (Q2 in an SJR listing) |

Impact Factors were not collected for journals already excluded by the timing rule. SAGE, IEEE, OUP, CUP and ACM journals were considered,
but SAGE, IEEE, OUP and CUP do not deposit received/accepted dates in Crossref, so their acceptance times could not be sampled here.

**Reading of the table.** Of the 25 journals, only Smart Agricultural Technology has a published submission-to-acceptance figure at or below 72 days
*and* evidence of JCR Q1 status. Journals with higher Impact Factors (Energy Conversion and Management, Computers and Electronics in
Agriculture, Energy and AI, Results in Engineering) all exceed the 72-day limit on their own published figures.

Sources: ScienceDirect pages `https://www.sciencedirect.com/journal/<journal-slug>` and `.../about/insights` for rows 1-15;
Crossref REST API `https://api.crossref.org/journals/<ISSN>/works` for rows 16-24; `https://ieeeaccess.ieee.org/about/` and
`https://journalsearches.com/journal.php?title=ieee+access` for row 25.

# Wait Atlas

[Explore published surgical waits](https://coolcode.ca/waitatlas/).

<!-- coolcode:guide -->
Start with BC cataract surgery, then choose another procedure, facility and reporting period. Read the median and 90th percentile with the source’s units and definition; open all periods, export the selected facility history or copy a selection link. BC fiscal quarters and Nova Scotia source periods remain distinct. Consult and surgery waits are separate and must not be added into a personal estimate. Missing/suppressed values are never treated as zero. Eight procedure guides publish actual captured results with sources and CSV downloads.
<!-- /coolcode:guide -->

## Sources and scope

- [BC Surgical Wait Times](https://catalogue.data.gov.bc.ca/dataset/bc-surgical-wait-times), Open Government Licence – British Columbia. Both historical and interim quarterly files are imported. Source units are weeks. Fiscal quarters begin in April. Counts below five and associated waits may be suppressed. Province, authority and facility rows overlap: do not sum them or average their percentiles.
- [Nova Scotia Surgical Wait Times](https://data.novascotia.ca/Health-and-Wellness/Surgical-Wait-Times/wu5w-qxki), Open Government Licence – Nova Scotia. Source units are days. Only dated quarterly facility/province rows are imported; provider and rolling-period rows are excluded with counts in metadata. The current captured open-data edition ends in 2025 Q2; a recent fetch does not make that edition current. [The live provincial website](https://waittimes.novascotia.ca/) can have newer results. [Definitions](https://waittimes.novascotia.ca/understand-numbers) distinguish referral-to-consult from decision-to-surgery waits.

Capture timestamps, publisher resource timestamps, reporting periods, definitions and source hashes are separate. The main screen displays historical aggregates; it cannot forecast an individual's wait, appointment availability or clinical urgency. There is no patient data.

## National data permission

[CIHI terms](https://www.cihi.ca/en/about-cihi/terms-of-use), reviewed November 29, 2026, require express prior written authorization to incorporate CIHI materials into software applications. No CIHI numbers are imported or republished. The tool links to its official explorer. To add its national dataset, obtain that permission first; an API key alone would not resolve it. Other provinces can be added through documented, openly licensed source adapters with their own definitions.

## Expand or customize

Edit `web/config.json` to change the default province/procedure, related tools and source-backed guide selections. All procedures and facilities in the captures remain selectable beyond the eight guide presets. Add a guide such as `["BC", "Hip Replacement"]` using the exact source procedure label, then run the offline build. A missing configured guide fails validation instead of producing an empty search page.

`scripts/refresh.py` resolves BC’s current quarterly resources from its catalogue and reads the official Nova Scotia CSV. It validates columns, periods, counts and duplicate compound keys. The compact index lists each province/procedure file; requests load only the selected procedure. Earlier captures remain available through Git history. Source changes must be reviewed instead of silently mapped into a new meaning.

## Refresh, verify and publish

```sh
python3 scripts/refresh.py
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
```

The collector uses Python standard libraries. Browser smoke checks use the template's test-only Playwright dependency. Builds are offline and `dist/` is not committed. Commit source/config/validated `web/data/` changes and push main; successful Pages Actions publish. The monthly `refresh.yml` collector also supports manual dispatch and has a separate schedule guard. The hub watchdog uses `data/status.json`, `checked_at` and `record_count`; source editions must be reviewed separately from collector freshness.

No API keys are required. Filters run locally against public CoolCode files; the shared counter receives the tool ID only. Share links include the selected public procedure/facility/period, so use them only when you want to share those selections. No account or persistent personal search history is used.

## Commit identity

Push directly; never substitute a ZIP handoff. Both author and committer must use `911357+jsdyer@users.noreply.github.com`. Keep the authorized GitHub CLI login configured. Automated refresh commits retain GitHub Actions’ noreply identity.

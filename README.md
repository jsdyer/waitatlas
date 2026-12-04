# Wait Atlas

[Explore published surgical waits](https://coolcode.ca/waitatlas/).

<!-- coolcode:guide -->
Try cataract surgery in Manitoba and change hospitals to see monthly median waits in weeks. In Québec, select Montréal and a specialty to see how many cases were still waiting after a year. New Brunswick shows province-wide waits with a link to hospital results. Newfoundland and Labrador has historical zone reports, including first-eye cataract surgery. BC publishes quarterly results. Nova Scotia separates consult and surgery waits. Export the selected history or copy a link to a specific period. Sources use different measures and cannot predict an appointment.
<!-- /coolcode:guide -->

## Sources and scope

- [BC Surgical Wait Times](https://catalogue.data.gov.bc.ca/dataset/bc-surgical-wait-times), Open Government Licence – British Columbia. Both historical and interim quarterly files are imported. Source units are weeks. Fiscal quarters begin in April. Counts below five and associated waits may be suppressed. Province, authority and facility rows overlap: do not sum them or average their percentiles.
- [Nova Scotia Surgical Wait Times](https://data.novascotia.ca/Health-and-Wellness/Surgical-Wait-Times/wu5w-qxki), Open Government Licence – Nova Scotia. Source units are days. Only dated quarterly facility/province rows are imported; provider and rolling-period rows are excluded with counts in metadata. Read the latest period in the explorer to check coverage. [The live provincial website](https://waittimes.novascotia.ca/) can have newer results. [Definitions](https://waittimes.novascotia.ca/understand-numbers) distinguish referral-to-consult from decision-to-surgery waits.

- [Manitoba Health](https://www.gov.mb.ca/health/waittime/surgical/) publishes rolling monthly workbooks. Wait Atlas reads the median sections for cataract surgery, hip and knee replacements and revisions, the combined joint series, and cardiac surgery. Cardiac waits use days and urgency groups. The other sheets use weeks. N/S and C/V stay missing. Contains information from the Government of Manitoba, licensed under the [OpenMB Information and Data Use License](https://www.gov.mb.ca/asset_library/en/legal/OpenMB-Information-Data-Use-Licence.pdf) (Manitoba.ca/OpenMB).
- [Québec MSSS, SIMASS](https://www.donneesquebec.ca/recherche/dataset/chirurgies-portrait-de-la-liste-d-attente), *Chirurgies – Portrait de la liste d’attente*, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CoolCode translates labels and groups counts by region, specialty and financial period. The same pending case can appear repeatedly. The published total overlaps specialties. Absent bands stay blank. No median is inferred. Dates retain the source’s 13-period fiscal calendar. The publisher warns its catalogue update date may be unreliable, so read the reporting period.
- [New Brunswick Surgical Access Registry](https://www1.gnb.ca/0217/surgicalwaittimes/Reports/Index-e.aspx), Government of New Brunswick. Selected provincial medians and 90th percentiles only. Days run from readiness and agreement to completion, excluding emergency procedures and unavailable days. Each result links to the latest provincial hospital breakdown. The linked report rolls forward, so check its quarter. No clinician records are republished. [Provincial disclaimer](https://www.gnb.ca/en/admin/disclaimer.html).
- [Newfoundland and Labrador Health and Community Services](https://www.gov.nl.ca/hcs/wait-times/data/), [provincial terms](https://www.gov.nl.ca/disclaimer/). Historical zone totals and completed waits for hip replacement, knee replacement and first-eye cataracts. The archive includes April–June and July–September 2023 and April–June 2024. These are selected published quarters with gaps. Eastern coverage differs by procedure. A recent retrieval does not make these recent waits.
- Other provinces have links to their own reports. Their figures are outside this capture.

The row count covers one result per location or group, procedure or specialty, and period. For Québec this includes the published all-specialties series. Counts describe records and cannot be added as patient totals.

Capture timestamps, publisher resource timestamps, reporting periods, definitions and source hashes are separate. The main screen displays historical aggregates; it cannot forecast an individual's wait, appointment availability or clinical urgency. There is no patient data.

## National data permission

[CIHI terms](https://www.cihi.ca/en/about-cihi/terms-of-use), reviewed November 29, 2026, require express prior written authorization to incorporate CIHI materials into software applications. No CIHI numbers are imported or republished. The tool links to its official explorer. To add its national dataset, obtain that permission first; an API key alone would not resolve it. Other provinces can be added through documented, openly licensed source adapters with their own definitions.

## Expand or customize

Edit `web/config.json` to change the default province/procedure, related tools and source-backed guide selections. All procedures and facilities in the captures remain selectable beyond the guide presets. For percentile reports, add a guide such as `["MB", "Hip replacement revision"]` using the exact source procedure label, then run the offline build. A missing configured guide fails validation instead of producing an empty search page.

`scripts/refresh.py` resolves BC’s current quarterly resources from its catalogue and reads the official Nova Scotia CSV. It validates columns, periods, counts and duplicate compound keys. The compact index lists each series. Manitoba workbook and sheet choices live in `scripts/provinces.py`. Québec series share one compact matrix with columns in the configured specialty order and three wait bands. Add a province label to `web/config.json` when extending coverage. Earlier captures remain available through Git history. Source changes must be reviewed instead of silently mapped into a new meaning.

In `scripts/atlantic.py`, extend `NB_PROCEDURES` with the official procedure number, exact report heading and display label. Check the linked provincial total and units. New Brunswick keeps previously captured quarters when reports roll forward. For Newfoundland and Labrador, `NL_PROCEDURES` maps quarterly page slugs to labels. The collector checks the provincial index for matching editions from fiscal 2023–24 onward. Review changes in paths, definitions and zones before expanding it. Each province updates independently. An unreadable, incomplete or regressing report keeps the last verified provincial capture with a warning and its original date. A missing first capture stops publication. The source hash summarizes ordered report hashes for that check.

## Refresh, verify and publish

```sh
python3 scripts/refresh.py
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
```

If the Québec ministry download is unavailable, the collector checks the official Données Québec DataStore copy. An incomplete response fails validation. An older or narrower edition cannot replace saved coverage. When a download fails and the mirror cannot supply a complete update, a visible warning identifies the saved edition. The status file lists `retained_sources` and separates the collection attempt from each source’s last successful check. If only the runner is affected, run the same refresh from a network where the public ministry download works, verify the sources and tests, then commit the validated edition. The monthly job will preserve newer coverage.

For a separate Québec check, run `python3 scripts/verify_quebec.py` on a network where the public ministry CSV is available. It verifies the file hash and every parsed result against the saved edition. If both match, review and publish the two updated JSON files after the normal tests and build. This adds a dated note beside the warning. It leaves the runner result, check dates and retained flags intact. A different file needs a full refresh and review. The next successful Québec collection replaces the source metadata and retires the separate note.

The collector uses Python standard libraries. Browser smoke checks use the template's test-only Playwright dependency. Builds are offline and `dist/` is not committed. Commit source/config/validated `web/data/` changes and push main; successful Pages Actions publish. The monthly `refresh.yml` collector also supports manual dispatch and has a separate schedule guard. The hub watchdog uses `data/status.json`, `checked_at` and `record_count`; source editions must be reviewed separately from collector freshness.

No API keys are required. Filters run locally against public CoolCode files; the shared counter receives the tool ID only. Share links include the selected public procedure/facility/period, so use them only when you want to share those selections. No account or persistent personal search history is used.

## Commit identity

Push directly; never substitute a ZIP handoff. Both author and committer must use `911357+jsdyer@users.noreply.github.com`. Keep the authorized GitHub CLI login configured. Automated refresh commits retain GitHub Actions’ noreply identity.

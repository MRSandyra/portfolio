# Data Source and License

## Primary dataset

- **Title:** Travel Dataset - Datathon 2019
- **Publisher:** Leonardo Moraes
- **Canonical source:** https://www.kaggle.com/datasets/leomauro/argodatathon2019
- **Description:** synthetic corporate travel data created for a datathon
- **Source last updated:** 2019-11-14, according to Kaggle metadata retrieved on 2026-12-04
- **Dataset license:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **License text:** https://creativecommons.org/licenses/by/4.0/

Attribution: *Travel Dataset - Datathon 2019* by Leonardo Moraes, used under CC BY 4.0. The analysis and derived outputs are modifications; no endorsement by the publisher is implied.

## Reproducibility identifiers

| File | Rows | SHA-256 |
|---|---:|---|
| `flights.csv` | 271,888 | `D223EF92841D871B26A6A148AAF755075A9BAFC0856EFE4F2051604768ECF64B` |
| `hotels.csv` | 40,552 | `18B21C8E9CA406C6332B15446B2E6F1C10928DF142FC70B3F3FD72ABD35337D0` |
| `users.csv` | 1,340 | `D551FA03528B1C79E090AB6C3C4FA17EEED8D7E78DCFDF1A0CF65ECB51A68A56` |

The two user-supplied files, `hotels.csv` and `users.csv`, match the official package byte-for-byte. The official package's plural `flights.csv` was added as the third primary table. Raw data is deliberately ignored by Git; the pipeline writes the same identifiers to `source_manifest.json`.

## Scope and privacy

The source is synthetic, so it is appropriate for demonstrating joins, controls, and business reasoning but not for estimating real-world savings or traveler behavior. `users.csv` includes synthetic names. Names are needed only for source completeness and are intentionally excluded from all derived analytical tables.

## Legacy file

The singular `flight.csv` used by the old notebook is a different airfare-listing extract with unknown provenance and license. It is not joined to the primary package, is ignored by Git, and is retained only to reproduce the legacy audit command. It must not be redistributed unless its owner supplies permission.

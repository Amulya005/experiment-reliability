# Reproducing the rare-event results

Run from the repository root after the [README setup](../README.md#reproduce-locally). Use a fresh scratch directory because the evaluation modules write fixed relative filenames. These PowerShell commands keep the archived CSVs and any existing raw outputs intact. The test command explicitly uses the project environment. The frontend check assumes installed dependencies.

```powershell
$root = (Get-Location).Path
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -B -m pytest -q -ra -p no:cacheprovider --ignore-glob=".phase3-backup-*"
npm.cmd --prefix frontend run build
$work = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$previous = $env:PYTHONPATH
$env:PYTHONPATH = $root
Push-Location $work.FullName
New-Item -ItemType Directory -Path reports
```

## Independent study outputs

Run the desired commands in that scratch directory. Each command writes its own CSVs under reports. The first command runs both stages. It is unnecessary when reviewing the archived summaries.

```powershell
& $py -B -m src.evaluation.rare_validation
& $py -B -m src.evaluation.rare_parity
& $py -B -m src.evaluation.rare_weak_extension
& $py -B -c "import pandas as pd; from src.evaluation.rare_validation import scenario; pd.DataFrame([r for d in (0,1) for r in scenario(2,2000,d,0,12,.1,True,True,'sharp')]).to_csv('reports/rare_small_support.csv',index=False)"
```

| Module or call | Published artifacts | Archived rows |
|---|---|---:|
| rare_validation | [Screen](../reports/rare_stage0.csv) and [confirmation](../reports/rare_stage1.csv) | 212 and 252 |
| rare_parity | [Exact and sampled tails](../reports/rare_randomization_parity.csv) | 30 |
| rare_weak_extension | [Exploratory weak-null evaluation](../reports/rare_weak_extension.csv) | 40 |
| scenario, stage 2 | [Small-support stress test](../reports/rare_small_support.csv) | 20 |

For trial totals select band=all and count each design and setting once. Methods reuse the same experiments. The checkpoint screen and confirmation predate the unsupported, empty_cells and outside_space fields. Compare shared metrics by scenario, method and band. Wall-clock timings, line endings and software versions may differ. See [protocol](rare_event_protocol.md) and [results](rare_event_results.md).

## Optional archive reconstruction

The original raw files are generated locally and ignored by Git. The following settings come from the two saved metadata files. Each run generates four effect patterns per design and baseline. The recalculation selects only global-null rows. The earlier reproduction omitted six diagnostic columns. Drop those columns only from its scratch copy to match the historical summary layout.

```powershell
$common = @('--repetitions','2000','--sample-sizes','1200','--treatment-shares','0.50','--allocation-patterns','varying_by_stratum','--missingness-scenarios','complete_outcomes','--seed','20261210')
& $py -B -m src.evaluation.multi_arm_design_aware_calibration @common --baselines 0.005 0.01 0.02 0.05 0.10 --output-dir reports/generated/rare-event-baseline-sweep
& $py -B -m src.evaluation.multi_arm_design_aware_calibration @common --baselines 0.01 --output-dir reports/generated/rare-event-wald-reproduction
& $py -B -c "import pandas as pd; p='reports/generated/rare-event-wald-reproduction/multi_arm_design_aware_calibration_raw.csv'; df=pd.read_csv(p,dtype=str,keep_default_na=False); df.drop(columns='total_conversions zero_event_cells zero_event_arms estimated_cov_aa estimated_cov_ab estimated_cov_bb'.split()).to_csv(p,index=False)"
& $py -B -m src.evaluation.rare_recalculation
```

Compare the 41 rows against [rare_recalculation.csv](../reports/rare_recalculation.csv). The two archived runs reused some seeds. Keep their results separate.

## Return to the project

```powershell
Pop-Location
$env:PYTHONPATH = $previous
$work.FullName
```

Publication checks verified entry-point imports, argument parsing against saved metadata, and recalculation against local archived inputs. The expensive simulation grids were not rerun for publication. The historical audit describes the earlier seeded replay. No claim of bitwise reproducibility across different dependency versions is made.

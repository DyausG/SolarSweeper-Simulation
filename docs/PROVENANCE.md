# Import scope and preservation

The standalone snapshot contains the original simulator source, EC01 CAD and protocol inputs, the complete locked hardware package, scenario and regression tests, the independent simulation audit and P0-A review trail, the latest plans, and the demo with its render and verification tools. It preserves the existing paths so the simulator can discover EC01 using the same repository-relative layout.

[Import manifest](import-manifest.json) records the original SHA-256 of every imported file and the resulting SHA-256 for each packaging transformation. The audit documents keep their original findings and contain portable links. Copies of selected logs and notes replace machine-specific local paths. One machine-local interpreter path was removed from a Markdown member of the pre-implementation ZIP. The originals in the Capstone workspace remain the authoritative historical evidence.

## Full HTTP capture

The audit's 66 MB HTTP capture is kept as [gzip](../simulation/reports/remediation/P0-A/2026-11-17-review1/http_samples.json.gz). The verification script checks its decompressed SHA-256 against the original. To run the historical UI polling probe, materialize the original filename in an isolated copy. The raw output name is ignored by Git.

```text
python -c "import gzip, pathlib, shutil; p=pathlib.Path('simulation/reports/remediation/P0-A/2026-11-17-review1/http_samples.json'); source=gzip.open(str(p)+'.gz'); output=p.open('xb'); shutil.copyfileobj(source, output); output.close(); source.close()"
```

## Excluded material and historical references

- Caches, bytecode, virtual environments, local databases and temporary workspaces are unnecessary to reproduce a run. Teammate repositories, model weights and datasets are referenced by version for opt-in access.
- Unrelated university deliverables, personal correspondence, procurement records and duplicate root CAD archives stay in Capstone. Crawler planning references are available as a [mechanical summary](OPTION_A_CONTEXT.md). The exact revised crawler assembly and controller release still require authoritative inputs.
- The locked EC01 `sources.md` retains four historical citations to the local design handoff, university reports and October audit index. Those citations refer to the source archive. Byte-for-byte preservation of EC01 takes precedence over rewriting that reference register, and none of those four sources are simulator runtime inputs.
- Historical audit hashes and log paths refer to the environment and version present when each audit ran. Current source line numbers can differ. Some preserved capture tools intentionally write historical filenames if rerun. Use a scratch checkout for those tools.

The checked-in MP4 is small enough for standard Git and a copy is published as a private GitHub release asset for direct download. Compressed HTTP samples and the existing EC01 archives also fit standard Git. No Git LFS installation is required.

`python tools/verify_import.py` verifies the copied files, the decompressed HTTP capture and the locked manifest without writing to any of them. The optional `--original` argument accepts the original Capstone root and checks the original imported paths for preservation.

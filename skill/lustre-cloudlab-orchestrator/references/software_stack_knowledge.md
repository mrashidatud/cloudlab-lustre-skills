# CloudLab Software Stack Knowledge

This reference captures where software is organized on the remote machines, how it is activated, and how to re-validate the state.

## Source Inputs

- Draft bundle provided by user:
  - `/Users/user/Downloads/ExportBlock-24c49e6a-1333-43c9-8f51-8c56a87563d8-Part-1`
- The draft CSVs are category-level only (no per-package rows). Concrete package details come from the screenshots and were validated against a live machine.

## Validation Snapshot

- Validation date: 2026-03-05
- Validation machine: `node0` (`er111.utah.cloudlab.us`)
- Method: SSH to machine, switch to root (`sudo -i`), verify files, binaries, and environment variables.

### Base Platform

- OS: `CentOS Stream release 8`
- Kernel: `4.18.0-553.5.1.el8.x86_64`
- Lustre module: `2.15.5`

### Software Organization

Top-level software layout is under `/custom-install`:

- `benchmarks`
- `hpc-tools`
- `io-profilers`
- `iosense`
- `package-managers`
- `scheduler`
- `scripts`

Common validated paths:

- Benchmarks:
  - `/custom-install/benchmarks/dlio_benchmark`
  - `/custom-install/benchmarks/filebench`
  - `/custom-install/benchmarks/h5bench`
  - `/custom-install/benchmarks/io500`
- HPC tools:
  - `/custom-install/hpc-tools/ADIOS2`
  - `/custom-install/hpc-tools/hdf5-1.14.4-3`
  - `/custom-install/hpc-tools/pnetcdf-1.13.0`
  - `/custom-install/hpc-tools/vol-async`
  - `/custom-install/hpc-tools/mpich-4.3.0`
- Profilers:
  - `/custom-install/io-profilers/darshan-3.4.5` (source tree)
  - `/custom-install/io-profilers/darshan-3.4.6` (source tree)
  - `/custom-install/io-profilers/dxt-explorer`
- Package managers:
  - `/custom-install/package-managers/miniconda3`
  - `/custom-install/package-managers/spack`
- Scheduler:
  - `/custom-install/scheduler/slurm-24.05.3` (source tree)
- Setup scripts:
  - `/custom-install/scripts/benchmark_setup_scripts/*`
  - `/custom-install/scripts/hpc_tools_setup_scripts/*`
  - `/custom-install/scripts/io_profiler_setup_scripts/*`
  - `/custom-install/scripts/lustre_setup_scripts/*`
  - `/custom-install/scripts/package_manager_setup_scripts/*`

### Environment Activation Pattern

On the validated machine, `/root/.bashrc` is the primary activation point and includes:

- GCC toolset activation: `source /opt/rh/gcc-toolset-13/enable`
- Conda activation: `ml_test_env`
- Spack setup script source
- PATH/LD_LIBRARY_PATH exports for MPICH, HDF5, PNetCDF, ADIOS2, VOL-async, h5bench
- Darshan runtime/util PATH exports pointing to `/mnt/<fs>/darshan-<version>/...`

## Known Drift / Caveats

- Draft cluster type/size (`c6525-25g`, old experiment) does not match the current active cluster used by this orchestrator run.
- Darshan source trees under `/custom-install/io-profilers` can exist even when runtime binaries under `/mnt/<fs>/darshan-*` are missing (for example after filesystem reformat before rerunning Darshan setup).
- `sbatch`/`srun` were not on PATH during validation (Slurm source exists, runtime CLI may not be installed/configured).
- `h5cc` and `nf-config` were not found on PATH in the validated environment.

## How To Refresh This Knowledge

Run the skill probe script (root over SSH is handled by the script):

```bash
python3 scripts/software_inventory_probe.py \
  --orchestrator-dir /path/to/orchestrator \
  --machine-id node0
```

Outputs under the orchestrator run root:

- `outputs/software_inventory_<machine_id>.md`
- `outputs/software_inventory_<machine_id>.csv`
- `logs/software_probe_<machine_id>_<timestamp>.log`

You can also run this probe as an optional step in the main workflow using:

- `optional_generate_software_inventory=yes`
- `software_inventory_machine_id=node0`

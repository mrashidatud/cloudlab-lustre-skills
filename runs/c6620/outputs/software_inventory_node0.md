# Software Inventory Probe (node0)

- Probe timestamp: 2026-03-05 03:43:53 
- Hostname: er111.utah.cloudlab.us
- OS: CentOS Stream release 8
- Kernel: 4.18.0-553.5.1.el8.x86_64
- Lustre module version: 2.15.5
- Probe log: `/Users/user/dirlab/repos/hpc-io-stack-tuning/cloudlab_executions/utilities/c6620/lustre_setup_logs/software_probe_node0_20260305_034336.log`

## /custom-install Top-Level Layout

- `benchmarks`
- `hpc-tools`
- `io-profilers`
- `iosense`
- `package-managers`
- `scheduler`
- `scripts`

## Expected Paths (Draft-Aligned + Current Runtime)

| Category | Item | Status | Path/Value | Detail |
| --- | --- | --- | --- | --- |
| benchmarks | dlio_benchmark | present | `/custom-install/benchmarks/dlio_benchmark` | dir |
| benchmarks | filebench | present | `/custom-install/benchmarks/filebench` | dir |
| benchmarks | h5bench | present | `/custom-install/benchmarks/h5bench` | dir |
| benchmarks | io500 | present | `/custom-install/benchmarks/io500` | dir |
| hpc-tools | ADIOS2 | present | `/custom-install/hpc-tools/ADIOS2` | dir |
| hpc-tools | hdf5-1.14.4-3 | present | `/custom-install/hpc-tools/hdf5-1.14.4-3` | dir |
| hpc-tools | pnetcdf-1.13.0 | present | `/custom-install/hpc-tools/pnetcdf-1.13.0` | dir |
| hpc-tools | vol-async | present | `/custom-install/hpc-tools/vol-async` | dir |
| hpc-tools | mpich-4.3.0 | present | `/custom-install/hpc-tools/mpich-4.3.0` | dir |
| io-profilers | darshan-3.4.5 source | present | `/custom-install/io-profilers/darshan-3.4.5` | dir |
| io-profilers | darshan-3.4.6 source | present | `/custom-install/io-profilers/darshan-3.4.6` | dir |
| io-profilers | dxt-explorer | present | `/custom-install/io-profilers/dxt-explorer` | dir |
| package-managers | miniconda3 | present | `/custom-install/package-managers/miniconda3` | dir |
| package-managers | spack | present | `/custom-install/package-managers/spack` | dir |
| scheduler | slurm-24.05.3 source | present | `/custom-install/scheduler/slurm-24.05.3` | dir |
| scripts | setup scripts root | present | `/custom-install/scripts` | dir |
| io-profilers | darshan-runtime current | missing | `/mnt/hasanfs/darshan-3.4.7/darshan-runtime/install/lib/libdarshan.so` | none |
| io-profilers | darshan-util current | missing | `/mnt/hasanfs/darshan-3.4.7/darshan-util/install/bin/darshan-parser` | none |

## Binary Availability

| Category | Item | Status | Path/Value | Detail |
| --- | --- | --- | --- | --- |
| cli | python3 | present | `/custom-install/package-managers/miniconda3/envs/ml_test_env/bin/python3` | Python 3.10.14 |
| cli | pip3 | present | `/custom-install/package-managers/miniconda3/envs/ml_test_env/bin/pip3` | pip 24.2 from /custom-install/package-managers/miniconda3/envs/ml_test_env/lib/python3.10/site-packages/pip (python 3.10) |
| cli | gcc | present | `/opt/rh/gcc-toolset-13/root/usr/bin/gcc` | gcc (GCC) 13.2.1 20231205 (Red Hat 13.2.1-6) |
| cli | g++ | present | `/opt/rh/gcc-toolset-13/root/usr/bin/g++` | g++ (GCC) 13.2.1 20231205 (Red Hat 13.2.1-6) |
| cli | gfortran | present | `/opt/rh/gcc-toolset-13/root/usr/bin/gfortran` | GNU Fortran (GCC) 13.2.1 20231205 (Red Hat 13.2.1-6) |
| cli | cmake | present | `/bin/cmake` | cmake version 3.26.5 |
| cli | spack | present | `spack` | 0.23.0.dev0 (6df831ef00bec38d7f5f0cf5d1fb0c53e4573aa0) |
| cli | conda | present | `/custom-install/package-managers/miniconda3/condabin/conda` | conda 24.7.1 |
| cli | mpicc | present | `/custom-install/hpc-tools/mpich-4.3.0/install/bin/mpicc` | gcc (GCC) 13.2.1 20231205 (Red Hat 13.2.1-6) |
| cli | mpiexec | present | `/custom-install/hpc-tools/mpich-4.3.0/install/bin/mpiexec` | HYDRA build details: |
| cli | h5pcc | present | `/custom-install/hpc-tools/hdf5-1.14.4-3/install/bin/h5pcc` | gcc (GCC) 13.2.1 20231205 (Red Hat 13.2.1-6) |
| cli | h5cc | missing | `` |  |
| cli | adios2-config | present | `/custom-install/hpc-tools/ADIOS2/install/bin/adios2-config` | ADIOS 2.10.0.428 |
| cli | nf-config | missing | `` |  |
| cli | sbatch | missing | `` |  |
| cli | srun | missing | `` |  |

## Environment Variables

| Category | Item | Status | Path/Value | Detail |
| --- | --- | --- | --- | --- |
| environment | PATH | set | `/custom-install/benchmarks/h5bench/build:/custom-install/hpc-tools/ADIOS2/install/bin:/custom-install/hpc-tools/hdf5-1.14.4-3/install/bin:/custom-install/hpc-tools/pnetcdf-1.13.0/install/bin:/mnt/hasanfs/darshan-3.4.7/darshan-util/install/bin:/mnt/hasanfs/darshan-3.4.7/darshan-runtime/install/bin:/custom-install/hpc-tools/mpich-4.3.0/install/bin:/custom-install/package-managers/spack/bin:/opt/rh/gcc-toolset-13/root/usr/bin:/custom-install/package-managers/miniconda3/envs/ml_test_env/bin:/custom-install/package-managers/miniconda3/condabin:/usr/share/Modules/bin:/usr/local/sbin:/sbin:/bin:/usr/sbin:/usr/bin::/root/bin` |  |
| environment | LD_LIBRARY_PATH | set | `/custom-install/benchmarks/h5bench/build/lib:/custom-install/hpc-tools/ADIOS2/install/lib:/custom-install/scheduler/slurm-24.05.3/install/lib:/custom-install/hpc-tools/vol-async/install/lib:/custom-install/hpc-tools/hdf5-1.14.4-3/install/lib:/custom-install/hpc-tools/vol-async/argobots/install/lib:/custom-install/hpc-tools/pnetcdf-1.13.0/install/lib:/mnt/hasanfs/darshan-3.4.7/darshan-util/install/lib:/mnt/hasanfs/darshan-3.4.7/darshan-runtime/install/lib:/custom-install/hpc-tools/mpich-4.3.0/install/lib:/opt/rh/gcc-toolset-13/root/usr/lib64:/opt/rh/gcc-toolset-13/root/usr/lib:` |  |
| environment | PYTHONPATH | set | `/custom-install/hpc-tools/ADIOS2/install/lib/python3.10/site-packages:` |  |
| environment | SPACK_ROOT | set | `/custom-install/package-managers/spack` |  |
| environment | CONDA_PREFIX | set | `/custom-install/package-managers/miniconda3/envs/ml_test_env` |  |
| environment | HDF5_DIR | set | `/custom-install/hpc-tools/hdf5-1.14.4-3/install` |  |
| environment | ADIOS2_DIR | set | `/custom-install/hpc-tools/ADIOS2/install` |  |

## Setup Scripts

| Category | Item | Status | Path/Value | Detail |
| --- | --- | --- | --- | --- |
| scripts | filebench_setup.sh | present | `/custom-install/scripts/benchmark_setup_scripts/filebench_setup.sh` |  |
| scripts | install_ior_mdtest.sh | present | `/custom-install/scripts/benchmark_setup_scripts/install_ior_mdtest.sh` |  |
| scripts | adios2_setup.sh | present | `/custom-install/scripts/hpc_tools_setup_scripts/adios2_setup.sh` |  |
| scripts | async_vol_setup.sh | present | `/custom-install/scripts/hpc_tools_setup_scripts/async_vol_setup.sh` |  |
| scripts | hdf5_setup.sh | present | `/custom-install/scripts/hpc_tools_setup_scripts/hdf5_setup.sh` |  |
| scripts | mpich_setup.sh | present | `/custom-install/scripts/hpc_tools_setup_scripts/mpich_setup.sh` |  |
| scripts | pnetcdf_setup.sh | present | `/custom-install/scripts/hpc_tools_setup_scripts/pnetcdf_setup.sh` |  |
| scripts | darshan_runtime_setup.sh | present | `/custom-install/scripts/io_profiler_setup_scripts/darshan_runtime_setup.sh` |  |
| scripts | darshan_util_setup.sh | present | `/custom-install/scripts/io_profiler_setup_scripts/darshan_util_setup.sh` |  |
| scripts | install_client.sh | present | `/custom-install/scripts/lustre_setup_scripts/install_client.sh` |  |
| scripts | setup_client.sh | present | `/custom-install/scripts/lustre_setup_scripts/setup_client.sh` |  |
| scripts | tmp_yum_repo.sh | present | `/custom-install/scripts/lustre_setup_scripts/tmp_yum_repo.sh` |  |
| scripts | conda_setup.sh | present | `/custom-install/scripts/package_manager_setup_scripts/conda_setup.sh` |  |

## Notes

- Darshan runtime under `/mnt/<fs>/darshan-3.4.7` is missing on this probe target; rerun Darshan setup if profiling tools are expected.
- Missing binaries in active environment: h5cc, nf-config, sbatch, srun

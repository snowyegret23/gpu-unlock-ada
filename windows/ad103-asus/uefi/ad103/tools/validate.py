import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
LOCAL = ROOT.parents[1] / 'local'
HEADERS = ROOT.parents[2] / 'ad103-msi/uefi/vendor/edk2'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gcc', required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads((BUILD / 'experimental-manifest.json').read_text(encoding='utf-8-sig'))
    for name, expected in manifest['source_hashes'].items():
        if digest(ROOT / name) != expected:
            raise ValueError('Source changed since build: ' + name)
    for path, field in ((LOCAL / 'profile.json', 'profile_sha256'),
                        (LOCAL / 'unlock-boot-profile.h', 'private_header_sha256'),
                        (LOCAL / 'reviewed-inputs.json', 'reviewed_inputs_sha256'),
                        (LOCAL / 'reviewed-inputs.h', 'reviewed_header_sha256'),
                        (BUILD / 'AD103-EXPERIMENTAL.EFI', 'sha256')):
        if digest(path) != manifest[field]:
            raise ValueError('Build input/artifact changed: ' + str(path))
    headers = json.loads((HEADERS / 'headers.json').read_text(encoding='utf-8-sig'))['files']
    for name, expected in headers.items():
        if digest(HEADERS / name) != expected:
            raise ValueError('EDK2 input changed: ' + name)
    flags = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
             '-Wno-misleading-indentation', '-D_CRT_SECURE_NO_WARNINGS', '-D__KERNEL__',
             '-DGU_UEFI_PORT', '-DGU_AD103_TRANSACTION', '-DGU_ENTRY_LATCHED_SS1_FULL',
             '-Icompat', '-I' + str(HEADERS / 'Include'), '-I' + str(HEADERS / 'Include/X64')]
    core = ['port.c', 'compat.c', 'checks.c', 'profile.c', 'sha256.c',
            'vendor/unlock_610.c', 'vendor/prep_610.c', 'vendor/layout_610.c',
            'vendor/vbios_610.c', 'vendor/gfw_eval.c']
    capture = LOCAL / 'captures/CAP0001-extracted'
    assets = LOCAL / 'assets-610.43.03'
    cases = [
        ('transaction', 'efi_transaction', core, [capture / 'physical-prom.bin', assets]),
        ('guards', 'guards', core, [capture / 'physical-prom.bin', assets]),
        ('ownership', 'msi_release', ['sha256.c', 'format.c'], [capture]),
        ('app-flow', 'app_flow', [], []),
        ('boot-io', 'boot_io', ['sha256.c', 'format.c'], [LOCAL / 'bootmgfw-test.efi', assets]),
    ]
    reports = {}
    env = dict(os.environ, PATH=str(args.gcc.parent) + os.pathsep + os.environ['PATH'])
    for label, source, extra, inputs in cases:
        exe = BUILD / ('test-' + source + '.exe')
        subprocess.run([str(args.gcc), *flags, 'tests/test_' + source + '.c', *extra, '-o', str(exe)],
                       cwd=ROOT, env=env, check=True)
        log = BUILD / (source + '.log')
        with log.open('wb') as stream:
            result = subprocess.run([str(exe), *map(str, inputs)], cwd=ROOT, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT)
        report = {'result': result.returncode, 'log': log.name, 'log_sha256': digest(log),
                  'executable_sha256': digest(exe), 'hardware_tested': False}
        name = label + '-validation.json'
        (BUILD / name).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        if result.returncode:
            raise RuntimeError(label + ' failed; inspect ' + str(log))
        reports[name] = digest(BUILD / name)
        print(label + ': ' + log.read_text(encoding='utf-8').splitlines()[-1], flush=True)
    validation = {'binary_sha256': manifest['sha256'], 'source_hashes': manifest['source_hashes'],
                  'profile_sha256': manifest['profile_sha256'], 'hardware_tested': False,
                  'reviewed_inputs_sha256': manifest['reviewed_inputs_sha256'],
                  'reviewed_header_sha256': manifest['reviewed_header_sha256'],
                  'headers_sha256': digest(HEADERS / 'headers.json'), 'report_sha256': reports,
                  'gcc_sha256': digest(args.gcc),
                  'capture_sha256': digest(LOCAL / 'captures/CAP0001.JSON')}
    (BUILD / 'validation-manifest.json').write_text(json.dumps(validation, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

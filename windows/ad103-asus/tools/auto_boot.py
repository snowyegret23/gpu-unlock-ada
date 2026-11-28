from datetime import datetime, timezone
import json
import re
import struct

import probe_boot as probe
import unlock_boot as unlock


def reserve_next(firmware):
    profile, volume = probe.environment()
    state = probe.read_json(unlock.STATE)
    order, _, candidate = probe.inventory(firmware, profile)
    name = state.get('boot_option')
    if state.get('persistent') or not re.fullmatch(r'Boot8F[89A-F][0-9A-F]', name or ''):
        raise ValueError('Expected an owned one-time installation; BootOrder mode is not supported')
    if order.hex() != state['boot_order'] or candidate[0] != state['windows_option']:
        raise ValueError('Windows boot selection changed')
    expected = unlock.experimental_option(candidate[1])
    if state['option_hex'] != expected.hex() or firmware.read(name) != expected:
        raise ValueError('Owned EFI option changed')
    if firmware.read('SecureBoot') != b'\0':
        raise ValueError('Secure Boot must remain disabled')
    windows = firmware.read(candidate[0])
    binary, manifest = unlock.verified_build()
    folder = volume / 'EFI/gpu-unlock'
    unlock.check_assets(folder / 'assets')
    if (state['sha256'] != manifest['sha256'] or (folder / unlock.BINARY).read_bytes() != binary or
            probe.read_json(folder / 'manifest.json') != manifest):
        raise ValueError('Staged installation differs from the validated build')
    token = struct.pack('<H', int(name[4:], 16))
    next_boot = firmware.read('BootNext')
    try:
        if next_boot is None:
            if (firmware.read('BootOrder') != order or firmware.read(candidate[0]) != windows or
                    firmware.read(name) != expected or firmware.read('SecureBoot') != b'\0' or
                    firmware.read('BootNext') is not None):
                raise ValueError('Boot state changed during inspection')
            firmware.write('BootNext', token)
        observed = firmware.read('BootNext')
        if observed != (token if next_boot is None else next_boot):
            raise ValueError('BootNext readback changed')
        if firmware.read('BootOrder') != order or firmware.read(candidate[0]) != windows:
            raise ValueError('Windows boot state changed during reservation')
    except Exception:
        if next_boot is None and firmware.read('BootNext') == token:
            firmware.write('BootNext', b'')
        raise
    return dict(result=0, boot_option=name, boot_order=order.hex(),
                boot_current=(firmware.read('BootCurrent') or b'').hex(),
                boot_next=observed.hex() if observed else None,
                next_unlock_reserved=observed == token,
                other_bootnext_preserved=next_boot not in (None, token),
                gpu_health_checked=False, previous_run_checked=False,
                efi_sha256=manifest['sha256'], automatic_delay_seconds=5)


def main():
    try:
        result = reserve_next(unlock.Firmware())
    except Exception as error:
        result = dict(result=1, error=str(error), next_unlock_reserved=False)
    result['utc'] = datetime.now(timezone.utc).isoformat()
    probe.save_json(probe.LOCAL / 'auto-boot-status.json', result)
    print(json.dumps(result, indent=2))
    return result['result']


if __name__ == '__main__':
    raise SystemExit(main())

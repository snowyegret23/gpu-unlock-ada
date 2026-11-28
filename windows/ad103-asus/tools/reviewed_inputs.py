import json
from pathlib import Path
import re

LOCAL = Path(__file__).resolve().parents[1] / 'local'
PINS = LOCAL / 'reviewed-inputs.json'
HEADER = LOCAL / 'reviewed-inputs.h'


def load(path=PINS):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('schema') != 1 or data.get('reviewed') is not True:
        raise ValueError('An explicitly reviewed private input manifest is required')
    for field in ('capture_sha256', 'capture_build_id', 'physical_prom_sha256'):
        value = data.get(field)
        if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value) or len(set(value)) == 1:
            raise ValueError('Missing or placeholder private input: ' + field)
    return data


def header_text(pins):
    return '#define GU_REVIEWED_PROM_SHA256 "' + pins['physical_prom_sha256'] + '"\n'


def verify_header(pins):
    if HEADER.read_text(encoding='ascii') != header_text(pins):
        raise ValueError('Private ROM header differs from the reviewed manifest')


if __name__ == '__main__':
    pins = load()
    if not HEADER.exists():
        with HEADER.open('x', encoding='ascii', newline='\n') as stream:
            stream.write(header_text(pins))
    verify_header(pins)
    print('Verified private ROM build input; no input identity was auto-detected.')

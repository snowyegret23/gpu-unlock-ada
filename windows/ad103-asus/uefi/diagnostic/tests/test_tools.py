import copy
import importlib.util
import json
from pathlib import Path
import struct
import unittest
import tempfile
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]


def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'tools'/f'{name}.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify=load('verify')
analyze=load('analyze')
boot_spec=importlib.util.spec_from_file_location('probe_boot',ROOT.parents[1]/'tools/probe_boot.py')
boot=importlib.util.module_from_spec(boot_spec)
boot_spec.loader.exec_module(boot)


class ToolTests(unittest.TestCase):
    def test_boot_option_requires_exact_partition(self):
        profile = dict(esp_guid=str(uuid.uuid4()), esp_partition=1,
                       esp_start_lba=2048, esp_size_lba=409600)
        hd = struct.pack('<BBHIQQ', 4, 1, 42, 1, 2048, 409600)
        hd += uuid.UUID(profile['esp_guid']).bytes_le + b'\2\2'
        filename = '\\EFI\\Microsoft\\Boot\\bootmgfw.efi\0'.encode('utf-16-le')
        path = hd + struct.pack('<BBH', 4, 4, 4 + len(filename)) + filename + b'\x7f\xff\4\0'
        original = struct.pack('<IH', 1, len(path)) + 'Windows Boot Manager\0'.encode('utf-16-le') + path
        option = boot.option_for_probe(original, profile)
        self.assertEqual(boot.decode_option(option)[2][0][2], hd)
        self.assertIn(boot.EFI_PATH.encode('utf-16-le'), option)
        for name, value in [('esp_guid', str(uuid.uuid4())), ('esp_partition', 2),
                            ('esp_start_lba', 4096), ('esp_size_lba', 819200)]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                boot.option_for_probe(original, {**profile, name: value})

    def test_arm_and_cancel_preserve_other_boots(self):
        class FirmwareMock:
            def __init__(self):
                self.values = {'BootOrder': b'\1\0', 'SecureBoot': b'\0'}
                self.writes = []
            def read(self, name):
                return self.values.get(name)
            def write(self, name, data):
                self.writes.append((name, data))
                if data:
                    self.values[name] = data
                else:
                    self.values.pop(name, None)
        fw = FirmwareMock()
        with tempfile.TemporaryDirectory() as directory:
            volume = Path(directory)
            folder = volume / 'EFI/gpu-unlock-probe'
            folder.mkdir(parents=True)
            binary = b'tested-image'
            (folder / 'AD103-PROBE.EFI').write_bytes(binary)
            state_path = volume / 'state.json'
            initial = dict(boot_order='0100', option_hex='aabb', sha256=boot.digest(binary),
                           boot_option=None, windows_option='Boot0001')
            manifest = dict(sha256=boot.digest(binary))
            with patch.object(boot, 'STATE', state_path), patch.object(boot, 'environment', return_value=({}, volume)), \
                 patch.object(boot, 'Firmware', return_value=fw), \
                 patch.object(boot, 'inventory', return_value=(b'\1\0', [], ('Boot0001', b'\xaa\xbb'))), \
                 patch.object(boot, 'verified_build', return_value=(binary, manifest)):
                boot.save_json(state_path, initial)
                fw.values['SecureBoot'] = b'\1'
                with patch('sys.argv', ['probe_boot', 'arm']), self.assertRaisesRegex(ValueError, 'Secure Boot'):
                    boot.main()
                self.assertFalse(fw.writes)
                fw.values['SecureBoot'] = b'\0'
                fw.values['BootNext'] = b'\2\0'
                with patch('sys.argv', ['probe_boot', 'arm']), self.assertRaises(ValueError):
                    boot.main()
                self.assertFalse(fw.writes)
                del fw.values['BootNext']
                with patch('sys.argv', ['probe_boot', 'arm']):
                    boot.main()
                self.assertEqual(fw.read('BootNext'), b'\0\x8f')
                self.assertEqual(fw.read('BootOrder'), b'\1\0')
                fw.values['BootNext'] = b'\2\0'
                with patch('sys.argv', ['probe_boot', 'cancel']):
                    boot.main()
                self.assertEqual(fw.read('BootNext'), b'\2\0')
                self.assertIsNone(fw.read('Boot8F00'))
                self.assertEqual(fw.read('BootOrder'), b'\1\0')

    def test_run_status(self):
        for filename in ('host-status.json','host-failed-status.json'):
            raw=(ROOT/'build'/filename).read_bytes()
            data=json.loads(raw)
            result=boot.status_summary(raw,data['build_id'])
            self.assertFalse(result['unlock_ready'])
            self.assertTrue(result['status_log_only'])
            self.assertEqual(result['stage'],'finished' if filename=='host-status.json' else 'physical_prom')
            self.assertEqual(result['efi_status'],'0x0000000000000000' if filename=='host-status.json' else '0x8000000000000007')
            for field,value in (('gpu_writes',True),('build_id','wrong'),('requested',32769),('write_offset',-1),('transferred',True)):
                changed=copy.deepcopy(data);changed[field]=value
                with self.subTest(field=field),self.assertRaises(ValueError):
                    boot.status_summary(json.dumps(changed).encode(),data['build_id'])

    def test_pe_accepts_built_image(self):
        verify.validate_pe((ROOT/'build/AD103-PROBE.EFI').read_bytes())

    def test_pe_rejects_mutations(self):
        original=(ROOT/'build/AD103-PROBE.EFI').read_bytes()
        pe=struct.unpack_from('<I',original,0x3c)[0]
        opt=pe+24
        cases=[(0,b'ZZ'),(pe+4,struct.pack('<H',0x14c)),
               (opt+68,struct.pack('<H',3)),(opt+16,b'\0'*4),
               (opt+112+8,struct.pack('<II',0x1000,64)),
               (opt+112+5*8,b'\0'*8),(opt+112+9*8,struct.pack('<II',0x1000,64)),
               (opt+112+14*8,struct.pack('<II',0x1000,64)),
               (0x3c,struct.pack('<I',0xffffffff))]
        for offset,patch in cases:
            with self.subTest(offset=offset):
                data=bytearray(original);data[offset:offset+len(patch)]=patch
                with self.assertRaises(ValueError):
                    verify.validate_pe(data)
        with self.assertRaises(ValueError):
            verify.validate_pe(original[:100])

    def test_source_rejects_forbidden_calls(self):
        for call in ('pci->Pci.Write(', 'pci->Mem.Read(', 'pci->Map(',
                     'bs->DisconnectController(', 'rs->SetVariable(', 'gop->SetMode('):
            with self.subTest(call=call),self.assertRaises(ValueError):
                verify.validate_source(call)

    def test_capture_accepts_mock_as_inventory_only(self):
        data=json.loads((ROOT/'build/host-capture.json').read_text(encoding="utf-8"))
        result=analyze.analyze(data,data['build_id'])
        self.assertTrue(result['identity_observed'])
        self.assertEqual(result['target_gops'],1)
        self.assertFalse(result['unlock_ready'])
        self.assertFalse(result['hardware_support_validated'])
        self.assertTrue(result['register_snapshot_complete'])
        self.assertEqual(len(data['cached_rom_hex']),300032)
        self.assertTrue(result['physical_prom_complete'])
        self.assertEqual(len(data['config256']),512)
        data=json.loads((ROOT/'build/host-badf-capture.json').read_text(encoding='utf-8'))
        result=analyze.analyze(data,data['build_id'])
        self.assertFalse(result['register_snapshot_complete'])
        self.assertFalse(result['unlock_ready'])
        self.assertTrue(result['physical_prom_complete'])

    def test_capture_rejects_mutations(self):
        data=json.loads((ROOT/'build/host-capture.json').read_text(encoding="utf-8"))
        partial=json.loads((ROOT/'build/host-incomplete.json').read_text(encoding="utf-8"))
        self.assertFalse(partial['capture_complete'])
        self.assertEqual(partial['last_completed_stage'],'boot_variables')
        with self.assertRaisesRegex(ValueError,'Incomplete checkpoint'):
            analyze.analyze(partial,partial['build_id'])
        for flag in (None,False,1,'true'):
            changed=copy.deepcopy(data);changed['capture_complete']=flag
            with self.subTest(completion=flag),self.assertRaises(ValueError):
                analyze.analyze(changed,data['build_id'])
        with self.assertRaises(ValueError):
            analyze.analyze(data,'incorrect-build')
        for field in ('gpu_writes','unlock_attempted','hardware_support_validated'):
            changed=copy.deepcopy(data);changed[field]=True
            with self.subTest(field=field),self.assertRaises(ValueError):
                analyze.analyze(changed,data['build_id'])
        changed=copy.deepcopy(data);changed['target_id_count']=2
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])

        changed=copy.deepcopy(data);changed['display_devices'][0]['config64']='00'*64
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])
        changed=copy.deepcopy(data);changed['cached_rom_hex']='00'+changed['cached_rom_hex'][2:]
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])
        changed=copy.deepcopy(data);changed['display_devices'][0]['cached_efi_rom']['size']=2*1024*1024
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])
        changed=copy.deepcopy(data);changed['register_snapshot']['read_attempts']=999
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])
        changed=copy.deepcopy(data);changed['physical_prom']['hex']='00'+changed['physical_prom']['hex'][2:]
        with self.assertRaises(ValueError):
            analyze.analyze(changed,data['build_id'])
    def test_driver_code_hash(self):
        import hashlib
        data=json.loads((ROOT/'build/host-capture.json').read_text(encoding="utf-8"))
        data['platform']={'available':True,'handles':[], 'handle_count':0,'edge_count':0,
                         'gpu_agents':[{'code':{'length':1,'hex':'00','loaded_sha256':hashlib.sha256(b'\0').hexdigest()}}],
                         'complete':False,'atomic_snapshot':False,'release_authorized':False}
        self.assertEqual(analyze.analyze(data,data['build_id'])['driver_code_captures_verified'],1)
        data['platform']['gpu_agents'][0]['code']['hex']='01'
        with self.assertRaises(ValueError):
            analyze.analyze(data,data['build_id'])


class ReviewedInputTests(unittest.TestCase):
    def test_review_required_and_placeholders_rejected(self):
        spec=importlib.util.spec_from_file_location('reviewed_inputs',ROOT.parents[1]/'tools/reviewed_inputs.py')
        inputs=importlib.util.module_from_spec(spec);spec.loader.exec_module(inputs)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'pins.json'
            with self.assertRaises(FileNotFoundError): inputs.load(path)
            pins=dict(schema=1,reviewed=True,capture_sha256='ab'*32,
                      capture_build_id='cd'*32,physical_prom_sha256='ef'*32)
            path.write_text(json.dumps(pins),encoding='utf-8')
            self.assertEqual(inputs.load(path),pins)
            for field in ('capture_sha256','capture_build_id','physical_prom_sha256'):
                for value in (None,'0'*64,'REVIEW_REQUIRED','ab'*31,'GG'*32):
                    changed=dict(pins);changed[field]=value
                    path.write_text(json.dumps(changed),encoding='utf-8')
                    with self.assertRaises(ValueError): inputs.load(path)
            pins['reviewed']=False
            path.write_text(json.dumps(pins),encoding='utf-8')
            with self.assertRaises(ValueError): inputs.load(path)

    def test_private_header_must_match(self):
        spec=importlib.util.spec_from_file_location('reviewed_inputs',ROOT.parents[1]/'tools/reviewed_inputs.py')
        inputs=importlib.util.module_from_spec(spec);spec.loader.exec_module(inputs)
        with tempfile.TemporaryDirectory() as directory:
            inputs.HEADER=Path(directory)/'pins.h'
            pins=dict(physical_prom_sha256='ab'*32)
            inputs.HEADER.write_text(inputs.header_text(pins),encoding='ascii')
            inputs.verify_header(pins)
            inputs.HEADER.write_text('#define GU_REVIEWED_PROM_SHA256 "wrong"\n',encoding='ascii')
            with self.assertRaises(ValueError): inputs.verify_header(pins)



if __name__=='__main__':
    unittest.main()

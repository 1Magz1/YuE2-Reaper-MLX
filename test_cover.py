"""Cover/Hum integration: isolated API fixtures; no network or model execution."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bridge
import localization
import transcription

JOB_ID = 'a' * 32
UPLOAD_ID = 'b' * 32


class CoverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(localization.set_language, 'en')
        self.folder = Path(self.temp.name)
        self.audio = self.folder / 'test "фраза".wav'
        self.audio.write_bytes(b'fixture audio bytes')
        for key, val in dict(style='test style', lyrics='[Intro]', title='', preset='fast',
                             budget='8', low='on', seed='42', output='audio',
                             cover_mode='cover', cover_task='melody-full').items():
            self.put(key, val)
        self.put('sources', f'Fixture\t{self.audio}\t0\t0\t0')
        self.status = {'models': {'present': True}, 'cover': {'available': True},
                       'hum': {'available': True, 'adapters': []}}
        self.api = []
        self.uploads = []
        self.start_patch(bridge, 'ensure_server', return_value=self.status)
        self.configure = self.start_patch(bridge, 'configure')
        self.start_patch(bridge, 'request', side_effect=self.request)
        self.start_patch(bridge.OPENER, 'open', side_effect=self.open_upload)
        self.download = self.start_patch(bridge, 'download', return_value=self.folder/'result.flac')
        self.start_patch(bridge.time, 'sleep')

    def start_patch(self, target, name, **kwargs):
        p = patch.object(target, name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def put(self, key, value):
        (self.folder/(key+'.txt')).write_text(value, encoding='utf-8')

    def request(self, path, method='GET', payload=None):
        self.api.append((path, method, payload))
        if path == '/api/jobs':
            return {'job': {'id': JOB_ID, 'status': 'queued'}}
        if path == f'/api/jobs/{JOB_ID}':
            return {'job': {'id': JOB_ID, 'status': 'done', 'timing': {'audio_seconds': 5}}}
        self.fail(f'Unexpected API request: {path}')

    def open_upload(self, req, timeout):
        self.assertEqual(req.full_url, bridge.BASE+'/api/upload')
        self.assertEqual(req.get_method(), 'POST')
        data = b''.join(req.data)
        self.assertEqual(int(req.get_header('Content-length')), len(data))
        boundary = req.get_header('Content-type').split('boundary=')[1].encode()
        self.assertTrue(data.startswith(b'--'+boundary+b'\r\n'))
        self.assertTrue(data.endswith(b'\r\n--'+boundary+b'--\r\n'))
        self.assertIn(b'name="file"; filename="', data)
        self.uploads.append(data)
        return io.BytesIO(json.dumps({'upload_id': UPLOAD_ID}).encode())

    def state(self):
        return (self.folder/'state.txt').read_text()

    def test_native_cover_file(self):
        bridge.run(self.folder, 'cover')
        self.assertIn(self.audio.read_bytes(), self.uploads[0])
        self.assertIn('test _фраза_.wav'.encode(), self.uploads[0])
        self.assertEqual(self.api[0], ('/api/jobs', 'POST', {
            'kind': 'cover', 'preset': 'fast', 'params': {'style': 'test style', 'lyrics': '[Intro]',
                'title': self.audio.stem, 'seed': 42, 'upload_id': UPLOAD_ID,
                'task': 'melody-full', 'mode': 'cover'}}))
        self.download.assert_called_once_with(JOB_ID, self.folder)
        self.assertIn('state=done', self.state())
        self.assertIn('seconds=5', self.state())

    def test_selected_item_clip_and_both_output(self):
        self.put('sources', f'Clip\t{self.audio}\t1.5\t3\t9')
        self.put('cover_mode', 'continue')
        self.put('cover_task', 'melody-vocal')
        self.put('output', 'both')
        def crop(source, dest, folder, env, log):
            self.assertEqual((source.offset, source.length), (1.5, 3))
            dest.write_bytes(b'only selected clip')
        clip = self.start_patch(transcription, 'clip_audio', side_effect=crop)
        self.start_patch(bridge.midi_export, 'converter')
        self.start_patch(bridge, 'fetch_score', return_value='fixture score sentinel')
        export = self.start_patch(bridge.midi_export, 'export', return_value={'notes': 'fixture.tsv', 'tracks': 1})
        bridge.run(self.folder, 'cover')
        clip.assert_called_once()
        self.assertIn(b'only selected clip', self.uploads[0])
        self.assertNotIn(self.audio.read_bytes(), self.uploads[0])
        self.assertEqual(self.api[0][2]['params']['task'], 'melody-vocal')
        self.assertEqual(self.api[0][2]['params']['mode'], 'continue')
        export.assert_called_once()
        self.assertIn('notes=fixture.tsv', self.state())

    def test_cover_unavailable(self):
        self.status['cover'] = {'available': False, 'reasons': ['missing fixture model']}
        with self.assertRaisesRegex(RuntimeError, 'Install_Transcription.command'):
            bridge.run(self.folder, 'cover')
        self.configure.assert_not_called()
        self.assertFalse(self.api or self.uploads)

    def test_continue_rejects_full(self):
        self.put('cover_mode', 'continue')
        self.put('cover_task', 'full')
        with self.assertRaisesRegex(ValueError, 'Invalid Cover options'):
            bridge.run(self.folder, 'cover')
        self.assertFalse(self.api or self.uploads)

    def test_cancel_before_submit(self):
        (self.folder/'cancel').touch()
        bridge.run(self.folder, 'cover')
        self.assertIn('state=cancelled', self.state())
        self.assertFalse(self.api or self.uploads)

    def test_cancel_after_upload_prevents_job(self):
        def upload(path, folder):
            (folder/'cancel').touch()
            return UPLOAD_ID
        self.start_patch(bridge, 'upload_audio', side_effect=upload)
        bridge.run(self.folder, 'cover')
        self.assertIn('state=cancelled', self.state())
        self.assertFalse(self.api)

    def test_unsupported_file(self):
        self.audio.write_bytes(b'')
        with self.assertRaisesRegex(ValueError, 'non-empty'):
            bridge.run(self.folder, 'cover')
        self.assertFalse(self.api or self.uploads)

    def test_hum_continues_user_recording(self):
        self.put('hum_melody', 'continue')
        bridge.run(self.folder, 'hum')
        self.assertIn(self.audio.read_bytes(), self.uploads[0])
        self.assertEqual(self.api[0], ('/api/jobs', 'POST', {
            'kind': 'hum', 'preset': 'fast', 'params': {'style': 'test style', 'lyrics': '[Intro]',
                'title': self.audio.stem, 'seed': 42, 'upload_id': UPLOAD_ID, 'melody': 'continue'}}))
        self.download.assert_called_once_with(JOB_ID, self.folder)
        self.assertIn('state=done', self.state())

    def test_hum_item_whole_melody_with_midi(self):
        self.put('hum_melody', 'hum_only')
        self.put('output', 'both')
        self.put('sources', f'Clip\t{self.audio}\t2\t4\t10')
        def crop(source, dest, folder, env, log):
            self.assertEqual((source.offset, source.length), (2, 4))
            dest.write_bytes(b'only selected hum clip')
        clip = self.start_patch(transcription, 'clip_audio', side_effect=crop)
        self.start_patch(bridge.midi_export, 'converter')
        self.start_patch(bridge, 'fetch_score', return_value='fixture score sentinel')
        export = self.start_patch(bridge.midi_export, 'export', return_value={'notes': 'fixture.tsv', 'tracks': 1})
        bridge.run(self.folder, 'hum')
        clip.assert_called_once()
        self.assertIn(b'only selected hum clip', self.uploads[0])
        params = self.api[0][2]['params']
        self.assertEqual(params['melody'], 'hum_only')
        self.assertNotIn('task', params)
        self.assertNotIn('mode', params)
        self.assertNotIn('cot', params)
        export.assert_called_once()
        self.assertIn('notes=fixture.tsv', self.state())

    def test_hum_unavailable_independently_of_cover(self):
        self.status['hum'] = {'available': False, 'reasons': ['librosa not installed']}
        with self.assertRaisesRegex(RuntimeError, 'librosa not installed'):
            bridge.run(self.folder, 'hum')
        self.configure.assert_not_called()
        self.assertFalse(self.api or self.uploads)

    def test_hum_requires_supported_melody(self):
        self.put('hum_melody', 'ignore')
        with self.assertRaisesRegex(ValueError, 'Invalid Hum'):
            bridge.run(self.folder, 'hum')
        self.assertFalse(self.api or self.uploads)

    def test_hum_cancel_after_upload_prevents_submit(self):
        self.put('hum_melody', 'continue')
        def upload(path, folder):
            (folder/'cancel').touch()
            return UPLOAD_ID
        self.start_patch(bridge, 'upload_audio', side_effect=upload)
        bridge.run(self.folder, 'hum')
        self.assertIn('state=cancelled', self.state())
        self.assertFalse(self.api)


if __name__ == '__main__':
    unittest.main()

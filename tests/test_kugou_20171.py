from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from kugou import KugouSnapshot
from kugou_lyrics import local_lyrics, load_song_lyrics, choose_candidate
from test_kugou import krc


class UpdatedCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.song = KugouSnapshot('Fractures', 'ILLENIUM', '', 239301, 10000, True, mode='native')

    def cache(self, name, headers='', content='[1000,2000]<0,1900,0>English words'):
        path = self.folder / name
        path.write_bytes(krc(headers + '\n' + content))
        return path

    def test_updated_client_credits_filename_differs_but_embedded_metadata_proves_identity(self):
        self.cache('ILLENIUM、Nevve - Fractures-' + '1'*32 + '-123-0000000D.krc',
                   '[ar:ILLENIUM]\r\n[ti:Fractures]\r\n[hash:]')
        result = load_song_lyrics(self.song, directories=[self.folder],
                                 request=lambda *_: self.fail('Matching cache must not require network'))
        self.assertEqual(result.source, 'cache')
        self.assertEqual(result.document.lines[0].text, 'English words')
        self.assertEqual(result.document.lines[0].end_ms, 3000)
        self.assertTrue(result.document.lines[0].words)

    def test_title_only_cache_needs_embedded_artist(self):
        self.cache('Fractures.krc', '[ar:ILLENIUM]\n[ti:Fractures]')
        self.assertIsNotNone(local_lyrics(self.song, [self.folder]))
        self.assertIsNone(local_lyrics(replace(self.song, artist='Other'), [self.folder]))

    def test_nonexact_filename_does_not_bypass_song_version_or_artist_checks(self):
        for headers in ('[ar:Other]\n[ti:Fractures]', '[ar:ILLENIUM]\n[ti:Other]',
                        '[ar:ILLENIUM]\n[ti:Fractures (Live)]', '[ti:Fractures]', '[ar:ILLENIUM]', ''):
            with self.subTest(headers=headers):
                self.cache('ILLENIUM、Nevve - Fractures.krc', headers)
                self.assertIsNone(local_lyrics(self.song, [self.folder]))

    def test_native_hash_can_bind_renamed_cache_without_guessing_filename(self):
        self.cache('opaque-cache.krc', '[hash:' + 'a'*32 + ']')
        self.assertIsNotNone(local_lyrics(replace(self.song, lyric_hash='a'*32), [self.folder]))
        self.assertIsNone(local_lyrics(replace(self.song, lyric_hash='b'*32), [self.folder]))
        self.assertIsNone(local_lyrics(self.song, [self.folder]))

    def test_native_hash_is_checked_before_metadata_fallback(self):
        self.cache('ILLENIUM、Nevve - Fractures.krc', '[ar:ILLENIUM]\n[ti:Fractures]\n[hash:'+'b'*32+']')
        self.assertIsNone(local_lyrics(replace(self.song, lyric_hash='a'*32), [self.folder]))

    def test_matching_cache_older_than_eight_other_lyric_versions_is_found(self):
        for index in range(12):
            path = self.cache('ILLENIUM - Fractures-' + f'{index:032x}' + '.krc',
                              '[hash:' + ('a'*32 if index == 0 else 'b'*32) + ']')
            os.utime(path, (100 + index, 100 + index))
        self.assertIsNotNone(local_lyrics(replace(self.song, lyric_hash='a'*32), [self.folder]))

    def test_network_title_alias_keeps_live_versions_distinct(self):
        song = replace(self.song, title='Fractures (裂痕)')
        row = dict(song='Fractures', singer='ILLENIUM', duration=239301, id='123', accesskey='a'*32)
        self.assertEqual(choose_candidate([row], song), row)
        self.assertIsNone(choose_candidate([{**row, 'song':'Fractures (Live)'}], song))
        self.assertIsNone(choose_candidate([{**row, 'singer':'Other'}], song))

    def test_cancelled_cache_scan_does_not_load(self):
        self.cache('Fractures.krc', '[ar:ILLENIUM]\n[ti:Fractures]')
        self.assertIsNone(local_lyrics(self.song, [self.folder], cancelled=lambda: True))

    def test_release_documents_20171_metadata_and_bounds(self):
        root = Path(__file__).resolve().parents[1]
        for name in ('KUGOU.md', 'release/kugou-guide.txt'):
            text = (root / name).read_text(encoding='utf-8')
            for phrase in ('kugou.6', '20.1.71.28046', '缓存内部', '128', '32 MiB'):
                self.assertIn(phrase, text)

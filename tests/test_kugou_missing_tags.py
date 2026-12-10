import struct
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
from kugou_native import NativeLyricsReader, read_timings, validated_timings
from test_kugou_native import BufferMemory

TIMES = tuple((i * 3000, 2000) for i in range(6))


class MissingNativeTagsTests(unittest.TestCase):
    def test_maintenance_docs_describe_proof_and_unavailable_fallback(self):
        root = Path(__file__).resolve().parents[1]
        for name in ('KUGOU.md', 'release/kugou-guide.txt'):
            text = (root / name).read_text(encoding='utf-8')
            for phrase in ('kugou.7', '曲名', '整份', '回退'):
                self.assertIn(phrase, text)
        evidence = json.loads((root / 'docs/research/kugou-missing-tags-20261210.json').read_text(encoding='utf-8'))
        self.assertTrue(evidence['actual_user_closed_window']['passed'])
        self.assertTrue(evidence['actual_user_closed_window']['cold_start_native'])
        self.assertTrue(evidence['packaged_real_playback']['lyric_document_retained'])

    def reader(self, proof=TIMES):
        resolver = Mock(return_value=proof)
        reader = NativeLyricsReader(lambda: 10., resolver)
        reader.process = NS(pid=42)
        reader.objects = [(100, None)]
        reader.retry_at = 100
        return reader, resolver

    def row(self, **changes):
        return dict(title='', artist='', album='', document=200, duration_ms=20000,
                    position_ms=5000, timings=TIMES, lyric_hash='', **changes)

    def media(self, title='Song'):
        return dict(title=title, artist='Singer', album='', playing=True)

    def test_missing_tags_accept_only_full_timing_identity_from_current_cache(self):
        reader, resolver = self.reader()
        with patch('kugou_native.read_object', side_effect=lambda *_: self.row()):
            packet = reader.read(42, self.media())
            self.assertEqual(packet['mode'], 'native')
            self.assertEqual(packet['title'], 'Song')
            reader.read(42, self.media())
            resolver.assert_called_once()

    def test_one_different_line_rejects_previous_songs_progress(self):
        reader, _ = self.reader(TIMES[:-1] + ((15000, 1999),))
        with patch('kugou_native.read_object', return_value=self.row()):
            self.assertIsNone(reader.read(42, self.media()))

    def test_song_switch_invalidates_previous_identity(self):
        reader, resolver = self.reader()
        resolver.side_effect = [TIMES, None]
        with patch('kugou_native.read_object', side_effect=lambda *_: self.row()):
            self.assertIsNotNone(reader.read(42, self.media()))
            self.assertIsNone(reader.read(42, self.media('Next')))
            self.assertEqual(resolver.call_count, 2)

    def test_missing_system_metadata_is_not_guessed(self):
        reader, resolver = self.reader()
        with patch('kugou_native.read_object', return_value=self.row()):
            self.assertIsNone(reader.read(42))
            self.assertIsNone(reader.read(42, {**self.media(), 'artist':''}))
            resolver.assert_not_called()

    def test_unavailable_cache_is_throttled_and_fails_closed(self):
        reader, resolver = self.reader(None)
        with patch('kugou_native.read_object', return_value=self.row()):
            self.assertIsNone(reader.read(42, self.media()))
            self.assertIsNone(reader.read(42, self.media()))
            resolver.assert_called_once()

    def test_short_or_invalid_sequences_cannot_prove_identity(self):
        for rows in (TIMES[:4], ((0, 1),) * 6, ((-1, 20),) + TIMES,
                     tuple(reversed(TIMES)), ((0, 86400001),) + TIMES):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validated_timings(rows)

    def test_native_vector_is_bounded_and_read_without_text(self):
        memory = BufferMemory()
        memory.put(0x10100, struct.pack('<QQQ', 0x20000, 0x20000 + len(TIMES)*32, 0x20000 + len(TIMES)*32))
        memory.put(0x20000, b''.join(struct.pack('<ii', *row) + b'\0'*24 for row in TIMES))
        self.assertEqual(read_timings(memory, 0x10000, 0x100), TIMES)
        memory.put(0x10100, struct.pack('<QQQ', 0x20000, 0x20000 + 5001*32, 0x20000 + 5001*32))
        with self.assertRaises(ValueError):
            read_timings(memory, 0x10000, 0x100)

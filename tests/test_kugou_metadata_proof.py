from pathlib import Path
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
from kugou_native import NativeLyricsReader
from test_kugou_missing_tags import TIMES


class MetadataProofTests(unittest.TestCase):
    def exercise(self, title, artist, expected_title, expected_artist, proof=TIMES):
        resolver = Mock(return_value=proof)
        reader = NativeLyricsReader(lambda: 10., resolver)
        reader.process = NS(pid=42)
        reader.objects = [(100, None)]
        reader.retry_at = 100
        row = dict(title=title, artist=artist, album='', document=200, duration_ms=20000,
                   position_ms=5000, timings=TIMES, lyric_hash='')
        media = dict(title=expected_title, artist=expected_artist, album='', playing=True)
        with patch('kugou_native.read_object', side_effect=lambda *_: dict(row)):
            packet = reader.read(42, media)
        return packet, reader, resolver, row, media

    def test_explicit_label_requires_complete_proof_instead_of_unconditional_stripping(self):
        packet, *_ = self.exercise('vintage vuitton', 'earfzilla', 'vintage vuitton (Explicit)', 'earfzilla')
        self.assertEqual(packet['mode'], 'native')
        packet, reader, *_ = self.exercise('vintage vuitton', 'earfzilla', 'vintage vuitton (Explicit)', 'earfzilla', None)
        self.assertIsNone(packet)
        self.assertEqual(reader.status, 'identity_unverified')

    def test_japanese_artist_alias_uses_the_same_language_independent_proof(self):
        packet, *_ = self.exercise('結び', 'Ayumu Imazu (今津渉)', '結び', 'Ayumu Imazu')
        self.assertEqual(packet['artist'], 'Ayumu Imazu')
        self.assertEqual(packet['mode'], 'native')

    def test_metadata_difference_with_one_wrong_interval_is_rejected(self):
        packet, *_ = self.exercise('Song', 'Singer', 'Song (Live)', 'Singer', TIMES[:-1]+((15000,1900),))
        self.assertIsNone(packet)

    def test_document_change_invalidates_proof_cache_even_when_display_metadata_is_same(self):
        _, reader, resolver, row, media = self.exercise('Song', 'Other name', 'Song', 'Singer')
        row['document'] = 300
        with patch('kugou_native.read_object', side_effect=lambda *_: dict(row)):
            self.assertIsNotNone(reader.read(42, media))
        self.assertEqual(resolver.call_count, 2)

    def test_docs_disclose_generalized_proof_and_interface_limits(self):
        root=Path(__file__).resolve().parents[1]
        for name in ('KUGOU.md','release/kugou-guide.txt'):
            text=(root/name).read_text(encoding='utf-8')
            for phrase in ('kugou.8','Explicit','日文','通用接口','身份尚未核对'):
                self.assertIn(phrase,text)
        evidence=json.loads((root/'docs/research/kugou-metadata-proof-20261210.json').read_text(encoding='utf-8'))
        self.assertFalse(evidence['universal_coverage_claimed'])
        self.assertTrue(evidence['japanese_final_binary']['passed'])
        self.assertEqual(evidence['broken_pipe_real_process']['close_after_packet_exit_code'],0)

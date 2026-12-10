import asyncio
import io
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock, patch
from kugou_reader import emit_packet, reader


class ReaderPipeTests(unittest.TestCase):
    def test_unicode_packet_roundtrip(self):
        stream = io.StringIO()
        self.assertTrue(emit_packet({'title':'結び'}, stream))
        self.assertEqual(json.loads(stream.getvalue()), {'title':'結び'})

    def test_disconnected_windows_pipe_and_closed_stream_fail_without_second_write(self):
        for error in (OSError(22,'Invalid argument'),BrokenPipeError(32,'Broken pipe'),ValueError('closed')):
            stream=Mock();stream.write.side_effect=error
            self.assertFalse(emit_packet({'snapshot':None},stream))
            self.assertEqual(stream.write.call_count,1)

    def test_loop_exits_and_restores_resources_after_failed_transport(self):
        self.check_loop(False)

    def test_sampling_error_does_not_recurse_into_broken_error_transport(self):
        self.check_loop(True)

    def check_loop(self,sampling_error):
        import winrt.windows.media.control as control
        native=NS(process=None,close=Mock())
        visibility=NS(close=Mock(),replace=Mock())
        sample=AsyncMock(side_effect=RuntimeError('sample') if sampling_error else None,
                         return_value=(None,'waiting',None))
        with patch.object(control,'GlobalSystemMediaTransportControlsSessionManager',NS(request_async=AsyncMock(return_value=NS()))), \
                patch('kugou_native.NativeLyricsReader',return_value=native), \
                patch('kugou_windows.Windows',return_value=NS(alive=lambda _:True,pid=lambda:42)), \
                patch('kugou_windows.NativeVisibility',return_value=visibility), \
                patch('kugou_windows.CommandPipe',return_value=NS(quit=False,poll=lambda:False)), \
                patch('kugou_reader.sample_channels',sample), \
                patch('kugou_reader.emit_packet',return_value=False) as emit:
            asyncio.run(reader(parent_pid=42))
            emit.assert_called_once()
        native.close.assert_called_once()
        self.assertGreaterEqual(visibility.close.call_count,2)

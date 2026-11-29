"""압축 해제의 입력별 용량/항목 수 예산 회귀 검사."""

import io
import os
import shutil
import struct
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

from serverlog import core, lzop


class ExtractionLimitsTest(unittest.TestCase):
    def setUp(self):
        try:
            self.tmp = tempfile.mkdtemp(prefix="extraction_limits_")
        except OSError:
            self.tmp = tempfile.mkdtemp(prefix="extraction_limits_", dir=os.path.dirname(__file__))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # 해제용 임시 폴더도 쓰기 가능한 동일 위치를 쓴다.
        patcher = mock.patch.object(tempfile, "tempdir", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_zip(self, name, members):
        path = os.path.join(self.tmp, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for member, data in members:
                archive.writestr(member, data)
        return path

    def test_zip_byte_limit(self):
        path = self.make_zip("large.zip", [("a", b"x" * 40), ("b", b"y" * 40)])
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", 60):
            with self.assertRaises(core.ArchiveError):
                with core.DumpSource(path):
                    pass
        self.assertEqual(os.listdir(self.tmp), ["large.zip"])

    def test_tar_member_limit(self):
        path = os.path.join(self.tmp, "many.tar")
        with tarfile.open(path, "w") as archive:
            for i in range(3):
                member = tarfile.TarInfo("file%d" % i)
                archive.addfile(member, io.BytesIO(b""))
        with mock.patch.object(core, "MAX_EXTRACT_MEMBERS", 2):
            with self.assertRaises(core.ArchiveError):
                core.extract_archive(path)

    def test_nested_byte_limit_is_shared(self):
        inner = self.make_zip("inner.zip", [("payload", b"x" * 100)])
        with open(inner, "rb") as src:
            data = src.read()
        outer = self.make_zip("outer.zip", [("inner.zip", data)])
        os.remove(inner)
        # 양쪽 압축은 각각 한도 이내지만 합계는 초과한다.
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", len(data) + 50):
            with self.assertRaises(core.ArchiveError):
                with core.DumpSource(outer):
                    pass
        self.assertEqual(os.listdir(self.tmp), ["outer.zip"])

    def test_nested_member_limit_is_shared(self):
        inner = self.make_zip("inner.zip", [("a", b""), ("b", b"")])
        with open(inner, "rb") as src:
            outer = self.make_zip("outer.zip", [("inner.zip", src.read())])
        os.remove(inner)
        with mock.patch.object(core, "MAX_EXTRACT_MEMBERS", 2):
            with self.assertRaises(core.ArchiveError):
                with core.DumpSource(outer):
                    pass

    def test_normal_small_archives(self):
        path = self.make_zip("small.zip", [("dir/payload", b"hello")])
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", 5), \
                mock.patch.object(core, "MAX_EXTRACT_MEMBERS", 1):
            top = core.extract_archive(path)
        self.addCleanup(shutil.rmtree, top)
        with open(os.path.join(top, "small", "dir", "payload"), "rb") as src:
            self.assertEqual(src.read(), b"hello")

    def test_actual_stream_bytes_are_checked(self):
        # 헤더와 무관하게 실제 쓰기 직전에 한도를 검사한다.
        budget = core._ExtractionBudget()
        out = io.BytesIO()
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", 5):
            with self.assertRaises(core.ArchiveError):
                budget.copy(io.BytesIO(b"123456"), out)
        self.assertLessEqual(len(out.getvalue()), 5)

    def make_lzop(self, blocks):
        path = os.path.join(self.tmp, "dump.tzz")
        with open(path, "wb") as out:
            out.write(lzop.MAGIC)
            out.write(struct.pack(">HHHBBIIIIBI", 0x1030, 0x1030, 0x0940,
                                  1, 1, 0, 0, 0, 0, 0, 0))
            for data in blocks:
                out.write(struct.pack(">II", len(data), len(data)))
                out.write(data)
            out.write(struct.pack(">I", 0))
        return path

    def test_lzop_stops_before_over_budget_block(self):
        path = self.make_lzop([b"1234", b"5678"])
        dest = os.path.join(self.tmp, "out.tar")
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", 6):
            with self.assertRaises(core.ArchiveError):
                lzop.decompress_file(path, dest)
        with open(dest, "rb") as src:
            self.assertEqual(src.read(), b"1234")

    def test_lzop_and_tar_share_budget(self):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w") as archive:
            member = tarfile.TarInfo("payload")
            member.size = 10
            archive.addfile(member, io.BytesIO(b"x" * 10))
        path = self.make_lzop([data.getvalue()])
        with mock.patch.object(core, "MAX_EXTRACT_BYTES", len(data.getvalue()) + 5):
            with self.assertRaises(core.ArchiveError):
                core.extract_archive(path)
        self.assertEqual(os.listdir(self.tmp), ["dump.tzz"])

    def test_lzo_rejects_expansion_beyond_declared_length(self):
        with self.assertRaises(lzop.LzoError):
            lzop.lzo1x_decompress(bytes([21]) + b"abcd" + b"\x11\0\0", 3)


if __name__ == "__main__":
    unittest.main()
